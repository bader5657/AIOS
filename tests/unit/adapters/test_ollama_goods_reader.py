import base64
import json
import unittest
from unittest.mock import Mock

import httpx

from core.adapters.ollama_goods_reader import DEFAULT_MODEL, OllamaDeliveryNoteReader, ReadingFailed
from core.app.goods_receipt_photo import MAX_PHOTO_BYTES, READING_SCHEMA


def client(answer, status=200):
    mock = Mock()
    mock.post.return_value = httpx.Response(
        status, json=answer, request=httpx.Request("POST", "http://127.0.0.1:11434/api/chat"))
    return mock


def done(content):
    return {"done": True, "done_reason": "stop", "message": {"role": "assistant", "content": content}}


class OllamaGoodsReaderTests(unittest.TestCase):
    def test_request_sends_photo_schema_and_fixed_options_to_local_ollama(self):
        http = client(done(json.dumps({"items": [1]})))
        self.assertEqual(OllamaDeliveryNoteReader(client=http).read(b"jpeg"), {"items": [1]})
        url, = http.post.call_args.args
        body = http.post.call_args.kwargs["json"]
        self.assertEqual(url, "http://127.0.0.1:11434/api/chat")
        self.assertEqual(body["model"], DEFAULT_MODEL)
        self.assertIs(body["stream"], False)
        self.assertEqual(body["format"], READING_SCHEMA)
        self.assertEqual(body["options"]["temperature"], 0)
        self.assertEqual(base64.standard_b64decode(body["messages"][0]["images"][0]), b"jpeg")

    def test_configured_url_and_model(self):
        http = client(done("{}"))
        OllamaDeliveryNoteReader("http://10.0.0.5:11434/", "qwen2.5vl:3b", client=http).read(b"x")
        self.assertEqual(http.post.call_args.args[0], "http://10.0.0.5:11434/api/chat")
        self.assertEqual(http.post.call_args.kwargs["json"]["model"], "qwen2.5vl:3b")

    def test_only_local_or_private_plain_urls(self):
        for url in ("http://ollama.example.com:11434", "http://8.8.8.8:11434", "https://127.0.0.1:11434",
                    "http://127.0.0.1", "http://u:p@127.0.0.1:11434", "http://127.0.0.1:11434/x",
                    "http://0.0.0.0:11434"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                OllamaDeliveryNoteReader(url, client=Mock())
        OllamaDeliveryNoteReader("http://localhost:11434", client=Mock())

    def test_incomplete_or_failed_answers_raise(self):
        for answer in ({"done": False, "message": {"content": "{}"}},
                       {"done": True, "done_reason": "length", "message": {"content": "{"}},
                       {"done": True, "done_reason": "stop", "message": {}}):
            with self.subTest(answer=answer), self.assertRaises(ReadingFailed):
                OllamaDeliveryNoteReader(client=client(answer)).read(b"x")
        with self.assertRaises(httpx.HTTPStatusError):
            OllamaDeliveryNoteReader(client=client({"error": "model not found"}, 404)).read(b"x")
        with self.assertRaises(ValueError):
            OllamaDeliveryNoteReader(client=client(done("not json"))).read(b"x")

    def test_photo_must_be_present_and_bounded(self):
        http = client(done("{}"))
        for image in (b"", "jpeg", b"x" * (MAX_PHOTO_BYTES + 1)):
            with self.subTest(size=len(image)), self.assertRaises(ValueError):
                OllamaDeliveryNoteReader(client=http).read(image)
        http.post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
