import os
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_telegram_business_members import members_update
from core.adapters.telegram.price_history import configured_price_history, handle_price_history
from core.app.business_members import Reply


class TelegramPriceHistoryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        pace = patch("core.adapters.telegram.business_members.asyncio.sleep", AsyncMock())
        pace.start()
        self.addCleanup(pace.stop)

    async def test_command_is_answered(self):
        event, bot = members_update("harga Lem")
        service = Mock()
        service.handle.return_value = [Reply(7, "Riwayat harga Lem")]
        self.assertTrue(await handle_price_history(event, service))
        self.assertEqual(service.handle.call_args.args[1], "harga Lem")
        self.assertEqual(bot.send_message.await_args.args[1], "Riwayat harga Lem")

    async def test_other_text_disabled_forwarded_and_failure(self):
        for text in ("stok", "hargai", None):
            event, _ = members_update(text)
            self.assertFalse(await handle_price_history(event, Mock()))
        event, _ = members_update("harga")
        self.assertTrue(await handle_price_history(event, None))
        self.assertIn("belum aktif", event.message.reply_text.call_args.args[0])
        event, _ = members_update("harga")
        event.message.forward_origin = object()
        service = Mock()
        self.assertTrue(await handle_price_history(event, service))
        service.handle.assert_not_called()
        event, _ = members_update("harga")
        service.handle.side_effect = RuntimeError("host=db password=secret")
        self.assertTrue(await handle_price_history(event, service))
        self.assertNotIn("secret", event.message.reply_text.call_args.args[0])

    def test_on_with_goods_receipt(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(configured_price_history())
        with patch.dict(os.environ, {"AIOS_GOODS_RECEIPT_ENABLED": "1"}, clear=True), self.assertRaises(ValueError):
            configured_price_history()
        with patch.dict(os.environ, {"AIOS_GOODS_RECEIPT_ENABLED": "1", "AIOS_GOODS_RECEIPT_DATABASE_URL": "x"},
                        clear=True):
            self.assertIsNotNone(configured_price_history())


if __name__ == "__main__":
    unittest.main()
