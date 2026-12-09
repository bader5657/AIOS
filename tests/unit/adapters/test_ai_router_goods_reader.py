import base64
import io
import json
import unittest
from datetime import date
from unittest.mock import Mock

import httpx
from PIL import Image

from core.adapters.ai_router_goods_reader import (
    DEFAULT_MODEL,
    DEFAULT_URL,
    MAX_TOKENS,
    AiRouterDeliveryNoteReader,
    RouterUnavailable,
)
from core.app.goods_receipt_photo import MAX_PHOTO_BYTES

KEY = "sk-test-key"
READING = {"supplier": "PT A", "document_number": "SJ-1", "date_text": "19 Sep 2026", "items": []}


def picture(width=40, height=30):
    output = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(output, format="PNG")
    return output.getvalue()


def answer(text, stop="end_turn"):
    return {"content": [{"type": "text", "text": text}], "stop_reason": stop}


def client(body, status=200):
    mock = Mock()
    mock.post.return_value = httpx.Response(status, json=body, request=httpx.Request("POST", DEFAULT_URL))
    return mock


class AiRouterGoodsReaderTests(unittest.TestCase):
    def test_one_request_with_key_header_cheap_model_and_resized_jpeg(self):
        http = client(answer(json.dumps(READING)))
        reader = AiRouterDeliveryNoteReader(KEY, client=http)
        self.assertEqual(reader.read(picture(3000, 2000)), READING)
        self.assertEqual(http.post.call_count, 1)
        url, = http.post.call_args.args
        body, headers = http.post.call_args.kwargs["json"], http.post.call_args.kwargs["headers"]
        self.assertEqual(url, "https://router.hostinger.com/v1/messages")
        self.assertEqual(headers["x-api-key"], KEY)
        self.assertEqual(headers["anthropic-version"], "2023-06-01")
        self.assertEqual((body["model"], body["max_tokens"]), (DEFAULT_MODEL, MAX_TOKENS))
        self.assertEqual(DEFAULT_MODEL, "claude-haiku-5.5")
        self.assertIn("JSON", body["system"])
        # Newer Claude models reject sampling parameters such as temperature.
        self.assertFalse({"temperature", "top_p", "top_k"} & set(body))
        image = body["messages"][0]["content"][0]["source"]
        self.assertEqual(image["media_type"], "image/jpeg")
        sent = Image.open(io.BytesIO(base64.standard_b64decode(image["data"])))
        self.assertEqual((sent.format, max(sent.size)), ("JPEG", 1600))
        self.assertNotIn(KEY, json.dumps(body))

    def test_json_inside_code_fence_is_accepted(self):
        reader = AiRouterDeliveryNoteReader(KEY, client=client(answer("```json\n" + json.dumps(READING) + "\n```")))
        self.assertEqual(reader.read(picture()), READING)

    def test_configured_model(self):
        http = client(answer("{}"))
        AiRouterDeliveryNoteReader(KEY, "claude-haiku-4.5", client=http).read(picture())
        self.assertEqual(http.post.call_args.kwargs["json"]["model"], "claude-haiku-4.5")

    def test_refusals_and_bad_answers_raise_with_status_and_never_retry(self):
        cases = [(client({"error": {"message": "Insufficient credits"}}, 402), 402),
                 (client({"error": {"message": "Invalid API key."}}, 401), 401),
                 (client(answer("{}", stop="max_tokens")), None),
                 (client(answer("tidak bisa dibaca")), None),
                 (client(answer("[1, 2]")), None)]
        for http, status in cases:
            with self.assertRaises(RouterUnavailable) as caught:
                AiRouterDeliveryNoteReader(KEY, client=http).read(picture())
            self.assertEqual(caught.exception.status, status)
            self.assertEqual(http.post.call_count, 1)
            self.assertNotIn("credits", str(caught.exception))

    def test_network_errors_become_router_unavailable_without_details(self):
        http = Mock()
        http.post.side_effect = httpx.ConnectTimeout("timed out to router.hostinger.com")
        with self.assertRaises(RouterUnavailable) as caught:
            AiRouterDeliveryNoteReader(KEY, client=http).read(picture())
        self.assertIsNone(caught.exception.status)
        self.assertNotIn("hostinger", str(caught.exception))

    def test_daily_cap_counts_attempts_and_resets_next_day(self):
        days = [date(2026, 12, 9)]
        http = client({"error": {}}, 500)
        reader = AiRouterDeliveryNoteReader(KEY, daily_limit=2, client=http, today=lambda: days[0])
        for _ in range(2):
            with self.assertRaises(RouterUnavailable):
                reader.read(picture())
        with self.assertRaises(RouterUnavailable) as caught:
            reader.read(picture())
        self.assertEqual(caught.exception.status, "limit")
        self.assertEqual(http.post.call_count, 2)
        days[0] = date(2026, 12, 10)
        with self.assertRaises(RouterUnavailable) as caught:
            reader.read(picture())
        self.assertEqual(caught.exception.status, 500)
        self.assertEqual(http.post.call_count, 3)

    def test_zero_limit_never_calls_the_router(self):
        http = client(answer("{}"))
        with self.assertRaises(RouterUnavailable):
            AiRouterDeliveryNoteReader(KEY, daily_limit=0, client=http).read(picture())
        http.post.assert_not_called()

    def test_key_required_and_photo_checked_before_sending(self):
        with self.assertRaises(ValueError):
            AiRouterDeliveryNoteReader("")
        http = client(answer("{}"))
        reader = AiRouterDeliveryNoteReader(KEY, client=http)
        for image in (b"", "x", b"x" * (MAX_PHOTO_BYTES + 1), b"not an image"):
            with self.assertRaises(ValueError):
                reader.read(image)
        http.post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
