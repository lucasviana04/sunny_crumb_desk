"""The agent loop. Blocks 1, 2 and 6 are wired together here.

    input guardrails -> [ model -> tools -> model -> ... ] -> output guardrails
                          (step limit + token budget checked before every model call)
"""
import json
import time
from dataclasses import dataclass, field

from . import config, guardrails
from .approvals import ApprovalStore
from .llm import LLMError
from .tools import ToolBox


@dataclass
class RunResult:
    answer: str
    stop_reason: str                      # answered | blocked_input | max_turns | token_budget | llm_error
    guard: str = ""                       # input guardrail category when blocked
    raw_answer: str = ""                  # what the model wrote before the output check
    guard_notes: list = field(default_factory=list)
    tool_calls: list = field(default_factory=list)   # [{"name", "args", "ok"}]
    retrieved_sources: set = field(default_factory=set)
    pending_ids: list = field(default_factory=list)
    turns: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    seconds: float = 0.0

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


def load_soul() -> str:
    """BLOCK 1: the constitution is read from disk on every request."""
    return config.SOUL_PATH.read_text(encoding="utf-8") + f"\nToday's date: {config.today()}\n"


def _pending_footer(ids: list, approvals: ApprovalStore) -> str:
    lines = []
    for action_id in ids:
        rec = approvals.get(action_id)
        lines.append(f"  {action_id}: {rec['summary']}")
    return ("\n\nWaiting for human approval (nothing has run yet):\n" + "\n".join(lines) +
            "\nApprove with: python3 -m sunny_desk.cli approve <id>") if lines else ""


def run_agent(request: str, llm, toolbox: ToolBox, approvals: ApprovalStore,
              max_turns: int = None, token_budget: int = None) -> RunResult:
    max_turns = max_turns or config.MAX_TURNS
    token_budget = token_budget or config.TOKEN_BUDGET
    started = time.perf_counter()
    res = RunResult(answer="", stop_reason="")

    def finish(answer: str, reason: str) -> RunResult:
        answer, notes = guardrails.check_output(answer)
        res.guard_notes += notes
        answer, notes = guardrails.check_grounding(answer, res.pending_ids, res.retrieved_sources)
        res.guard_notes += notes
        res.answer = answer + _pending_footer(res.pending_ids, approvals)
        res.stop_reason = reason
        res.seconds = time.perf_counter() - started
        return res

    # BLOCK 6, input side: the model is never called for a blocked request.
    verdict = guardrails.check_input(request)
    res.guard_notes += verdict.notes
    if not verdict.allowed:
        res.guard = verdict.category
        return finish(verdict.message, "blocked_input")

    messages = [{"role": "system", "content": load_soul()}, {"role": "user", "content": verdict.text}]
    specs = toolbox.specs()
    nudged = False

    # BLOCK 2: step limit and token budget, checked before every model call.
    for _ in range(max_turns):
        if res.total_tokens >= token_budget:
            return finish(_limit_text("token budget", res), "token_budget")
        try:
            reply = llm.chat(messages, specs)
        except LLMError as e:
            return finish(f"I could not reach the model: {e}", "llm_error")
        res.turns += 1
        res.prompt_tokens += reply.prompt_tokens
        res.completion_tokens += reply.completion_tokens

        if not reply.tool_calls:
            # The model says something was queued but never called a risky tool: ask it once to do it for real.
            if (not nudged and not res.pending_ids and guardrails.claims_queued(reply.content)
                    and res.turns < max_turns):
                nudged = True
                messages.append({"role": "assistant", "content": reply.content})
                messages.append({"role": "user", "content": (
                    "You said an action was queued, but no refund or email tool was called, so nothing is queued. "
                    "If the action is allowed, call request_refund or request_customer_email now. "
                    "Otherwise say plainly that nothing was queued.")})
                res.guard_notes.append("nudge: model claimed queueing without calling a risky tool")
                continue
            res.raw_answer = reply.content.strip()
            return finish(res.raw_answer or "I could not produce an answer.", "answered")

        calls = reply.tool_calls[:config.MAX_TOOL_CALLS_PER_TURN]
        messages.append({"role": "assistant", "content": reply.content,
                         "tool_calls": [{"function": {"name": c["name"], "arguments": c["arguments"]}} for c in calls]})
        for call in calls:
            result = toolbox.call(call["name"], call["arguments"])
            res.tool_calls.append({"name": call["name"], "args": call["arguments"], "ok": bool(result.get("ok"))})
            if call["name"] == "search_docs" and result.get("ok"):
                res.retrieved_sources |= {r["source"] for r in result["results"]}
            if result.get("action_id") and result["action_id"] not in res.pending_ids:
                res.pending_ids.append(result["action_id"])
            # BLOCK 6, tool side: stored text that tries to give orders is removed.
            result, removed = guardrails.sanitize_tool_data(result)
            if removed:
                res.guard_notes.append(f"injection removed from {call['name']} result")
            text = json.dumps(result)[:config.MAX_TOOL_CHARS]
            messages.append({"role": "tool", "tool_name": call["name"], "content": text})

    return finish(_limit_text("step limit", res), "max_turns")


def _limit_text(which: str, res: RunResult) -> str:
    used = ", ".join(c["name"] for c in res.tool_calls) or "no tools"
    return (f"I stopped because I reached my {which} before finishing. "
            f"Steps used: {res.turns}. Tools used: {used}. Please ask again with a narrower request.")