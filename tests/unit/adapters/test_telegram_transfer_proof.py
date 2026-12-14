"""Bukti transfer dari foto over Telegram. Every name and amount here is made-up test data."""
import asyncio
import io
import json
import os
import unittest
from unittest.mock import AsyncMock, Mock, patch

import httpx
from PIL import Image

from test_telegram_business_members import members_update
from test_telegram_customer_registration import callback
from test_telegram_purchase_order import photo_event
from core.adapters.ollama_goods_reader import OllamaDeliveryNoteReader
from core.adapters.telegram.goods_receipt import PHOTO_TASKS, PhotoReaders, handle_goods_receipt
from core.adapters.telegram.purchase_order import handle_purchase_order
from core.adapters.telegram.sales import handle_sales
from core.adapters.telegram.transfer_proof import (
    configured_transfer_proof, handle_transfer_proof, handle_transfer_proof_callback, local_reader,
)
from core.app.business_members import Reply
from core.app.transfer_proof import TRANSFER_READING_INSTRUCTIONS, TRANSFER_READING_SCHEMA

READING = {"direction_text": "keluar", "amount_text": "Rp 123.456,00", "date_text": "12 Des 2026",
           "sender_name": "", "recipient_name": "CV KARTON UJI", "note_text": "", "status_text": "Berhasil"}


def jpeg():
    output = io.BytesIO()
    Image.new("RGB", (40, 30), "white").save(output, format="JPEG")
    return output.getvalue()


def ollama(answer=READING):
    """A real local reader whose HTTP client is a fake: no network."""
    http = Mock()
    http.post.return_value = httpx.Response(
        200, json={"done": True, "done_reason": "stop", "message": {"content": json.dumps(answer)}},
        request=httpx.Request("POST", "http://127.0.0.1:11434/api/chat"))
    return OllamaDeliveryNoteReader(client=http), http


def service(refusal=None):
    found = Mock()
    found.authorized.return_value = refusal
    found.prepare.return_value = [Reply(7, "🧾 Bukti transfer", (("✅ Ya", "fbt:0123456789ab:y"),))]
    found.handle.return_value = [Reply(7, "Bukti transfer dari foto: ...")]
    return found


def picture_event(caption="bukti transfer"):
    event, bot, photo = photo_event(caption)
    photo.get_file.return_value.download_as_bytearray = AsyncMock(return_value=bytearray(jpeg()))
    return event, bot, photo


class TelegramTransferProofTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        pace = patch("core.adapters.telegram.business_members.asyncio.sleep", AsyncMock())
        pace.start()
        self.addCleanup(pace.stop)

    async def read(self, event, found, reader):
        handled = await handle_transfer_proof(event, found, reader)
        await asyncio.gather(*list(PHOTO_TASKS))
        return handled

    async def test_read_by_the_local_ai_only_never_the_fast_reader(self):
        event, bot, _ = picture_event()
        found = service()
        slow, http = ollama()
        fast = Mock()
        fast.read.side_effect = AssertionError("a finance photo must never reach an outside AI")
        self.assertTrue(await self.read(event, found, PhotoReaders(slow, fast)))
        fast.read.assert_not_called()
        url = http.post.call_args.args[0]
        body = http.post.call_args.kwargs["json"]
        self.assertEqual(url, "http://127.0.0.1:11434/api/chat")
        self.assertEqual(body["format"], TRANSFER_READING_SCHEMA)
        self.assertEqual(body["messages"][0]["content"], TRANSFER_READING_INSTRUCTIONS)
        actor, reading, caption = found.prepare.call_args.args
        self.assertEqual((actor.user_id, reading, caption), (7, READING, "bukti transfer"))
        self.assertEqual(bot.send_message.await_args.args[1], "🧾 Bukti transfer")
        self.assertIn("AI lokal", event.message.reply_text.call_args_list[0].args[0])

    async def test_pemasukan_and_pengeluaran_captions_are_passed_on(self):
        for word in ("pemasukan", "Pengeluaran"):
            event, _, _ = picture_event(word)
            found = service()
            self.assertTrue(await self.read(event, found, ollama()[0]))
            self.assertEqual(found.prepare.call_args.args[2], word)
        picture, _, _ = picture_event(None)
        event, _ = members_update("pengeluaran")
        event.message.reply_to_message = picture.message
        found = service()
        self.assertTrue(await self.read(event, found, ollama()[0]))
        self.assertEqual(found.prepare.call_args.args[2], "pengeluaran")
        # Typed alone, without a photo, the words stay with the other handlers.
        for word in ("pemasukan", "pengeluaran"):
            event, _ = members_update(word)
            self.assertFalse(await handle_transfer_proof(event, service(), None))

    async def test_no_local_reader_means_no_reading_at_all(self):
        # Only a fast (outside) reader, or nothing: refuse instead of falling back to it.
        for reader in (None, Mock(), PhotoReaders(Mock(), Mock())):
            event, _, photo = picture_event()
            found = service()
            self.assertTrue(await self.read(event, found, reader))
            photo.get_file.assert_not_called()
            found.prepare.assert_not_called()
            self.assertIn("AI lokal belum diaktifkan", event.message.reply_text.call_args.args[0])
        self.assertIsNone(local_reader(PhotoReaders(Mock(), Mock())))

    async def test_reply_to_a_photo_and_the_bare_command(self):
        picture, _, _ = picture_event(None)
        event, _ = members_update("bukti transfer")
        event.message.reply_to_message = picture.message
        found = service()
        self.assertTrue(await self.read(event, found, ollama()[0]))
        found.prepare.assert_called_once()
        event, bot = members_update("Bukti Transfer")
        found = service()
        self.assertTrue(await self.read(event, found, ollama()[0]))
        found.handle.assert_called_once()
        found.prepare.assert_not_called()

    async def test_refused_before_download_and_bad_readings(self):
        event, _, photo = picture_event()
        found = service(refusal="Bukti transfer dicatat oleh Owner atau Admin.")
        reader, http = ollama()
        self.assertTrue(await self.read(event, found, reader))
        photo.get_file.assert_not_called()
        http.post.assert_not_called()
        self.assertIn("Owner atau Admin", event.message.reply_text.call_args.args[0])
        event, _, _ = picture_event()
        found = service()
        found.prepare.side_effect = ValueError("unexpected reading 123.456")
        self.assertTrue(await self.read(event, found, ollama()[0]))
        self.assertIn("belum bisa dibaca", event.message.reply_text.call_args.args[0])
        self.assertNotIn("123.456", event.message.reply_text.call_args.args[0])
        event, _, _ = picture_event()
        event.message.forward_origin = object()
        found = service()
        self.assertTrue(await self.read(event, found, ollama()[0]))
        found.authorized.assert_not_called()
        event, _, _ = picture_event()
        self.assertTrue(await self.read(event, None, ollama()[0]))
        self.assertIn("belum aktif", event.message.reply_text.call_args.args[0])

    async def test_other_photos_pass_and_other_readers_ignore_ours(self):
        for caption in (None, "baca nota", "barang masuk", "catat po", "transfer"):
            event, _, _ = picture_event(caption)
            self.assertFalse(await handle_transfer_proof(event, service(), ollama()[0]))
        for text in ("dompet", "masuk 1jt modal", None):
            event, _ = members_update(text)
            self.assertFalse(await handle_transfer_proof(event, service(), None))
        event, _, _ = picture_event()
        self.assertFalse(await handle_sales(event, Mock(), Mock()))
        event, _, _ = picture_event()
        self.assertFalse(await handle_purchase_order(event, Mock(), Mock()))
        event, _, _ = picture_event()
        self.assertFalse(await handle_goods_receipt(event, Mock(), Mock()))

    async def test_buttons(self):
        event, query, bot = callback("fbt:0123456789ab:y", user_id=42)
        found = service()
        found.press.return_value = [Reply(42, "✅ K-1 tercatat")]
        self.assertTrue(await handle_transfer_proof_callback(event, found))
        self.assertEqual(found.press.call_args.args[1], "fbt:0123456789ab:y")
        query.edit_message_reply_markup.assert_awaited_once()
        self.assertEqual(bot.send_message.await_args.args[1], "✅ K-1 tercatat")
        event, _, bot = callback("fbt:0123456789ab:y", user_id=42)
        found.press.side_effect = RuntimeError("host=db 123.456")
        self.assertTrue(await handle_transfer_proof_callback(event, found))
        self.assertNotIn("123.456", bot.send_message.await_args.args[1])
        event, _, _ = callback("fimp:0123456789ab:s", user_id=42)
        self.assertFalse(await handle_transfer_proof_callback(event, found))

    def test_configuration(self):
        self.assertIsNone(configured_transfer_proof(None))
        with patch.dict(os.environ, {"AIOS_FINANCE_OWN_NAMES": "Nama Uji Satu, Nama Uji Dua,"}, clear=True), \
                patch("core.adapters.postgres_goods_receipt.PostgresGoodsReceiptTransactions"):
            found = configured_transfer_proof(Mock(), None)
        self.assertEqual(found._own, ("Nama Uji Satu", "Nama Uji Dua"))


class RoutingTests(unittest.IsolatedAsyncioTestCase):
    async def test_main_routes_a_transfer_photo_before_any_other_reader(self):
        from types import SimpleNamespace
        from core.adapters.telegram import main
        event, _, _ = picture_event()
        found = service()
        context = SimpleNamespace(bot_data={"transfer_proof": found, "goods_photo_reader": ollama()[0]})
        with patch.object(main, "handle_products", AsyncMock(return_value=False)), \
                patch.object(main, "handle_members", AsyncMock(return_value=False)), \
                patch.object(main, "handle_suppliers", AsyncMock(return_value=False)), \
                patch.object(main, "handle_sales", AsyncMock(return_value=True)) as sales:
            self.assertTrue(await main.route_business(event, context))
            await asyncio.gather(*list(PHOTO_TASKS))
        sales.assert_not_awaited()
        found.prepare.assert_called_once()


if __name__ == "__main__":
    unittest.main()
