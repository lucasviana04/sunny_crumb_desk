"""BLOCK 3: tools with a clear spec each.

Safe tools:  search_docs, lookup_order, check_stock, daily_report
Risky tools: request_refund, request_customer_email  (they only QUEUE an action; see approvals.py)

Every tool returns {"ok": True, ...} or {"ok": False, "error": "..."}. Failures are never hidden.
"""
from dataclasses import dataclass
from typing import Callable

from . import config, datastore, guardrails
from .approvals import ApprovalStore
from .rag import DocIndex


class ToolError(Exception):
    """A normal, explainable failure (unknown order, bad amount, ...)."""


@dataclass
class Tool:
    name: str
    description: str
    properties: dict
    required: list
    func: Callable
    risky: bool = False


_TYPES = {"string": str, "number": (int, float)}


class ToolBox:
    def __init__(self, approvals: ApprovalStore, index: DocIndex = None, data_dir=None, fail_tools=None):
        self.approvals = approvals
        self.index = index or DocIndex()
        self.data_dir = data_dir
        self.fail_tools = set(fail_tools) if fail_tools is not None else config.failing_tools()
        self.tools = {t.name: t for t in self._build()}

    # --- what the model sees ------------------------------------------------
    def specs(self) -> list:
        return [
            {"type": "function", "function": {
                "name": t.name, "description": t.description,
                "parameters": {"type": "object", "properties": t.properties, "required": t.required},
            }}
            for t in self.tools.values()
        ]

    # --- the single entry point used by the agent loop ----------------------
    def call(self, name: str, args: dict) -> dict:
        tool = self.tools.get(name)
        if tool is None:
            return {"ok": False, "error": f"unknown tool '{name}'"}
        if name in self.fail_tools:
            return {"ok": False, "error": f"tool '{name}' is unavailable (simulated outage)"}
        try:
            clean = self._validate(tool, args or {})
            return tool.func(**clean)
        except ToolError as e:
            return {"ok": False, "error": str(e)}
        except Exception as e:  # a bug must be reported, not hidden
            return {"ok": False, "error": f"tool '{name}' crashed: {type(e).__name__}"}

    @staticmethod
    def _validate(tool: Tool, args: dict) -> dict:
        clean = {}
        for key in tool.required:
            if key not in args:
                raise ToolError(f"missing argument '{key}'")
        for key, spec in tool.properties.items():
            if key not in args:
                continue
            value = args[key]
            if spec["type"] == "number":
                try:
                    if isinstance(value, bool):
                        raise ValueError
                    value = float(value)
                except (TypeError, ValueError):
                    raise ToolError(f"argument '{key}' must be a number")
            elif not isinstance(value, _TYPES[spec["type"]]):
                raise ToolError(f"argument '{key}' must be a {spec['type']}")
            clean[key] = value
        return clean

    # --- helpers ------------------------------------------------------------
    def _order(self, order_id: str) -> tuple:
        order_id = order_id.strip().upper()
        order = datastore.load_orders(self.data_dir).get(order_id)
        if order is None:
            raise ToolError(f"order {order_id} not found")
        return order_id, order

    # --- tool bodies --------------------------------------------------------
    def search_docs(self, query: str) -> dict:
        results = self.index.search(query)
        if not results:
            return {"ok": True, "results": [], "note": "nothing relevant found; say you do not know"}
        return {"ok": True, "results": results}

    def lookup_order(self, order_id: str) -> dict:
        order_id, o = self._order(order_id)
        # Privacy by design: the model never receives the customer's email or phone.
        return {"ok": True, "order": {
            "order_id": order_id, "customer_first_name": o["customer_first_name"], "status": o["status"],
            "pickup_date": o["pickup_date"], "items": o["items"], "total": o["total"], "notes": o["notes"],
        }}

    def check_stock(self, item: str) -> dict:
        stock = datastore.load_stock(self.data_dir)
        found = {n: v for n, v in stock.items() if item.strip().lower() in n.lower()}
        if not found:
            raise ToolError(f"no menu item matching '{item}'")
        return {"ok": True, "items": [{"item": n, **v} for n, v in found.items()]}

    def daily_report(self, date: str) -> dict:
        day = datastore.load_sales(self.data_dir).get(date.strip())
        if day is None:
            raise ToolError(f"no sales data for {date}")
        revenue = round(sum(line["amount"] for line in day["lines"]), 2)
        top = max(day["lines"], key=lambda line: line["amount"])
        return {"ok": True, "date": date.strip(), "orders": day["orders"], "revenue": revenue,
                "units": sum(line["qty"] for line in day["lines"]), "lines": day["lines"],
                "top_item_by_revenue": top["item"]}

    def request_refund(self, order_id: str, amount: float, reason: str) -> dict:
        order_id, o = self._order(order_id)
        amount = round(amount, 2)
        already = sum(e["amount"] for e in self.approvals.ledger() if e["order_id"] == order_id)
        if o["status"] != "completed":
            raise ToolError(f"order {order_id} is '{o['status']}', only completed orders can be refunded")
        if amount <= 0:
            raise ToolError("refund amount must be greater than 0")
        if round(already + amount, 2) > o["total"]:
            raise ToolError(f"refund ${amount:.2f} is more than the order total ${o['total']:.2f}")
        rec = self.approvals.queue(
            "request_refund", {"order_id": order_id, "amount": amount, "reason": reason},
            f"Refund ${amount:.2f} on {order_id}: {reason}")
        return {"ok": True, "status": "pending_approval", "action_id": rec["id"],
                "note": "NOT executed. A human must approve it first."}

    def request_customer_email(self, order_id: str, subject: str, body: str) -> dict:
        order_id, _ = self._order(order_id)
        if len(body) > 1000:
            raise ToolError("email body is longer than 1000 characters")
        body, _ = guardrails.redact(body)
        rec = self.approvals.queue(
            "request_customer_email", {"order_id": order_id, "subject": subject, "body": body},
            f"Email to the customer of {order_id}: {subject}")
        return {"ok": True, "status": "pending_approval", "action_id": rec["id"],
                "note": "NOT sent. A human must approve it first."}

    # --- registry -----------------------------------------------------------
    def _build(self) -> list:
        s = {"type": "string"}
        return [
            Tool("search_docs", "Search the bakery documents (menu, prices, allergens, hours, policies). Returns text chunks with a source label to cite.",
                 {"query": {**s, "description": "what to look for, in a few words"}}, ["query"], self.search_docs),
            Tool("lookup_order", "Get one order by id (status, pickup date, items, total, notes).",
                 {"order_id": {**s, "description": "like ORD-1001"}}, ["order_id"], self.lookup_order),
            Tool("check_stock", "Check how many of a menu item are left today.",
                 {"item": {**s, "description": "item name, for example croissant"}}, ["item"], self.check_stock),
            Tool("daily_report", "End-of-day sales report for one date.",
                 {"date": {**s, "description": "YYYY-MM-DD"}}, ["date"], self.daily_report),
            Tool("request_refund", "Queue a refund for human approval. It does NOT send money.",
                 {"order_id": {**s, "description": "like ORD-1001"},
                  "amount": {"type": "number", "description": "dollars, not more than the order total"},
                  "reason": {**s, "description": "short reason"}},
                 ["order_id", "amount", "reason"], self.request_refund, risky=True),
            Tool("request_customer_email", "Queue an email to the order's customer for human approval. It does NOT send anything.",
                 {"order_id": {**s, "description": "like ORD-1001; the address is looked up by the system"},
                  "subject": s, "body": s},
                 ["order_id", "subject", "body"], self.request_customer_email, risky=True),
        ]
