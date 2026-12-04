import base64
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from core.adapters.anthropic_goods_reader import AnthropicDeliveryNoteReader, ReadingRefused
from core.app.goods_receipt_photo import MAX_PHOTO_BYTES, READING_SCHEMA


def response(stop_reason="end_turn", text='{"items": []}'):
    content = [SimpleNamespace(type="thinking", thinking="")]
    if text is not None:
        content.append(SimpleNamespace(type="text", text=text))
    return SimpleNamespace(stop_reason=stop_reason, content=content)


class AnthropicGoodsReaderTests(unittest.TestCase):
    def test_request_sends_photo_schema_and_fallback(self):
        client = Mock()
        client.beta.messages.create.return_value = response(text=json.dumps({"items": [1]}))
        self.assertEqual(AnthropicDeliveryNoteReader(None, client=client).read(b"jpeg"), {"items": [1]})
        kwargs = client.beta.messages.create.call_args.kwargs
        self.assertEqual(kwargs["model"], "claude-opus-5-5")
        self.assertEqual(kwargs["fallbacks"], "default")
        self.assertEqual(kwargs["betas"], ["server-side-fallback-2026-07-01"])
        self.assertEqual(kwargs["output_config"]["format"], {"type": "json_schema", "schema": READING_SCHEMA})
        image = kwargs["messages"][0]["content"][0]
        self.assertEqual(image["source"]["media_type"], "image/jpeg")
        self.assertEqual(base64.standard_b64decode(image["source"]["data"]), b"jpeg")
        self.assertNotIn("temperature", kwargs)

    def test_model_can_be_configured(self):
        client = Mock()
        client.beta.messages.create.return_value = response()
        AnthropicDeliveryNoteReader(None, model="claude-sonnet-5-5", client=client).read(b"x")
        self.assertEqual(client.beta.messages.create.call_args.kwargs["model"], "claude-sonnet-5-5")

    def test_refusal_truncation_and_missing_text_raise(self):
        for answer in (response("refusal"), response("max_tokens"), response(text=None)):
            client = Mock()
            client.beta.messages.create.return_value = answer
            with self.subTest(answer=answer), self.assertRaises(ReadingRefused):
                AnthropicDeliveryNoteReader(None, client=client).read(b"x")

    def test_photo_and_key_are_required(self):
        client = Mock()
        for image in (b"", "text", b"x" * (MAX_PHOTO_BYTES + 1)):
            with self.subTest(size=len(image)), self.assertRaises(ValueError):
                AnthropicDeliveryNoteReader(None, client=client).read(image)
        client.beta.messages.create.assert_not_called()
        with self.assertRaises(ValueError):
            AnthropicDeliveryNoteReader("")


if __name__ == "__main__":
    unittest.main()
