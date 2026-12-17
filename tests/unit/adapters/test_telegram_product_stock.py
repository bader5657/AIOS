import os
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_telegram_business_members import members_update
from core.adapters.telegram.product_stock import configured_product_stock, handle_product_stock
from core.app.business_members import Reply


class TelegramProductStockTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        pace = patch("core.adapters.telegram.business_members.asyncio.sleep", AsyncMock())
        pace.start()
        self.addCleanup(pace.stop)

    async def test_commands_are_answered(self):
        for text in ("stok barang", "produksi Box 2.000", "Beli jadi:\nKardus: 5"):
            event, bot = members_update(text)
            service = Mock()
            service.handle.return_value = [Reply(7, "✅ Produksi tercatat:")]
            self.assertTrue(await handle_product_stock(event, service))
            self.assertEqual(service.handle.call_args.args[1], text)
            self.assertEqual(bot.send_message.await_args.args[1], "✅ Produksi tercatat:")

    async def test_the_cara_then_the_form_go_out_as_two_messages_in_order(self):
        from core.app.product_stock import PRODUCTION_HOW
        PRODUCTION_FORM = "Produksi:\nProduk Uji A:"
        event, bot = members_update("produksi")
        service = Mock()
        service.handle.return_value = [Reply(7, PRODUCTION_HOW), Reply(7, PRODUCTION_FORM)]
        self.assertTrue(await handle_product_stock(event, service))
        self.assertEqual([c.args[1] for c in bot.send_message.await_args_list], [PRODUCTION_HOW, PRODUCTION_FORM])

    async def test_other_text_disabled_forwarded_and_failure(self):
        for text in ("stok", "produk", None, "update stok"):
            event, _ = members_update(text)
            self.assertFalse(await handle_product_stock(event, Mock()))
        event, _ = members_update("stok barang")
        self.assertTrue(await handle_product_stock(event, None))
        self.assertIn("belum diaktifkan", event.message.reply_text.call_args.args[0])
        event, _ = members_update("stok barang")
        event.message.forward_origin = object()
        service = Mock()
        self.assertTrue(await handle_product_stock(event, service))
        service.handle.assert_not_called()
        event, _ = members_update("stok barang")
        service.handle.side_effect = RuntimeError("host=db password=secret")
        self.assertTrue(await handle_product_stock(event, service))
        self.assertNotIn("secret", event.message.reply_text.call_args.args[0])

    def test_follows_the_products_flags(self):
        with patch.dict(os.environ, {"AIOS_PRODUCTS_ENABLED": "1"}, clear=True):
            self.assertIsNone(configured_product_stock())
        with patch.dict(os.environ, {"AIOS_PRODUCTS_ENABLED": "1", "AIOS_GOODS_RECEIPT_ENABLED": "1"},
                        clear=True), self.assertRaises(ValueError):
            configured_product_stock()


if __name__ == "__main__":
    unittest.main()
