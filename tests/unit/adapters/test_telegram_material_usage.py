import os
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_telegram_business_members import members_update
from core.adapters.telegram.material_usage import configured_material_usage, handle_material_usage
from core.app.business_members import Reply


class TelegramMaterialUsageTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        pace = patch("core.adapters.telegram.business_members.asyncio.sleep", AsyncMock())
        pace.start()
        self.addCleanup(pace.stop)

    async def test_report_is_sent(self):
        event, bot = members_update("pemakaian")
        service = Mock()
        service.handle.return_value = [Reply(7, "📉 Pemakaian"), Reply(7, "lanjutan")]
        self.assertTrue(await handle_material_usage(event, service))
        self.assertEqual([c.args[1] for c in bot.send_message.await_args_list], ["📉 Pemakaian", "lanjutan"])

    async def test_other_text_disabled_forwarded_and_failure(self):
        for text in ("stok", "laporan pemakaian", None):
            event, _ = members_update(text)
            self.assertFalse(await handle_material_usage(event, Mock()))
        event, _ = members_update("pemakaian")
        self.assertTrue(await handle_material_usage(event, None))
        self.assertIn("belum aktif", event.message.reply_text.call_args.args[0])
        event, _ = members_update("pemakaian")
        event.message.forward_origin = object()
        service = Mock()
        self.assertTrue(await handle_material_usage(event, service))
        service.handle.assert_not_called()
        event, _ = members_update("pemakaian")
        service.handle.side_effect = RuntimeError("host=db password=secret")
        self.assertTrue(await handle_material_usage(event, service))
        self.assertNotIn("secret", event.message.reply_text.call_args.args[0])

    def test_on_with_goods_receipt(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(configured_material_usage())
        with patch.dict(os.environ, {"AIOS_GOODS_RECEIPT_ENABLED": "1", "AIOS_GOODS_RECEIPT_DATABASE_URL": "x"},
                        clear=True):
            self.assertIsNone(configured_material_usage())  # sisa bahan off
        with patch.dict(os.environ, {"AIOS_GOODS_RECEIPT_ENABLED": "1", "AIOS_STOCK_COUNT_ENABLED": "1",
                                     "AIOS_GOODS_RECEIPT_DATABASE_URL": "x"}, clear=True):
            self.assertIsNotNone(configured_material_usage())


if __name__ == "__main__":
    unittest.main()
