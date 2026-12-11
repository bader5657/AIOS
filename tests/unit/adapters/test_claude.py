import base64
import io
import json
import unittest
from datetime import date
from types import SimpleNamespace
from unittest.mock import Mock

import anthropic
import httpx2
from PIL import Image

from core.adapters.claude import (
    BRAIN_MAX_TOKENS,
    DEFAULT_MODEL,
    ClaudeAdminBrainModel,
    ClaudeDeliveryNoteReader,
    ClaudeUnavailable,
)
from core.app.admin_brain import SCHEMA
from core.app.goods_receipt_photo import MAX_PHOTO_BYTES

KEY = "sk-ant-test-key"
READING = {"supplier": "PT A", "document_number": "SJ-1", "date_text": "19 Sep 2026", "items": []}
REQUEST = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


def picture(width=40, height=30):
    output = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(output, format="PNG")
    return output.getvalue()


def client(text, stop="end_turn"):
    mock = Mock()
    mock.messages.create.return_value = SimpleNamespace(
        stop_reason=stop,
        content=[SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=text)])
    return mock


def failing(error):
    mock = Mock()
    mock.messages.create.side_effect = error
    return mock


class ClaudeAdminBrainModelTests(unittest.TestCase):
    def test_asks_haiku_for_one_json_command(self):
        api = client(json.dumps({"perintah": "piutang"}))
        model = ClaudeAdminBrainModel(KEY, client=api)
        self.assertEqual(model.answer("aturan", "siapa yang masih utang?", SCHEMA), {"perintah": "piutang"})
        request = api.messages.create.call_args.kwargs
        self.assertEqual(DEFAULT_MODEL, "claude-haiku-5-5")
        self.assertEqual((request["model"], request["max_tokens"]), (DEFAULT_MODEL, BRAIN_MAX_TOKENS))
        self.assertEqual(request["system"], "aturan")
        self.assertEqual(request["messages"], [{"role": "user", "content": "siapa yang masih utang?"}])
        self.assertEqual(request["output_config"]["effort"], "low")
        schema = request["output_config"]["format"]["schema"]
        self.assertEqual(request["output_config"]["format"]["type"], "json_schema")
        self.assertIs(schema["additionalProperties"], False)
        self.assertNotIn("additionalProperties", SCHEMA)  # The shared schema is not changed.
        # Claude Haiku 5.5 rejects sampling parameters such as temperature.
        self.assertFalse({"temperature", "top_p", "top_k", "thinking"} & set(request))
        self.assertNotIn(KEY, json.dumps(request))

    def test_another_model_from_the_settings(self):
        api = client('{"perintah": ""}')
        ClaudeAdminBrainModel(KEY, "claude-sonnet-5-5", client=api).answer("a", "b", SCHEMA)
        self.assertEqual(api.messages.create.call_args.kwargs["model"], "claude-sonnet-5-5")

    def test_failures_raise_with_the_status_only(self):
        cases = (
            (client("{}", stop="max_tokens"), None),
            (client("{}", stop="refusal"), None),
            (client("bukan json"), None),
            (failing(anthropic.AuthenticationError(
                "bad key", response=httpx2.Response(401, request=REQUEST), body=None)), 401),
            (failing(anthropic.APIStatusError(
                "no credit", response=httpx2.Response(402, request=REQUEST), body=None)), 402),
            (failing(anthropic.APIConnectionError(request=REQUEST)), None),
            (failing(anthropic.APITimeoutError(request=REQUEST)), None),
        )
        for api, status in cases:
            with self.subTest(status=status), self.assertRaises(ClaudeUnavailable) as caught:
                ClaudeAdminBrainModel(KEY, client=api).answer("a", "b", SCHEMA)
            self.assertEqual(caught.exception.status, status)
            self.assertNotIn(KEY, str(caught.exception))

    def test_a_key_is_required_and_the_sdk_waits_briefly(self):
        with self.assertRaises(ValueError):
            ClaudeAdminBrainModel("")
        model = ClaudeAdminBrainModel(KEY)
        self.assertIsInstance(model._client, anthropic.Anthropic)
        self.assertEqual((model._client.max_retries, model._client.timeout), (1, 30.0))


class ClaudeDeliveryNoteReaderTests(unittest.TestCase):
    def test_one_request_with_resized_jpeg_and_schema_in_instructions(self):
        api = client(json.dumps(READING))
        reader = ClaudeDeliveryNoteReader(KEY, client=api)
        self.assertEqual((reader.name, reader.daily_limit), ("Claude", 30))
        self.assertEqual(reader.read(picture(3000, 2000)), READING)
        self.assertEqual(api.messages.create.call_count, 1)
        request = api.messages.create.call_args.kwargs
        self.assertEqual(request["model"], "claude-haiku-5-5")
        self.assertEqual(request["output_config"], {"effort": "medium"})
        self.assertIn("JSON schema", request["system"])
        self.assertFalse({"temperature", "top_p", "top_k"} & set(request))
        image, words = request["messages"][0]["content"]
        self.assertEqual(words, {"type": "text", "text": "Read this delivery note."})
        self.assertEqual(image["source"]["media_type"], "image/jpeg")
        sent = Image.open(io.BytesIO(base64.standard_b64decode(image["source"]["data"])))
        self.assertEqual((sent.format, max(sent.size)), ("JPEG", 1600))
        self.assertNotIn(KEY, json.dumps(request))

    def test_other_papers_pass_their_own_instructions(self):
        api = client(json.dumps({"x": 1}))
        ClaudeDeliveryNoteReader(KEY, client=api).read(picture(), instructions="Baca PO.", schema={"type": "object"},
                                                       request="Read this PO.")
        request = api.messages.create.call_args.kwargs
        self.assertTrue(request["system"].startswith("Baca PO. "))
        self.assertEqual(request["messages"][0]["content"][1]["text"], "Read this PO.")

    def test_daily_limit_counts_attempts_and_resets_next_day(self):
        day = [date(2026, 12, 11)]
        api = client(json.dumps(READING))
        reader = ClaudeDeliveryNoteReader(KEY, daily_limit=2, client=api, today=lambda: day[0])
        reader.read(picture())
        api.messages.create.side_effect = anthropic.APIConnectionError(request=REQUEST)
        with self.assertRaises(ClaudeUnavailable):
            reader.read(picture())
        with self.assertRaises(ClaudeUnavailable) as caught:
            reader.read(picture())
        self.assertEqual(caught.exception.status, "limit")
        self.assertEqual(api.messages.create.call_count, 2)
        day[0] = date(2026, 12, 12)
        api.messages.create.side_effect = None
        self.assertEqual(reader.read(picture()), READING)

    def test_bad_photos_never_reach_claude(self):
        api = client("{}")
        reader = ClaudeDeliveryNoteReader(KEY, client=api)
        for image in (b"", "text", b"x" * (MAX_PHOTO_BYTES + 1)):
            with self.assertRaises(ValueError):
                reader.read(image)
        api.messages.create.assert_not_called()

    def test_a_key_is_required_and_the_sdk_waits_longer_for_photos(self):
        with self.assertRaises(ValueError):
            ClaudeDeliveryNoteReader(None)
        reader = ClaudeDeliveryNoteReader(KEY)
        self.assertEqual((reader._client.max_retries, reader._client.timeout), (1, 120.0))


if __name__ == "__main__":
    unittest.main()
