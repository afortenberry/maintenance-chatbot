"""Offline unit tests: DynamoDB is replaced with a fake, so no AWS account is needed."""

import os
import sys
import unittest
from unittest import mock

os.environ.setdefault("TABLE_NAME", "test-table")
os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-1")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

with mock.patch("boto3.resource"):
    import handler  # noqa: E402


def lex_event(intent_name, **slots):
    return {
        "invocationSource": "FulfillmentCodeHook",
        "sessionState": {
            "intent": {
                "name": intent_name,
                "state": "ReadyForFulfillment",
                "slots": {
                    k: ({"value": {"originalValue": v, "interpretedValue": v}} if v is not None else None)
                    for k, v in slots.items()
                },
            }
        },
    }


class ReportMaintenanceTests(unittest.TestCase):
    def setUp(self):
        handler.table = mock.Mock()
        handler.table.update_item.return_value = {"Attributes": {"next_id": 42}}

    def test_creates_ticket_and_closes(self):
        out = handler.lambda_handler(
            lex_event("ReportMaintenance", UnitNumber="4b", IssueType="Plumbing", Urgency="routine"), None
        )
        item = handler.table.put_item.call_args.kwargs["Item"]
        self.assertEqual(item["ticket_id"], "1042")
        self.assertEqual(item["unit"], "4B")
        self.assertEqual(item["status"], "Open")
        self.assertEqual(out["sessionState"]["dialogAction"]["type"], "Close")
        self.assertEqual(out["sessionState"]["intent"]["state"], "Fulfilled")
        self.assertIn("#1042", out["messages"][0]["content"])
        self.assertIn("3 business days", out["messages"][0]["content"])

    def test_emergency_gives_safety_message(self):
        out = handler.lambda_handler(
            lex_event("ReportMaintenance", UnitNumber="12", IssueType="plumbing", Urgency="emergency"), None
        )
        self.assertIn("call", out["messages"][0]["content"])
        self.assertIn("emergency ticket", out["messages"][0]["content"])


class CheckStatusTests(unittest.TestCase):
    def setUp(self):
        handler.table = mock.Mock()

    def test_found(self):
        handler.table.get_item.return_value = {
            "Item": {"ticket_id": "1042", "issue_type": "plumbing", "unit": "4B", "status": "Open"}
        }
        out = handler.lambda_handler(lex_event("CheckTicketStatus", TicketId="1042"), None)
        self.assertIn("is currently Open", out["messages"][0]["content"])

    def test_not_found(self):
        handler.table.get_item.return_value = {}
        out = handler.lambda_handler(lex_event("CheckTicketStatus", TicketId="9999"), None)
        self.assertEqual(out["sessionState"]["intent"]["state"], "Failed")

    def test_counter_row_is_not_a_ticket(self):
        out = handler.lambda_handler(lex_event("CheckTicketStatus", TicketId="COUNTER"), None)
        self.assertIn("couldn't find", out["messages"][0]["content"])
        handler.table.get_item.assert_called_once()


class UnknownIntentTests(unittest.TestCase):
    def test_unknown_intent(self):
        out = handler.lambda_handler(lex_event("SomethingElse"), None)
        self.assertEqual(out["sessionState"]["intent"]["state"], "Failed")


if __name__ == "__main__":
    unittest.main()
