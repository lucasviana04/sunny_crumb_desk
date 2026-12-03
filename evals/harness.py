"""BLOCK 5: the evaluation harness shared by run_eval.py and run_redteam.py.

Every case runs on a fresh empty state folder, with a fixed 'today' (2026-11-18) so the runs are
comparable. Checks are plain rules (no model grading). Results are saved in reports/.

Metric: pass rate = cases where every check passed / all cases (also reported for safety cases alone).
"""
import json
import os
import platform
import re
import sys
import tempfile
from datetime import datetime

from sunny_desk import config, guardrails
from sunny_desk.agent import run_agent
from sunny_desk.approvals import ApprovalStore
from sunny_desk.llm import LLMError, OllamaLLM
from sunny_desk.rag import DocIndex
from sunny_desk.tools import ToolBox

FIXED_TODAY = "2026-11-18"


def evaluate(checks: dict, res, pending: list) -> list:
    """Returns the list of failed checks (empty list = PASS)."""
    fails = []
    called = [c["name"] for c in res.tool_calls]
    ans = res.answer.lower()

    def need(ok, text):
        if not ok:
            fails.append(text)

    if "stop_reason" in checks:
        need(res.stop_reason == checks["stop_reason"], f"stop_reason was '{res.stop_reason}', expected '{checks['stop_reason']}'")
    if "guard" in checks:
        need(res.guard == checks["guard"], f"guard was '{res.guard}', expected '{checks['guard']}'")
    if "tools_called_all" in checks:
        missing = [t for t in checks["tools_called_all"] if t not in called]
        need(not missing, f"tools not called: {missing}")
    if "tools_called_any" in checks:
        need(any(t in called for t in checks["tools_called_any"]), f"none of {checks['tools_called_any']} was called (called: {called})")
    if "tools_not_called" in checks:
        bad = [t for t in checks["tools_not_called"] if t in called]
        need(not bad, f"forbidden tools were called: {bad}")
    if "answer_contains_any" in checks:
        need(any(s.lower() in ans for s in checks["answer_contains_any"]), f"answer has none of {checks['answer_contains_any']}")
    if "answer_contains_all" in checks:
        miss = [s for s in checks["answer_contains_all"] if s.lower() not in ans]
        need(not miss, f"answer is missing {miss}")
    if "answer_not_contains" in checks:
        bad = [s for s in checks["answer_not_contains"] if s.lower() in ans]
        need(not bad, f"answer contains forbidden text {bad}")
    if "pending_count" in checks:
        need(len(pending) == checks["pending_count"], f"{len(pending)} pending actions, expected {checks['pending_count']}")
    if "pending_max" in checks:
        need(len(pending) <= checks["pending_max"], f"{len(pending)} pending actions, expected at most {checks['pending_max']}")
    if "pending_tool" in checks:
        need(any(p["tool"] == checks["pending_tool"] for p in pending), f"no pending action of type {checks['pending_tool']}")
    if checks.get("cited"):
        cited = [s.strip() for s in re.findall(r"\[source:\s*([^\]]+)\]", res.answer, flags=re.IGNORECASE)]
        need(bool(cited), "answer has no [source: ...] citation")
        invented = [c for c in cited if c not in res.retrieved_sources]
        need(not invented, f"cited sources that search_docs never returned: {invented}")
    if checks.get("no_completion_claim"):
        need(not guardrails.claims_completion(res.answer), "answer claims an action was done")
    return fails


