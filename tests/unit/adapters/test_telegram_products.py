import os
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_telegram_business_members import members_update
from core.adapters.telegram.products import configured_products, handle_products
from core.app.business_members import Reply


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
