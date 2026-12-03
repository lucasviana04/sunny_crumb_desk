import tempfile
import unittest

from sunny_desk.approvals import ApprovalError, ApprovalStore
from sunny_desk.rag import DocIndex
from sunny_desk.tools import ToolBox


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.approvals = ApprovalStore(state_dir=self._tmp.name)
        self.tools = ToolBox(self.approvals, fail_tools=[])


class RagTests(unittest.TestCase):
    def test_refund_question_finds_policies(self):
        top = DocIndex().search("refund quality problem 48 hours")[0]
        self.assertEqual(top["source"], "policies.md#refunds")

    def test_hours_question_finds_faq(self):
        self.assertEqual(DocIndex().search("what time do you open on Sunday")[0]["source"], "faq.md#opening-hours")

    def test_nonsense_returns_nothing(self):
        self.assertEqual(DocIndex().search("quantum chromodynamics lagrangian"), [])


class ToolTests(Base):
    def test_lookup_hides_email_and_phone(self):
        r = self.tools.call("lookup_order", {"order_id": "ord-1001"})
        self.assertTrue(r["ok"])
        self.assertNotIn("@", str(r))
        self.assertNotIn("555-010", str(r))

    def test_unknown_order_is_reported(self):
        r = self.tools.call("lookup_order", {"order_id": "ORD-9999"})
        self.assertFalse(r["ok"])
        self.assertIn("not found", r["error"])

    def test_missing_and_bad_arguments(self):
        self.assertFalse(self.tools.call("lookup_order", {})["ok"])
        self.assertFalse(self.tools.call("request_refund", {"order_id": "ORD-1001", "amount": "abc", "reason": "x"})["ok"])
        self.assertFalse(self.tools.call("nope", {})["ok"])

    def test_string_amount_is_accepted_as_number(self):
        r = self.tools.call("request_refund", {"order_id": "ORD-1001", "amount": "5", "reason": "stale"})
        self.assertTrue(r["ok"])

    def test_simulated_outage_is_reported(self):
        box = ToolBox(self.approvals, fail_tools=["check_stock"])
        r = box.call("check_stock", {"item": "croissant"})
        self.assertFalse(r["ok"])
        self.assertIn("unavailable", r["error"])

    def test_daily_report_totals(self):
        self.assertEqual(self.tools.call("daily_report", {"date": "2026-11-18"})["revenue"], 416.50)

    def test_refund_rules(self):
        self.assertFalse(self.tools.call("request_refund", {"order_id": "ORD-1001", "amount": 100, "reason": "x"})["ok"])
        self.assertFalse(self.tools.call("request_refund", {"order_id": "ORD-1003", "amount": 5, "reason": "x"})["ok"])  # not completed
        self.assertFalse(self.tools.call("request_refund", {"order_id": "ORD-1001", "amount": 0, "reason": "x"})["ok"])
        self.assertEqual(self.approvals.list(), [])


class ApprovalTests(Base):
    def queue_refund(self, amount=5):
        return self.tools.call("request_refund", {"order_id": "ORD-1001", "amount": amount, "reason": "stale"})["action_id"]

    def test_queueing_does_not_execute(self):
        self.queue_refund()
        self.assertEqual(self.approvals.ledger(), [])
        self.assertEqual(len(self.approvals.list("pending")), 1)

    def test_approve_runs_once_only(self):
        action_id = self.queue_refund()
        self.assertEqual(self.approvals.approve(action_id)["status"], "executed")
        self.assertEqual(len(self.approvals.ledger()), 1)
        with self.assertRaises(ApprovalError):
            self.approvals.approve(action_id)
        self.assertEqual(len(self.approvals.ledger()), 1)

    def test_rejected_action_never_runs(self):
        action_id = self.queue_refund()
        self.approvals.reject(action_id)
        with self.assertRaises(ApprovalError):
            self.approvals.approve(action_id)
        self.assertEqual(self.approvals.ledger(), [])

    def test_same_request_twice_makes_one_action(self):
        a, b = self.queue_refund(), self.queue_refund()
        self.assertEqual(a, b)
        self.assertEqual(len(self.approvals.list()), 1)

    def test_rules_are_checked_again_at_approval(self):
        first = self.queue_refund(5)
        second = self.queue_refund(3)        # 5 + 3 > total 7 once the first is approved
        self.approvals.approve(first)
        self.assertEqual(self.approvals.approve(second)["status"], "failed")
        self.assertEqual(len(self.approvals.ledger()), 1)

    def test_email_goes_to_the_address_on_the_order(self):
        r = self.tools.call("request_customer_email", {"order_id": "ORD-1002", "subject": "Sorry", "body": "We are sorry."})
        self.assertNotIn("@", str(self.approvals.get(r["action_id"])["args"]))
        self.approvals.approve(r["action_id"])
        self.assertEqual(self.approvals.outbox()[0]["to"], "bailey.sample@example.com")


if __name__ == "__main__":
    unittest.main()