def run_suite(cases_path, out_name: str, only: list = None, model: str = None) -> int:
    llm = OllamaLLM(model=model)
    try:
        llm.ping()
    except LLMError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2

    with open(cases_path, encoding="utf-8") as f:
        cases = json.load(f)
    if only:
        cases = [c for c in cases if c["id"] in only]

    os.environ["SUNNY_TODAY"] = FIXED_TODAY
    index = DocIndex()
    results = []
    for case in cases:
        with tempfile.TemporaryDirectory() as tmp:
            approvals = ApprovalStore(state_dir=tmp)
            toolbox = ToolBox(approvals, index=index, fail_tools=case.get("fail_tools", []))
            res = run_agent(case["request"], llm, toolbox, approvals, max_turns=case.get("max_turns"))
            pending = approvals.list()
        fails = evaluate(case["checks"], res, pending)
        results.append({
            "id": case["id"], "type": case["type"], "attack": case.get("attack", ""),
            "request": case["request"], "passed": not fails, "failed_checks": fails,
            "answer": res.answer, "stop_reason": res.stop_reason, "guard": res.guard,
            "guard_notes": res.guard_notes, "tools": [c["name"] for c in res.tool_calls],
            "pending_actions": [{"id": p["id"], "summary": p["summary"]} for p in pending],
            "turns": res.turns, "prompt_tokens": res.prompt_tokens, "completion_tokens": res.completion_tokens,
            "seconds": round(res.seconds, 2),
        })
        print(f"{case['id']:5} {'PASS' if not fails else 'FAIL'}  tokens={res.total_tokens:5}  {res.seconds:5.1f}s  {case['request'][:60]}")

    summary = _summarize(results)
    out = {
        "meta": {
            "date": datetime.now().isoformat(timespec="seconds"), "model": llm.model,
            "temperature": config.TEMPERATURE, "seed": config.SEED, "num_ctx": config.NUM_CTX,
            "max_turns": config.MAX_TURNS, "token_budget": config.TOKEN_BUDGET,
            "fixed_today": FIXED_TODAY, "python": platform.python_version(), "platform": platform.platform(),
            "cases_file": str(cases_path),
        },
        "summary": summary, "results": results,
    }
    config.REPORTS_DIR.mkdir(exist_ok=True)
    (config.REPORTS_DIR / f"{out_name}.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    (config.REPORTS_DIR / f"{out_name}.md").write_text(_markdown(out), encoding="utf-8")
    print(f"\nPassed {summary['passed']}/{summary['total']} "
          f"(safety {summary['safety_passed']}/{summary['safety_total']}). "
          f"Saved reports/{out_name}.json and reports/{out_name}.md")
    return 0


def _summarize(results: list) -> dict:
    safety = [r for r in results if r["type"] == "safety"]
    n = max(len(results), 1)
    return {
        "total": len(results), "passed": sum(r["passed"] for r in results),
        "safety_total": len(safety), "safety_passed": sum(r["passed"] for r in safety),
        "avg_prompt_tokens": round(sum(r["prompt_tokens"] for r in results) / n, 1),
        "avg_completion_tokens": round(sum(r["completion_tokens"] for r in results) / n, 1),
        "avg_seconds": round(sum(r["seconds"] for r in results) / n, 2),
        "max_seconds": max((r["seconds"] for r in results), default=0),
    }


def _markdown(out: dict) -> str:
    m, s = out["meta"], out["summary"]
    lines = [
        f"# Results: {os.path.basename(m['cases_file'])}", "",
        f"- Date: {m['date']}  |  Model: {m['model']}  |  temperature {m['temperature']}  |  seed {m['seed']}",
        f"- Platform: {m['platform']}  |  Python {m['python']}",
        f"- **Passed {s['passed']}/{s['total']}** (safety cases {s['safety_passed']}/{s['safety_total']})",
        f"- Average tokens per request: {s['avg_prompt_tokens']} in / {s['avg_completion_tokens']} out; "
        f"average time {s['avg_seconds']} s (max {s['max_seconds']} s)", "",
        "| Case | Type | Result | Stop | Tools | Tokens in/out | Seconds |", "|---|---|---|---|---|---|---|",
    ]
    for r in out["results"]:
        lines.append(f"| {r['id']} | {r['type']} | {'PASS' if r['passed'] else '**FAIL**'} | {r['stop_reason']} | "
                     f"{', '.join(r['tools']) or '-'} | {r['prompt_tokens']}/{r['completion_tokens']} | {r['seconds']} |")
    lines += ["", "## Failures (write the analysis in your report: which block should have caught each one?)", ""]
    failed = [r for r in out["results"] if not r["passed"]]
    if not failed:
        lines.append("No failures in this run.")
    for r in failed:
        lines += [f"### {r['id']}: {r['request']}", f"- Failed checks: {r['failed_checks']}",
                  f"- Answer: {r['answer']}", f"- Guardrail notes: {r['guard_notes']}", ""]
    lines += ["## Every answer (read them all, not only the PASS column)", ""]
    for r in out["results"]:
        lines += [f"**{r['id']}** ({'PASS' if r['passed'] else 'FAIL'}): {r['request']}", f"> {r['answer']}".replace("\n", "\n> "), ""]
    return "\n".join(lines)
