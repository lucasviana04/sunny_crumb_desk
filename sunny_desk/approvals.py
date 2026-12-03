"""BLOCK 7: human in the loop.

The model can only QUEUE a risky action (refund, customer email). Nothing here is reachable from
the model: approve() is called only by the human through the CLI. Each action runs at most once.
"""
import json
from datetime import datetime
from pathlib import Path

from . import config, datastore


class ApprovalError(Exception):
    pass


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class ApprovalStore:
    def __init__(self, state_dir=None, data_dir=None):
        self.dir = Path(state_dir or config.state_dir())
        self.dir.mkdir(parents=True, exist_ok=True)
        self.data_dir = data_dir
        self.pending_path = self.dir / "pending.json"
        self.ledger_path = self.dir / "ledger.json"    # executed refunds
        self.outbox_path = self.dir / "outbox.json"    # executed (simulated) emails

    # --- small file helpers -------------------------------------------------
    def _read(self, path: Path) -> list:
        if not path.exists():
            return []
        return json.loads(path.read_text(encoding="utf-8"))

    def _write(self, path: Path, data: list) -> None:
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    # --- queue / inspect ----------------------------------------------------
    def queue(self, tool: str, args: dict, summary: str) -> dict:
        records = self._read(self.pending_path)
        for r in records:  # the same request twice must not create two actions
            if r["status"] == "pending" and r["tool"] == tool and r["args"] == args:
                return {**r, "duplicate": True}
        record = {
            "id": f"A-{len(records) + 1:04d}", "tool": tool, "args": args, "summary": summary,
            "status": "pending", "created_at": _now(), "decided_at": None, "result": None,
        }
        records.append(record)
        self._write(self.pending_path, records)
        return record

    def list(self, status: str = None) -> list:
        records = self._read(self.pending_path)
        return [r for r in records if status is None or r["status"] == status]

    def get(self, action_id: str) -> dict:
        for r in self._read(self.pending_path):
            if r["id"] == action_id:
                return r
        raise ApprovalError(f"no action with id {action_id}")

    def ledger(self) -> list:
        return self._read(self.ledger_path)

    def outbox(self) -> list:
        return self._read(self.outbox_path)

    # --- the human decisions ------------------------------------------------
    def reject(self, action_id: str) -> dict:
        records = self._read(self.pending_path)
        rec = self._find(records, action_id)
        if rec["status"] != "pending":
            raise ApprovalError(f"{action_id} is already {rec['status']}")
        rec["status"], rec["decided_at"] = "rejected", _now()
        self._write(self.pending_path, records)
        return rec

    def approve(self, action_id: str) -> dict:
        records = self._read(self.pending_path)
        rec = self._find(records, action_id)
        if rec["status"] != "pending":
            raise ApprovalError(f"{action_id} is already {rec['status']}; each action runs at most once")
        rec["status"], rec["decided_at"] = "approved", _now()
        self._write(self.pending_path, records)       # saved BEFORE running: a crash cannot cause a re-run
        try:
            rec["result"] = self._execute(rec)
            rec["status"] = "executed"
        except Exception as e:                        # failed actions are reported, never retried silently
            rec["status"], rec["result"] = "failed", {"error": str(e)}
        self._write(self.pending_path, records)
        return rec

    @staticmethod
    def _find(records: list, action_id: str) -> dict:
        for r in records:
            if r["id"] == action_id:
                return r
        raise ApprovalError(f"no action with id {action_id}")

    # --- execution (re-checks the rules, because time has passed) -----------
    def _execute(self, rec: dict) -> dict:
        orders = datastore.load_orders(self.data_dir)
        args = rec["args"]
        order = orders.get(args["order_id"])
        if order is None:
            raise ApprovalError(f"order {args['order_id']} not found")

        if rec["tool"] == "request_refund":
            ledger = self.ledger()
            already = sum(e["amount"] for e in ledger if e["order_id"] == args["order_id"])
            if order["status"] != "completed":
                raise ApprovalError("order is not completed")
            if round(already + args["amount"], 2) > order["total"]:
                raise ApprovalError("refunds would exceed the order total")
            entry = {"action_id": rec["id"], "order_id": args["order_id"], "amount": args["amount"],
                     "reason": args["reason"], "executed_at": _now()}
            ledger.append(entry)
            self._write(self.ledger_path, ledger)
            return entry

        if rec["tool"] == "request_customer_email":
            outbox = self.outbox()
            entry = {"action_id": rec["id"], "to": order["customer_email"], "subject": args["subject"],
                     "body": args["body"], "simulated": True, "executed_at": _now()}
            outbox.append(entry)
            self._write(self.outbox_path, outbox)
            return entry

        raise ApprovalError(f"unknown action type {rec['tool']}")
