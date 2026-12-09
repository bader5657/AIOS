import os
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_telegram_business_members import members_update
from core.adapters.telegram.goods_receipt import configured_goods_receipt
from core.adapters.telegram.stock_count import configured_stock_count
from core.adapters.telegram.stock_minimums import configured_stock_minimums, handle_stock_minimums
from core.app.business_members import Reply


class TelegramStockMinimumsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        pace = patch("core.adapters.telegram.business_members.asyncio.sleep", AsyncMock())
        pace.start()
        self.addCleanup(pace.stop)

    async def test_command_is_answered(self):
        event, bot = members_update("batas Lem: 5 kg")
        service = Mock()
        service.handle.return_value = [Reply(7, "Batas stok Lem: 5 kg.")]
        self.assertTrue(await handle_stock_minimums(event, service))
        self.assertEqual(service.handle.call_args.args[1], "batas Lem: 5 kg")
        self.assertEqual(bot.send_message.await_args.args[1], "Batas stok Lem: 5 kg.")

    async def test_other_text_disabled_forwarded_and_failure(self):
        for text in ("stok", "batasan", None):
            event, _ = members_update(text)
            self.assertFalse(await handle_stock_minimums(event, Mock()))
        event, _ = members_update("batas stok")
        self.assertTrue(await handle_stock_minimums(event, None))
        self.assertIn("belum diaktifkan", event.message.reply_text.call_args.args[0])
        event, _ = members_update("batas stok")
        event.message.forward_origin = object()
        service = Mock()
        self.assertTrue(await handle_stock_minimums(event, service))
        service.handle.assert_not_called()
        event, _ = members_update("batas stok")
        service.handle.side_effect = RuntimeError("host=db password=secret")
        self.assertTrue(await handle_stock_minimums(event, service))
        self.assertNotIn("secret", event.message.reply_text.call_args.args[0])

    def test_needs_both_flags_and_a_connection(self):
        with patch.dict(os.environ, {"AIOS_STOCK_MINIMUMS_ENABLED": "1"}, clear=True):
            self.assertIsNone(configured_stock_minimums())
        with patch.dict(os.environ, {"AIOS_GOODS_RECEIPT_ENABLED": "1"}, clear=True):
            self.assertIsNone(configured_stock_minimums())
        with patch.dict(os.environ, {"AIOS_STOCK_MINIMUMS_ENABLED": "1", "AIOS_GOODS_RECEIPT_ENABLED": "1"},
                        clear=True), self.assertRaises(ValueError):
            configured_stock_minimums()

    def test_stock_and_counts_warn_only_with_the_flag(self):
        on = {"AIOS_GOODS_RECEIPT_ENABLED": "1", "AIOS_STOCK_COUNT_ENABLED": "1",
              "AIOS_GOODS_RECEIPT_DATABASE_URL": "host=db"}
        for flag, expected in (("1", True), ("0", False)):
            with patch.dict(os.environ, {**on, "AIOS_STOCK_MINIMUMS_ENABLED": flag}, clear=True):
                self.assertIs(configured_goods_receipt()._minimums, expected)
                self.assertIs(configured_stock_count()._minimums, expected)


if __name__ == "__main__":
    unittest.main()
