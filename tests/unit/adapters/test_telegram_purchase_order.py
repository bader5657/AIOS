import asyncio
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from test_telegram_business_members import members_update
from test_telegram_customer_registration import callback
from core.adapters.ai_router_goods_reader import RouterUnavailable
from core.adapters.telegram.goods_receipt import PHOTO_TASKS, PhotoReaders, handle_goods_receipt
from core.adapters.telegram.purchase_order import (
    configured_purchase_order, handle_purchase_order, handle_purchase_order_callback,
)
from core.app.business_members import Reply
from core.app.purchase_order_photo import PO_READING_INSTRUCTIONS, PO_READING_SCHEMA

TOKEN = "po:" + "a" * 48
READING = {"supplier": "PT. UNIVERSAL JASA KEMAS", "document_number": "", "date_text": "2 Sep 2026",
           "category": "EF", "dp_text": "19.439.000", "unclear": [],
           "items": [{"size_text": "1175x525", "grammage_text": "TL K125/M125/M125",
                      "quantity_text": "6000 lbr", "price_text": "Rp. 2882"}]}


def photo_event(caption="catat po"):
    event, bot = members_update(None)
    photo = SimpleNamespace(file_size=1000, get_file=AsyncMock(return_value=SimpleNamespace(
        download_as_bytearray=AsyncMock(return_value=bytearray(b"jpeg")))))
    event.message.photo = [SimpleNamespace(file_size=1), photo]
    event.message.caption = caption
    return event, bot, photo


class TelegramPurchaseOrderTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        pace = patch("core.adapters.telegram.business_members.asyncio.sleep", AsyncMock())
        pace.start()
        self.addCleanup(pace.stop)

    async def read(self, event, service, reader):
        handled = await handle_purchase_order(event, service, reader)
        await asyncio.gather(*list(PHOTO_TASKS))
        return handled

    async def test_po_photo_is_read_with_the_po_instructions_then_previewed(self):
        event, bot, photo = photo_event()
        service = Mock()
        service.authorized.return_value = True
        service.prepare_read.return_value = [Reply(7, "Periksa PO:", (("✅ Simpan", TOKEN),))]
        fast, slow = Mock(), Mock()
        fast.read.return_value = READING
        self.assertTrue(await self.read(event, service, PhotoReaders(slow, fast)))
        args, kwargs = fast.read.call_args
        self.assertEqual(args, (b"jpeg",))
        self.assertEqual((kwargs["instructions"], kwargs["schema"]), (PO_READING_INSTRUCTIONS, PO_READING_SCHEMA))
        slow.read.assert_not_called()
        actor, message_id, form, notes = service.prepare_read.call_args.args
        self.assertEqual((actor.user_id, message_id), (7, 10))
        self.assertIn("EF 1175x525 K125/M125/M125; 6000; 2882", form)
        self.assertIn("DP diminta: 19.439.000", form)
        texts = [call.args[0] for call in event.message.reply_text.call_args_list]
        self.assertIn("Membaca foto PO", texts[0])
        self.assertIn("Supplier: PT. UNIVERSAL JASA KEMAS", texts[1])
        self.assertEqual(bot.send_message.await_args.kwargs["reply_markup"].inline_keyboard[0][0].callback_data, TOKEN)

    async def test_router_failure_falls_back_to_local_ai(self):
        event, _, _ = photo_event()
        service = Mock()
        service.authorized.return_value = True
        service.prepare_read.return_value = []
        fast, slow = Mock(), Mock()
        service.owner_chat.return_value = 1
        event.message.get_bot = Mock(return_value=Mock(send_message=AsyncMock()))
        fast.read.side_effect = RouterUnavailable("HTTP error", status=500)
        slow.read.return_value = READING
        self.assertTrue(await self.read(event, service, PhotoReaders(slow, fast)))
        self.assertEqual(slow.read.call_args.kwargs["schema"], PO_READING_SCHEMA)
        self.assertIn("2882", service.prepare_read.call_args.args[2])
        # Like delivery notes, the Owner hears once a day that the paid reader refused.
        owner, text = event.message.get_bot.return_value.send_message.await_args.args
        self.assertEqual(owner, 1)
        self.assertIn("menolak membaca foto (kode 500)", text)

    async def test_karyawan_and_strangers_never_trigger_a_download(self):
        event, _, photo = photo_event()
        service = Mock()
        service.authorized.return_value = False
        reader = Mock()
        self.assertTrue(await self.read(event, service, reader))
        photo.get_file.assert_not_called()
        reader.read.assert_not_called()
        self.assertIn("Owner dan Admin", event.message.reply_text.call_args.args[0])

    async def test_unreadable_photo_and_disabled(self):
        event, _, _ = photo_event()
        service = Mock()
        service.authorized.return_value = True
        reader = Mock()
        reader.read.return_value = {"items": "x"}
        self.assertTrue(await self.read(event, service, reader))
        self.assertIn("belum bisa dibaca", event.message.reply_text.call_args.args[0])
        service.prepare_read.assert_not_called()
        event, _, _ = photo_event()
        self.assertTrue(await self.read(event, None, reader))
        self.assertIn("belum diaktifkan", event.message.reply_text.call_args.args[0])

    async def test_other_photos_and_text_pass_and_goods_photos_ignore_po(self):
        for caption in (None, "barang masuk", "po"):
            event, _, _ = photo_event(caption)
            self.assertFalse(await handle_purchase_order(event, Mock(), Mock()))
        for text in ("catat barang masuk", "stok", None):
            event, _ = members_update(text)
            self.assertFalse(await handle_purchase_order(event, Mock()))
        event, _, _ = photo_event()
        self.assertFalse(await handle_goods_receipt(event, Mock(), Mock()))

    async def test_typed_form_and_buttons(self):
        event, bot = members_update("catat po")
        service = Mock()
        service.handle.return_value = [Reply(7, "Cara mencatat PO")]
        self.assertTrue(await handle_purchase_order(event, service))
        self.assertEqual(service.handle.call_args.args[2], "catat po")
        for data in (TOKEN, "pox:" + "a" * 48):
            event, query, _ = callback(data)
            service = Mock()
            service.press.return_value = [Reply(42, "ok")]
            self.assertTrue(await handle_purchase_order_callback(event, service))
            query.edit_message_reply_markup.assert_awaited_once_with(reply_markup=None)
        for data in ("pokc:" + "b" * 32, "pokn"):
            event, query, _ = callback(data)
            service = Mock()
            service.press.return_value = [Reply(42, "ok")]
            self.assertTrue(await handle_purchase_order_callback(event, service))
            query.edit_message_reply_markup.assert_awaited_once_with(reply_markup=None)
        event, query, _ = callback("pok:" + "b" * 32)  # picking from the list keeps the list
        service = Mock()
        service.press.return_value = [Reply(42, "Batalkan PO ini?")]
        self.assertTrue(await handle_purchase_order_callback(event, service))
        query.edit_message_reply_markup.assert_not_called()
        for data in ("sb:" + "a" * 48, "bm:" + "a" * 48, "po:abc", None):
            event, query, _ = callback(data)
            self.assertFalse(await handle_purchase_order_callback(event, Mock()))

    def test_configuration_needs_both_flags(self):
        for flags in ({}, {"AIOS_PURCHASE_ORDERS_ENABLED": "1"}, {"AIOS_GOODS_RECEIPT_ENABLED": "1"}):
            with patch.dict(os.environ, flags, clear=True):
                self.assertIsNone(configured_purchase_order())
        with patch.dict(os.environ, {"AIOS_PURCHASE_ORDERS_ENABLED": "1", "AIOS_GOODS_RECEIPT_ENABLED": "1",
                                     "AIOS_GOODS_RECEIPT_DATABASE_URL": "host=db"}, clear=True):
            self.assertIsNotNone(configured_purchase_order())
