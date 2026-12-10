import os
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_telegram_business_members import members_update
from core.adapters.telegram.sales import configured_sales, handle_sales
from core.app.business_members import Reply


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

    def test_follows_the_products_flags(self):
        with patch.dict(os.environ, {"AIOS_PRODUCTS_ENABLED": "1"}, clear=True):
            self.assertIsNone(configured_sales())
        with patch.dict(os.environ, {"AIOS_PRODUCTS_ENABLED": "1", "AIOS_GOODS_RECEIPT_ENABLED": "1"},
                        clear=True), self.assertRaises(ValueError):
            configured_sales()


if __name__ == "__main__":
    unittest.main()
