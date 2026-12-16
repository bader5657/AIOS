"""Pengenal jenis foto over Telegram (rencana Q1). No real data here."""
import asyncio
import base64
import io
import json
import os
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

import httpx
from PIL import Image

from test_telegram_customer_registration import callback
from test_telegram_purchase_order import photo_event
from core.adapters.ollama_goods_reader import DEFAULT_MODEL, OllamaDeliveryNoteReader
from core.adapters.telegram.goods_receipt import PHOTO_TASKS, PhotoReaders
from core.adapters.telegram.photo_kind import (
    WAITING, CaptionedPhoto, PhotoClassifier, configured_photo_kind, handle_photo_kind, handle_photo_kind_callback,
)
from core.adapters.telegram.transfer_proof import handle_transfer_proof
from core.app.business_members import Reply
from core.app.photo_kind import PHOTO_KIND_INSTRUCTIONS, PHOTO_KIND_SCHEMA


def jpeg(width=1200, height=900):
    output = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(output, format="JPEG")
    return output.getvalue()


def local(answer):
    http = Mock()
    http.post.return_value = httpx.Response(
        200, json={"done": True, "done_reason": "stop", "message": {"content": json.dumps(answer)}},
        request=httpx.Request("POST", "http://127.0.0.1:11434/api/chat"))
    return http


def classifier(answer=None, http=None, allowed=True):
    http = http or local(answer or {"kind": "bukti_transfer", "title_text": "Transfer Berhasil", "sure": True})
    reader = OllamaDeliveryNoteReader(model="qwen3.5:4b", client=http, max_side=768, think=False, keep_alive="60m")
    service = Mock()
    service.authorized.return_value = allowed
    service.guess.return_value = ("0123456789ab", Reply(7, "📷 Foto ini sepertinya bukti transfer"))
    return PhotoClassifier(service, reader), http


def picture_event(caption=None):
    event, bot, photo = photo_event(caption)
    photo.get_file.return_value.download_as_bytearray = AsyncMock(return_value=bytearray(jpeg()))
    return event, bot, photo


class TelegramPhotoKindTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        pace = patch("core.adapters.telegram.business_members.asyncio.sleep", AsyncMock())
        pace.start()
        self.addCleanup(pace.stop)
        WAITING.clear()

    async def look(self, event, found):
        handled = await handle_photo_kind(event, found)
        await asyncio.gather(*list(PHOTO_TASKS))
        return handled

    async def test_an_uncaptioned_photo_is_looked_at_by_the_local_ai_only(self):
        event, bot, _ = picture_event()
        found, http = classifier()
        self.assertTrue(await self.look(event, found))
        url = http.post.call_args.args[0]
        body = http.post.call_args.kwargs["json"]
        self.assertEqual(url, "http://127.0.0.1:11434/api/chat")
        self.assertEqual((body["model"], body["think"], body["keep_alive"]), ("qwen3.5:4b", False, "60m"))
        self.assertEqual((body["format"], body["messages"][0]["content"]), (PHOTO_KIND_SCHEMA, PHOTO_KIND_INSTRUCTIONS))
        sent = Image.open(io.BytesIO(base64.standard_b64decode(body["messages"][0]["images"][0])))
        self.assertEqual(max(sent.size), 768)
        actor, reading = found.service.guess.call_args.args
        self.assertEqual((actor.user_id, reading["kind"]), (7, "bukti_transfer"))
        self.assertEqual(bot.send_message.await_args.args[1], "📷 Foto ini sepertinya bukti transfer")
        self.assertIs(WAITING["0123456789ab"], event.message)

    async def test_a_failed_look_still_asks(self):
        event, _, _ = picture_event()
        http = Mock()
        http.post.side_effect = httpx.ConnectError("down")
        found, _ = classifier(http=http)
        self.assertTrue(await self.look(event, found))
        self.assertIsNone(found.service.guess.call_args.args[1])

    async def test_captioned_forwarded_strangers_and_off_keep_todays_path(self):
        for caption in ("barang masuk", "apa saja"):
            event, _, _ = picture_event(caption)
            found, http = classifier()
            self.assertFalse(await self.look(event, found))
            http.post.assert_not_called()
        event, _, photo = picture_event()
        event.message.forward_origin = object()
        self.assertFalse(await self.look(event, classifier()[0]))
        event, _, photo = picture_event()
        found, http = classifier(allowed=False)
        self.assertFalse(await self.look(event, found))
        photo.get_file.assert_not_called()
        event, _, _ = picture_event()
        self.assertFalse(await self.look(event, None))
        with patch.dict(os.environ, {"AIOS_GOODS_RECEIPT_ENABLED": "1"}, clear=True):
            self.assertIsNone(configured_photo_kind())

    async def test_ya_sends_the_photo_down_the_business_chain_with_the_caption(self):
        event, _, _ = picture_event()
        WAITING["0123456789ab"] = event.message
        found, _ = classifier()
        found.service.press.return_value = ([], "0123456789ab", "bukti transfer")
        update, query, _ = callback("fq:0123456789ab:y", user_id=7)
        route = AsyncMock(return_value=True)
        self.assertTrue(await handle_photo_kind_callback(update, found, route))
        routed = route.await_args.args[0]
        self.assertEqual((routed.message.caption, routed.message.text), ("bukti transfer", None))
        self.assertIs(routed.message.photo, event.message.photo)
        self.assertNotIn("0123456789ab", WAITING)
        query.edit_message_reply_markup.assert_awaited_once()

    async def test_maksud_anda_keeps_the_photo_until_jalankan_then_routes_the_existing_caption(self):
        from contextlib import contextmanager
        from core.app.customer_registration import Actor
        from core.app.photo_kind import PhotoKinds

        class Tx:
            def owner(self):
                return (42, True)

            def active_member(self, user_id):
                return None

        @contextmanager
        def transactions():
            yield Tx()

        service = PhotoKinds(transactions)
        token, _ = service.guess(Actor(42, 42, "private", False), {"kind": "po", "title_text": "", "sure": True})
        event, _, _ = picture_event()
        WAITING[token] = event.message
        found = PhotoClassifier(service, None)
        route = AsyncMock(return_value=True)
        update, query, bot = callback(f"fq:{token}:y", user_id=42)
        self.assertTrue(await handle_photo_kind_callback(update, found, route))
        route.assert_not_awaited()
        self.assertIs(WAITING[token], event.message)  # kept for Jalankan
        maksud = bot.send_message.await_args
        self.assertTrue(maksud.args[1].startswith("🧠 Maksud Anda:\ncatat po"))
        jalankan = maksud.kwargs["reply_markup"].inline_keyboard[0][0].callback_data
        update, query, _ = callback(jalankan, user_id=42)
        self.assertTrue(await handle_photo_kind_callback(update, found, route))
        routed = route.await_args.args[0]
        self.assertEqual((routed.message.caption, routed.message.text), ("catat po", None))
        self.assertIs(routed.message.photo, event.message.photo)
        self.assertNotIn(token, WAITING)
        query.edit_message_reply_markup.assert_awaited_once()

    async def test_q1c_a_transfer_guess_is_read_by_the_local_reader_never_the_fast_one(self):
        event, _, _ = picture_event()
        reading = {"direction_text": "keluar", "amount_text": "Rp 123.456", "date_text": "", "sender_name": "",
                   "recipient_name": "", "note_text": "", "status_text": ""}
        slow_http = local(reading)
        slow = OllamaDeliveryNoteReader(client=slow_http)
        fast = Mock()
        fast.read.side_effect = AssertionError("a finance photo must never reach an outside AI")
        proofs = Mock()
        proofs.authorized.return_value = None
        proofs.prepare.return_value = [Reply(42, "🧾 Bukti transfer")]
        routed = CaptionedPhoto(event.message, "bukti transfer", SimpleNamespace(id=7))
        update = SimpleNamespace(message=routed, effective_user=event.effective_user, effective_chat=event.effective_chat)
        self.assertTrue(await handle_transfer_proof(update, proofs, PhotoReaders(slow, fast)))
        await asyncio.gather(*list(PHOTO_TASKS))
        fast.read.assert_not_called()
        self.assertEqual(slow_http.post.call_args.kwargs["json"]["model"], DEFAULT_MODEL)
        self.assertEqual(proofs.prepare.call_args.args[1], reading)

    async def test_other_buttons_and_answers_without_a_caption(self):
        found, _ = classifier()
        update, _, _ = callback("fbt:0123456789ab:y", user_id=7)
        self.assertFalse(await handle_photo_kind_callback(update, found, AsyncMock()))
        found.service.press.return_value = ([Reply(42, "Dibatalkan.")], "0123456789ab", None)
        WAITING["0123456789ab"] = object()
        update, _, bot = callback("fq:0123456789ab:b", user_id=7)
        route = AsyncMock()
        self.assertTrue(await handle_photo_kind_callback(update, found, route))
        route.assert_not_awaited()
        self.assertNotIn("0123456789ab", WAITING)
        self.assertEqual(bot.send_message.await_args.args[1], "Dibatalkan.")


class OllamaReaderOptionsTests(unittest.TestCase):
    def test_defaults_are_unchanged(self):
        http = local({"items": []})
        OllamaDeliveryNoteReader(client=http).read(jpeg())
        body = http.post.call_args.kwargs["json"]
        self.assertNotIn("think", body)
        self.assertNotIn("keep_alive", body)
        sent = Image.open(io.BytesIO(base64.standard_b64decode(body["messages"][0]["images"][0])))
        self.assertEqual(sent.size, (1200, 900))


if __name__ == "__main__":
    unittest.main()
