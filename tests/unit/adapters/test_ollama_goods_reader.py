import base64
import io
import json
import unittest
from unittest.mock import Mock

import httpx
from PIL import Image

from core.adapters.ollama_goods_reader import DEFAULT_MODEL, OllamaDeliveryNoteReader, ReadingFailed
from core.app.goods_receipt_photo import MAX_PHOTO_BYTES, READING_SCHEMA


def picture(width=40, height=30, kind="JPEG", orientation=None):
    output = io.BytesIO()
    exif = Image.Exif()
    if orientation:
        exif[0x0112] = orientation
    Image.new("RGB", (width, height), "white").save(output, format=kind, exif=exif)
    return output.getvalue()


def sent(http):
    data = base64.standard_b64decode(http.post.call_args.kwargs["json"]["messages"][0]["images"][0])
    return Image.open(io.BytesIO(data))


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
        self.assertEqual(OllamaDeliveryNoteReader(client=http).read(picture()), {"items": [1]})
        url, = http.post.call_args.args
        body = http.post.call_args.kwargs["json"]
        self.assertEqual(url, "http://127.0.0.1:11434/api/chat")
        self.assertEqual(body["model"], DEFAULT_MODEL)
        self.assertIs(body["stream"], False)
        self.assertEqual(body["format"], READING_SCHEMA)
        self.assertEqual(body["options"]["temperature"], 0)
        self.assertEqual((sent(http).format, sent(http).size), ("JPEG", (40, 30)))

    def test_configured_url_and_model(self):
        http = client(done("{}"))
        OllamaDeliveryNoteReader("http://10.0.0.5:11434/", "qwen2.5vl:3b", client=http).read(picture())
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
                OllamaDeliveryNoteReader(client=client(answer)).read(picture())
        with self.assertRaises(httpx.HTTPStatusError):
            OllamaDeliveryNoteReader(client=client({"error": "model not found"}, 404)).read(picture())
        with self.assertRaises(ValueError):
            OllamaDeliveryNoteReader(client=client(done("not json"))).read(picture())

    def test_large_rotated_or_png_images_are_sent_upright_and_small(self):
        http = client(done("{}"))
        reader = OllamaDeliveryNoteReader(client=http)
        reader.read(picture(4000, 3000))
        self.assertEqual(sent(http).size, (1600, 1200))
        reader.read(picture(400, 300, orientation=6))  # phone held sideways
        self.assertEqual(sent(http).size, (300, 400))
        reader.read(picture(50, 20, kind="PNG"))
        self.assertEqual((sent(http).format, sent(http).size), ("JPEG", (50, 20)))

    def test_not_an_image_is_refused_before_sending(self):
        http = client(done("{}"))
        with self.assertRaises(ValueError):
            OllamaDeliveryNoteReader(client=http).read(b"%PDF-1.7 not a picture")
        http.post.assert_not_called()

    def test_photo_must_be_present_and_bounded(self):
        http = client(done("{}"))
        for image in (b"", "jpeg", b"x" * (MAX_PHOTO_BYTES + 1)):
            with self.subTest(size=len(image)), self.assertRaises(ValueError):
                OllamaDeliveryNoteReader(client=http).read(image)
        http.post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
