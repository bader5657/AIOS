import os
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_telegram_business_members import members_update
from core.adapters.telegram.goods_export import configured_goods_export, handle_goods_export
from core.app.business_members import Reply
from core.app.goods_export import Document


class TelegramGoodsExportTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        pace = patch("core.adapters.telegram.business_members.asyncio.sleep", AsyncMock())
        pace.start()
        self.addCleanup(pace.stop)

    async def test_file_is_sent_as_a_document(self):
        event, bot = members_update("ekspor")
        bot.send_document = AsyncMock()
        service = Mock()
        service.handle.return_value = [Document(7, "a.xlsx", b"PK", "Barang masuk")]
        self.assertTrue(await handle_goods_export(event, service))
        bot.send_document.assert_awaited_once_with(7, document=b"PK", filename="a.xlsx", caption="Barang masuk")
        bot.send_message.assert_not_called()
        bot.send_document.side_effect = RuntimeError("too big")
        self.assertTrue(await handle_goods_export(event, service))
        self.assertIn("gagal dikirim", event.message.reply_text.call_args.args[0])

    async def test_text_replies_disabled_forwarded_and_failure(self):
        event, bot = members_update("ekspor 13-2026")
        service = Mock()
        service.handle.return_value = [Reply(7, "Tulis: ekspor")]
        self.assertTrue(await handle_goods_export(event, service))
        self.assertEqual(bot.send_message.await_args.args[1], "Tulis: ekspor")
        for text in ("stok", "eksport", None):
            event, _ = members_update(text)
            self.assertFalse(await handle_goods_export(event, Mock()))
        event, _ = members_update("ekspor")
        self.assertTrue(await handle_goods_export(event, None))
        self.assertIn("belum aktif", event.message.reply_text.call_args.args[0])
        event, _ = members_update("ekspor")
        event.message.forward_origin = object()
        service = Mock()
        self.assertTrue(await handle_goods_export(event, service))
        service.handle.assert_not_called()
        event, _ = members_update("ekspor")
        service.handle.side_effect = RuntimeError("host=db password=secret")
        self.assertTrue(await handle_goods_export(event, service))
        self.assertNotIn("secret", event.message.reply_text.call_args.args[0])

    def test_on_with_goods_receipt(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(configured_goods_export())
        with patch.dict(os.environ, {"AIOS_GOODS_RECEIPT_ENABLED": "1", "AIOS_GOODS_RECEIPT_DATABASE_URL": "x"},
                        clear=True):
            self.assertIsNotNone(configured_goods_export())


if __name__ == "__main__":
    unittest.main()
