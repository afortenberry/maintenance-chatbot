"""Public chat endpoint for the website widget.

Browser --POST /chat {sessionId, text}--> API Gateway --> this Lambda --> Lex RecognizeText
The browser never talks to AWS directly and never holds credentials.
"""

import json
import os
import re

import boto3

lex = boto3.client("lexv2-runtime")

BOT_ID = os.environ["BOT_ID"]
BOT_ALIAS_ID = os.environ["BOT_ALIAS_ID"]
LOCALE_ID = os.environ.get("LOCALE_ID", "en_US")
MAX_TEXT = 200
SESSION_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


def respond(status: int, body: dict) -> dict:
    return {"statusCode": status, "headers": {"Content-Type": "application/json"}, "body": json.dumps(body)}


def lambda_handler(event, context):
    try:
        payload = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return respond(400, {"error": "Body must be JSON"})

    session_id = str(payload.get("sessionId", ""))
    text = str(payload.get("text", "")).strip()

    # Validate input: this endpoint is public.
    if not SESSION_RE.match(session_id):
        return respond(400, {"error": "Invalid sessionId"})
    if not text or len(text) > MAX_TEXT:
        return respond(400, {"error": f"Message must be 1-{MAX_TEXT} characters"})

    result = lex.recognize_text(
        botId=BOT_ID,
        botAliasId=BOT_ALIAS_ID,
        localeId=LOCALE_ID,
        sessionId=session_id,
        text=text,
    )

    messages = [m["content"] for m in result.get("messages", []) if m.get("content")]
    state = result.get("sessionState", {}).get("intent", {}).get("state")
    return respond(200, {"messages": messages, "state": state})
