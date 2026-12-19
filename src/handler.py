"""Fulfillment for the maintenance request chatbot (Amazon Lex V2).

Lex handles the conversation: it figures out what the resident wants (the intent)
and collects the details (the slots). Once it has everything, it calls this
function, which does the business logic and writes the reply.

Intents handled:
  ReportMaintenance  -> creates a ticket in DynamoDB, replies with a ticket number
  CheckTicketStatus  -> looks up a ticket and replies with its status
"""

import logging
import os
import time
from datetime import datetime, timezone

import boto3

logger = logging.getLogger()
logger.setLevel(logging.INFO)

table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
EMERGENCY_PHONE = os.environ.get("EMERGENCY_PHONE", "the emergency maintenance line")

TICKET_TTL_DAYS = int(os.environ.get("TICKET_TTL_DAYS", "0"))  # 0 = keep forever

COUNTER_KEY = "COUNTER"
FIRST_TICKET = 1000


# ---------- helpers ----------------------------------------------------------

def slot_value(intent: dict, name: str):
    """Lex sends each slot as {"value": {"interpretedValue": ...}} or None if empty."""
    slot = (intent.get("slots") or {}).get(name)
    if not slot or not slot.get("value"):
        return None
    return slot["value"].get("interpretedValue") or slot["value"].get("originalValue")


def close(intent: dict, message: str, state: str = "Fulfilled") -> dict:
    """Build the response that tells Lex the conversation for this intent is done."""
    intent["state"] = state
    return {
        "sessionState": {"dialogAction": {"type": "Close"}, "intent": intent},
        "messages": [{"contentType": "PlainText", "content": message}],
    }


def next_ticket_id() -> str:
    """Atomic counter in DynamoDB: safe even if two residents report at the same moment."""
    result = table.update_item(
        Key={"ticket_id": COUNTER_KEY},
        UpdateExpression="ADD next_id :one",
        ExpressionAttributeValues={":one": 1},
        ReturnValues="UPDATED_NEW",
    )
    return str(FIRST_TICKET + int(result["Attributes"]["next_id"]))


# ---------- intents ----------------------------------------------------------

def report_maintenance(intent: dict) -> dict:
    unit = (slot_value(intent, "UnitNumber") or "").upper()
    issue = (slot_value(intent, "IssueType") or "other").lower()
    urgency = (slot_value(intent, "Urgency") or "routine").lower()

    ticket_id = next_ticket_id()
    item = {
        "ticket_id": ticket_id,
        "unit": unit,
        "issue_type": issue,
        "urgency": urgency,
        "status": "Open",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    if TICKET_TTL_DAYS > 0:
        # DynamoDB TTL deletes the item automatically after this Unix time (demo cleanup).
        item["expires_at"] = int(time.time()) + TICKET_TTL_DAYS * 86400
    table.put_item(Item=item)
    logger.info({"event": "ticket_created", "ticket_id": ticket_id, "issue": issue, "urgency": urgency})

    if urgency == "emergency":
        msg = (
            f"I've created emergency ticket #{ticket_id} for a {issue} issue in unit {unit}. "
            f"If anyone is in danger, or there's flooding, fire or a gas smell, call {EMERGENCY_PHONE} right now."
        )
    else:
        when = "within 24 hours" if urgency == "urgent" else "within 3 business days"
        msg = (
            f"Thanks! Ticket #{ticket_id} is open for a {issue} issue in unit {unit}. "
            f"A technician will reach out {when}. You can ask me for the status of ticket {ticket_id} anytime."
        )
    return close(intent, msg)


def check_ticket_status(intent: dict) -> dict:
    ticket_id = str(slot_value(intent, "TicketId") or "").strip()
    item = table.get_item(Key={"ticket_id": ticket_id}).get("Item") if ticket_id else None

    if not item or ticket_id == COUNTER_KEY:
        return close(intent, f"I couldn't find ticket #{ticket_id}. Please double-check the number.", "Failed")

    return close(
        intent,
        f"Ticket #{ticket_id} ({item['issue_type']} in unit {item['unit']}) is currently {item['status']}.",
    )


HANDLERS = {
    "ReportMaintenance": report_maintenance,
    "CheckTicketStatus": check_ticket_status,
}


def lambda_handler(event, context):
    intent = event["sessionState"]["intent"]
    name = intent["name"]
    logger.info({"event": "request", "intent": name, "source": event.get("invocationSource")})

    handler = HANDLERS.get(name)
    if handler is None:
        return close(intent, "Sorry, I can help report a maintenance issue or check a ticket's status.", "Failed")
    return handler(intent)
