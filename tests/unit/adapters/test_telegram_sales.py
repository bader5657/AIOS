import asyncio
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from test_telegram_business_members import members_update
from test_telegram_customer_registration import callback
from test_telegram_purchase_order import photo_event
from core.adapters.ai_router_goods_reader import RouterUnavailable
from core.adapters.telegram.goods_receipt import PHOTO_TASKS, PhotoReaders, handle_goods_receipt
from core.adapters.telegram.purchase_order import handle_purchase_order
from core.adapters.telegram.sales import configured_sales, handle_sales, handle_sales_callback
from core.app.business_members import Reply
from core.app.goods_export import Document
from core.app.sales_photo import SALES_READING_INSTRUCTIONS, SALES_READING_SCHEMA

TOKEN = "jn:" + "a" * 32
READING = {"customer": "Irfan", "place": "Daleman", "date_text": "10/12/26", "total_text": "3.550.000",
           "unclear": [], "items": [
               {"name_text": "Inner EF Pelangi", "quantity_text": "40 kodi", "price_text": "30.000",
                "total_text": "1.200.000"},
               {"name_text": "Inner EF Lea", "quantity_text": "50 kd", "price_text": "47.000",
                "total_text": "2.350.000"}]}


class TelegramSalesTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        pace = patch("core.adapters.telegram.business_members.asyncio.sleep", AsyncMock())
        pace.start()
        self.addCleanup(pace.stop)

    async def test_commands_are_answered(self):
        for text in ("pesanan", "bayar P-1 5.000", "Pesanan:\nPelanggan: A\nBarang:\nBox; 1"):
            event, bot = members_update(text)
            service = Mock()
            service.handle.return_value = [Reply(7, "✅ Pesanan tersimpan.")]
            self.assertTrue(await handle_sales(event, service))
            self.assertEqual(service.handle.call_args.args[1], text)
            self.assertEqual(bot.send_message.await_args.args[1], "✅ Pesanan tersimpan.")

    async def test_a_nota_pdf_is_sent_as_a_file(self):
        event, bot = members_update("nota pdf P-1")
        bot.send_document = AsyncMock()
        service = Mock()
        service.handle.return_value = [Document(7, "Nota-P-0001.pdf", b"%PDF-1.4", "Nota P-0001")]
        self.assertTrue(await handle_sales(event, service))
        bot.send_message.assert_not_awaited()
        bot.send_document.assert_awaited_once_with(7, document=b"%PDF-1.4", filename="Nota-P-0001.pdf",
                                                   caption="Nota P-0001")
        event, bot = members_update("nota pdf P-1")
        bot.send_document = AsyncMock(side_effect=RuntimeError("network"))
        self.assertTrue(await handle_sales(event, service))
        self.assertIn("PDF gagal dikirim", event.message.reply_text.call_args.args[0])

    async def test_other_text_disabled_forwarded_and_failure(self):
        for text in ("stok", "produk", None, "stok barang"):
            event, _ = members_update(text)
            self.assertFalse(await handle_sales(event, Mock()))
        event, _ = members_update("pesanan")
        self.assertTrue(await handle_sales(event, None))
        self.assertIn("belum diaktifkan", event.message.reply_text.call_args.args[0])
        event, _ = members_update("pesanan")
        event.message.forward_origin = object()
        service = Mock()
        self.assertTrue(await handle_sales(event, service))
        service.handle.assert_not_called()
        event, _ = members_update("pesanan")
        service.handle.side_effect = RuntimeError("host=db password=secret")
        self.assertTrue(await handle_sales(event, service))
        self.assertNotIn("secret", event.message.reply_text.call_args.args[0])

    async def read(self, event, service, reader):
        handled = await handle_sales(event, service, reader)
        await asyncio.gather(*list(PHOTO_TASKS))
        return handled

    async def test_a_nota_photo_is_read_then_previewed(self):
        event, bot, photo = photo_event("baca nota")
        service = Mock()
        service.authorized.return_value = True
        service.prepare_read.return_value = [Reply(7, "Periksa pesanan dari foto:", (("✅ Simpan", TOKEN),))]
        fast, slow = Mock(), Mock()
        fast.read.return_value = READING
        self.assertTrue(await self.read(event, service, PhotoReaders(slow, fast)))
        kwargs = fast.read.call_args.kwargs
        self.assertEqual((kwargs["instructions"], kwargs["schema"]), (SALES_READING_INSTRUCTIONS, SALES_READING_SCHEMA))
        slow.read.assert_not_called()
        actor, form, notes, written = service.prepare_read.call_args.args
        self.assertEqual(actor.user_id, 7)
        self.assertEqual(form, "Pesanan:\nPelanggan: Irfan\nTanggal: 10-12-2026\nBarang:\n"
                               "Inner EF Pelangi; 40 kodi; 30.000\nInner EF Lea; 50 kodi; 47.000")
        self.assertEqual(written["place"], "Daleman")
        self.assertEqual(bot.send_message.await_args.kwargs["reply_markup"].inline_keyboard[0][0].callback_data, TOKEN)

    async def test_jual_langsung_by_reply_and_the_local_fallback(self):
        picture, _, _ = photo_event(None)
        event, _ = members_update("jual langsung")
        event.message.reply_to_message = picture.message
        service = Mock()
        service.authorized.return_value = True
        service.prepare_read.return_value = []
        fast, slow = Mock(), Mock()
        service.owner_chat.return_value = 1
        event.message.get_bot = Mock(return_value=Mock(send_message=AsyncMock()))
        fast.read.side_effect = RouterUnavailable("HTTP error", status=500)
        slow.read.return_value = READING
        self.assertTrue(await self.read(event, service, PhotoReaders(slow, fast)))
        owner, text = event.message.get_bot.return_value.send_message.await_args.args
        self.assertEqual(owner, 1)
        self.assertIn("menolak membaca foto (kode 500)", text)
        form = service.prepare_read.call_args.args[1]
        self.assertTrue(form.startswith("Jual langsung:\nPelanggan: Irfan\n"))
        self.assertIn("Bayar: tunai", form)
        service.handle.assert_not_called()

    async def test_strangers_never_trigger_a_download_and_bad_readings(self):
        event, _, photo = photo_event("pesanan")
        service = Mock()
        service.authorized.return_value = False
        reader = Mock()
        self.assertTrue(await self.read(event, service, reader))
        photo.get_file.assert_not_called()
        reader.read.assert_not_called()
        event, _, _ = photo_event("pesanan")
        service.authorized.return_value = True
        reader.read.return_value = {"items": "x"}
        self.assertTrue(await self.read(event, service, reader))
        self.assertIn("belum bisa dibaca", event.message.reply_text.call_args.args[0])
        service.prepare_read.assert_not_called()
        event, _, _ = photo_event("pesanan")
        self.assertTrue(await self.read(event, service, None))
        self.assertIn("belum diaktifkan", event.message.reply_text.call_args.args[0])

    async def test_other_photos_pass_and_other_readers_ignore_ours(self):
        for caption in (None, "catat po", "barang masuk", "stok"):
            event, _, _ = photo_event(caption)
            self.assertFalse(await handle_sales(event, Mock(), Mock()))
        event, _, _ = photo_event("baca nota")
        self.assertFalse(await handle_purchase_order(event, Mock(), Mock()))
        event, _, _ = photo_event("pesanan")
        self.assertFalse(await handle_goods_receipt(event, Mock(), Mock()))

    async def test_buttons(self):
        for data in (TOKEN, "jnx:" + "a" * 32, "jnp:" + "a" * 16 + ":2", "jnh:" + "a" * 16, "jnhx:" + "a" * 16):  # jnp: a customer to change
            event, query, _ = callback(data)
            service = Mock()
            service.press.return_value = [Reply(42, "ok")]
            self.assertTrue(await handle_sales_callback(event, service))
            self.assertEqual(service.press.call_args.args[1], data)
            query.edit_message_reply_markup.assert_awaited_once_with(reply_markup=None)
        for data in ("po:" + "a" * 48, "jn:abc", "jnp:abc:1", "jnp:" + "a" * 16 + ":100", "jnh:abc", None):
            event, _, _ = callback(data)
            self.assertFalse(await handle_sales_callback(event, Mock()))

    def test_follows_the_products_flags(self):
        with patch.dict(os.environ, {"AIOS_PRODUCTS_ENABLED": "1"}, clear=True):
            self.assertIsNone(configured_sales())
        with patch.dict(os.environ, {"AIOS_PRODUCTS_ENABLED": "1", "AIOS_GOODS_RECEIPT_ENABLED": "1"},
                        clear=True), self.assertRaises(ValueError):
            configured_sales()


if __name__ == "__main__":
    unittest.main()
