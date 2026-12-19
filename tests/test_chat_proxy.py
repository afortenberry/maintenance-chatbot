import json
import os
import sys
import unittest
from unittest import mock

os.environ.update(BOT_ID="BOT123", BOT_ALIAS_ID="ALIAS1", AWS_DEFAULT_REGION="us-east-1")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

with mock.patch("boto3.client"):
    import chat_proxy  # noqa: E402


def call(body):
    return chat_proxy.lambda_handler({"body": json.dumps(body) if isinstance(body, dict) else body}, None)


class ChatProxyTests(unittest.TestCase):
    def setUp(self):
        chat_proxy.lex = mock.Mock()
        chat_proxy.lex.recognize_text.return_value = {
            "messages": [{"contentType": "PlainText", "content": "What's your unit number?"}],
            "sessionState": {"intent": {"name": "ReportMaintenance", "state": "InProgress"}},
        }

    def test_passes_message_to_lex(self):
        out = call({"sessionId": "abc12345", "text": "my sink is leaking"})
        self.assertEqual(out["statusCode"], 200)
        self.assertEqual(json.loads(out["body"])["messages"], ["What's your unit number?"])
        kwargs = chat_proxy.lex.recognize_text.call_args.kwargs
        self.assertEqual(kwargs["botAliasId"], "ALIAS1")
        self.assertEqual(kwargs["sessionId"], "abc12345")

    def test_rejects_bad_session(self):
        self.assertEqual(call({"sessionId": "../etc", "text": "hi"})["statusCode"], 400)
        chat_proxy.lex.recognize_text.assert_not_called()

    def test_rejects_long_text(self):
        self.assertEqual(call({"sessionId": "abc12345", "text": "x" * 201})["statusCode"], 400)

    def test_rejects_non_json(self):
        self.assertEqual(call("not json")["statusCode"], 400)


if __name__ == "__main__":
    unittest.main()
