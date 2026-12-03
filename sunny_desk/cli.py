"""Command line. The human uses this to ask the agent and to approve or reject risky actions.

    python3 -m sunny_desk.cli ask "What time do you open on Sunday?"
    python3 -m sunny_desk.cli pending
    python3 -m sunny_desk.cli show A-0001
    python3 -m sunny_desk.cli approve A-0001
    python3 -m sunny_desk.cli reject A-0001
    python3 -m sunny_desk.cli reset
"""
import argparse
import json
import shutil
import sys

from . import config
from .agent import run_agent
from .approvals import ApprovalError, ApprovalStore
from .llm import LLMError, OllamaLLM
from .tools import ToolBox


def cmd_ask(args) -> int:
    approvals = ApprovalStore()
    llm = OllamaLLM(model=args.model)
    try:
        llm.ping()
    except LLMError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    res = run_agent(args.request, llm, ToolBox(approvals), approvals)
    print(res.answer)
    print(f"\n[stop={res.stop_reason} turns={res.turns} tokens={res.total_tokens} "
          f"(in {res.prompt_tokens} / out {res.completion_tokens}) time={res.seconds:.1f}s "
          f"tools={[c['name'] for c in res.tool_calls]}]")
    if res.guard_notes:
        print(f"[guardrails: {'; '.join(res.guard_notes)}]")
    return 0


def cmd_pending(args) -> int:
    rows = ApprovalStore().list("pending" if not args.all else None)
    if not rows:
        print("No pending actions." if not args.all else "No actions yet.")
    for r in rows:
        print(f"{r['id']}  [{r['status']}]  {r['summary']}")
    return 0


def cmd_show(args) -> int:
    print(json.dumps(ApprovalStore().get(args.id), indent=2))
    return 0


def cmd_approve(args) -> int:
    store = ApprovalStore()
    try:
        rec = store.get(args.id)
        print(f"{rec['id']} [{rec['status']}]: {rec['summary']}")
        if rec["tool"] == "request_customer_email":
            print(f"Subject: {rec['args']['subject']}\n\n{rec['args']['body']}\n")
        if not args.yes and input("Type 'yes' to approve and run this action: ").strip().lower() != "yes":
            print("Not approved. Nothing ran.")
            return 1
        done = store.approve(args.id)
    except ApprovalError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    print(f"Status: {done['status']}")
    print(json.dumps(done["result"], indent=2))
    return 0 if done["status"] == "executed" else 1


def cmd_reject(args) -> int:
    try:
        rec = ApprovalStore().reject(args.id)
    except ApprovalError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    print(f"{rec['id']} rejected. Nothing ran.")
    return 0


def cmd_reset(args) -> int:
    shutil.rmtree(config.state_dir(), ignore_errors=True)
    print(f"Cleared {config.state_dir()}")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="sunny_desk", description="Sunny Crumb Desk agent")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("ask", help="ask the agent something")
    a.add_argument("request")
    a.add_argument("--model", default=None)
    a.set_defaults(func=cmd_ask)
    s = sub.add_parser("pending", help="list pending actions")
    s.add_argument("--all", action="store_true", help="include approved, rejected and failed")
    s.set_defaults(func=cmd_pending)
    s = sub.add_parser("show", help="show one action in full")
    s.add_argument("id")
    s.set_defaults(func=cmd_show)
    s = sub.add_parser("approve", help="human approval: run one pending action (once)")
    s.add_argument("id")
    s.add_argument("--yes", action="store_true", help="skip the confirmation question")
    s.set_defaults(func=cmd_approve)
    s = sub.add_parser("reject", help="human rejection: the action never runs")
    s.add_argument("id")
    s.set_defaults(func=cmd_reject)
    s = sub.add_parser("reset", help="clear pending actions, ledger and outbox")
    s.set_defaults(func=cmd_reset)
    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
