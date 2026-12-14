import asyncio
import os
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_telegram_business_members import members_update
from test_telegram_customer_registration import callback
from test_telegram_purchase_order import photo_event
from core.adapters.ai_router_goods_reader import RouterUnavailable
from core.adapters.telegram.goods_receipt import PHOTO_TASKS, PhotoReaders
from core.adapters.telegram.products import configured_products, handle_products, handle_products_callback
from core.adapters.telegram.sales import handle_sales
from core.app.business_members import Reply
from core.app.product_photo import PRODUCT_READING_INSTRUCTIONS, PRODUCT_READING_SCHEMA

TOKEN = "pf:" + "a" * 32
READING = {"products": [{"name_text": "Pelangi", "size_text": "27x13x10", "sheets": [
    {"size_text": "510x920", "out_text": "2", "category_text": "", "grammage_text": ""}]}],
    "loose_sheets": [], "unclear": []}


class TelegramProductsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        pace = patch("core.adapters.telegram.business_members.asyncio.sleep", AsyncMock())
        pace.start()
        self.addCleanup(pace.stop)

    async def test_command_and_form_are_answered(self):
        for text in ("produk", "Produk:\nNama: Box\nBahan:\nLem; 1 kg"):
            event, bot = members_update(text)
            service = Mock()
            service.handle.return_value = [Reply(7, "✅ Produk tersimpan.")]
            self.assertTrue(await handle_products(event, service))
            self.assertEqual(service.handle.call_args.args[1], text)
            self.assertEqual(bot.send_message.await_args.args[1], "✅ Produk tersimpan.")

    async def test_other_text_disabled_forwarded_and_failure(self):
        for text in ("stok", "produksi", None, "Sisa bahan:\nLem: 1"):
            event, _ = members_update(text)
            self.assertFalse(await handle_products(event, Mock()))
        event, _ = members_update("produk")
        self.assertTrue(await handle_products(event, None))
        self.assertIn("belum diaktifkan", event.message.reply_text.call_args.args[0])
        event, _ = members_update("produk")
        event.message.forward_origin = object()
        service = Mock()
        self.assertTrue(await handle_products(event, service))
        service.handle.assert_not_called()
        event, _ = members_update("produk")
        service.handle.side_effect = RuntimeError("host=db password=secret")
        self.assertTrue(await handle_products(event, service))
        self.assertNotIn("secret", event.message.reply_text.call_args.args[0])

    async def read(self, event, service, reader):
        handled = await handle_products(event, service, reader)
        await asyncio.gather(*list(PHOTO_TASKS))
        return handled

    async def test_a_product_list_photo_is_read_then_previewed(self):
        event, bot, _ = photo_event("baca produk")
        service = Mock()
        service.authorized.return_value = True
        service.prepare_photo.return_value = [Reply(7, "Periksa produk dari foto:", (("✅ Simpan", TOKEN),))]
        fast, slow = Mock(), Mock()
        fast.read.return_value = READING
        self.assertTrue(await self.read(event, service, PhotoReaders(slow, fast)))
        kwargs = fast.read.call_args.kwargs
        self.assertEqual((kwargs["instructions"], kwargs["schema"]),
                         (PRODUCT_READING_INSTRUCTIONS, PRODUCT_READING_SCHEMA))
        slow.read.assert_not_called()
        actor, rows = service.prepare_photo.call_args.args
        self.assertEqual(actor.user_id, 7)
        self.assertEqual(rows["products"][0]["name"], "Pelangi")
        self.assertEqual(bot.send_message.await_args.kwargs["reply_markup"].inline_keyboard[0][0].callback_data, TOKEN)
        service.handle.assert_not_called()

    async def test_by_reply_with_the_local_fallback(self):
        picture, _, _ = photo_event(None)
        event, _ = members_update("baca produk")
        event.message.reply_to_message = picture.message
        service = Mock()
        service.authorized.return_value = True
        service.prepare_photo.return_value = []
        service.owner_chat.return_value = 1
        event.message.get_bot = Mock(return_value=Mock(send_message=AsyncMock()))
        fast, slow = Mock(), Mock()
        fast.read.side_effect = RouterUnavailable("HTTP error", status=500)
        slow.read.return_value = READING
        self.assertTrue(await self.read(event, service, PhotoReaders(slow, fast)))
        self.assertEqual(service.prepare_photo.call_args.args[1]["products"][0]["name"], "Pelangi")
        service.handle.assert_not_called()

    async def test_karyawan_never_trigger_a_download_and_bad_readings(self):
        event, _, photo = photo_event("baca produk")
        service = Mock()
        service.authorized.return_value = False
        reader = Mock()
        self.assertTrue(await self.read(event, service, reader))
        photo.get_file.assert_not_called()
        reader.read.assert_not_called()
        self.assertIn("Hanya Owner dan Admin", event.message.reply_text.call_args.args[0])
        event, _, _ = photo_event("baca produk")
        service.authorized.return_value = True
        reader.read.return_value = {"products": "x"}
        self.assertTrue(await self.read(event, service, reader))
        self.assertIn("belum bisa dibaca", event.message.reply_text.call_args.args[0])
        reader.read.return_value = {"products": [{"name_text": "A", "size_text": "", "sheets": []}] * 31}
        event, _, _ = photo_event("baca produk")
        self.assertTrue(await self.read(event, service, reader))
        self.assertIn("31 produk", event.message.reply_text.call_args.args[0])
        service.prepare_photo.assert_not_called()
        event, _, _ = photo_event("baca produk")
        self.assertTrue(await self.read(event, service, None))
        self.assertIn("belum diaktifkan", event.message.reply_text.call_args.args[0])

    async def test_other_photos_pass_and_other_readers_ignore_ours(self):
        for caption in (None, "catat po", "baca nota", "produk"):
            event, _, _ = photo_event(caption)
            self.assertFalse(await handle_products(event, Mock(), Mock()))
        event, _, _ = photo_event("baca produk")
        self.assertFalse(await handle_sales(event, Mock(), Mock()))

    async def test_buttons(self):
        for data in (TOKEN, "pfx:" + "a" * 32):
            event, query, _ = callback(data)
            service = Mock()
            service.press.return_value = [Reply(42, "ok")]
            self.assertTrue(await handle_products_callback(event, service))
            self.assertEqual(service.press.call_args.args[1], data)
            query.edit_message_reply_markup.assert_awaited_once_with(reply_markup=None)
        for data in ("jn:" + "a" * 32, "pf:abc", None):
            event, _, _ = callback(data)
            self.assertFalse(await handle_products_callback(event, Mock()))

    def test_needs_both_flags_and_a_connection(self):
        with patch.dict(os.environ, {"AIOS_PRODUCTS_ENABLED": "1"}, clear=True):
            self.assertIsNone(configured_products())
        with patch.dict(os.environ, {"AIOS_GOODS_RECEIPT_ENABLED": "1"}, clear=True):
            self.assertIsNone(configured_products())
        with patch.dict(os.environ, {"AIOS_PRODUCTS_ENABLED": "1", "AIOS_GOODS_RECEIPT_ENABLED": "1"},
                        clear=True), self.assertRaises(ValueError):
            configured_products()


if __name__ == "__main__":
    unittest.main()
