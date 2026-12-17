import os
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_telegram_business_members import members_update
from test_telegram_customer_registration import callback
from core.adapters.telegram.finance import configured_finance, handle_finance, handle_finance_callback
from core.app.business_members import Reply


class TelegramFinanceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        pace = patch("core.adapters.telegram.business_members.asyncio.sleep", AsyncMock())
        pace.start()
        self.addCleanup(pace.stop)

    async def test_commands_are_answered(self):
        for text in ("dompet", "keluar 850rb listrik dari Kas", "batal uang K-1"):
            event, bot = members_update(text)
            service = Mock()
            service.handle.return_value = [Reply(7, "✅ K-1 tercatat")]
            self.assertTrue(await handle_finance(event, service))
            self.assertEqual(service.handle.call_args.args[1], text)
            self.assertEqual(bot.send_message.await_args.args[1], "✅ K-1 tercatat")

    async def test_other_text_disabled_forwarded_and_failure(self):
        for text in ("stok", "keluar", None, "catat barang masuk"):
            event, _ = members_update(text)
            self.assertFalse(await handle_finance(event, Mock()))
        event, _ = members_update("dompet")
        self.assertTrue(await handle_finance(event, None))
        self.assertIn("belum aktif", event.message.reply_text.call_args.args[0])
        event, _ = members_update("dompet")
        event.message.forward_origin = object()
        service = Mock()
        self.assertTrue(await handle_finance(event, service))
        service.handle.assert_not_called()
        event, _ = members_update("dompet")
        service.handle.side_effect = RuntimeError("host=db password=secret")
        self.assertTrue(await handle_finance(event, service))
        self.assertNotIn("secret", event.message.reply_text.call_args.args[0])

    def test_follows_the_goods_receipt_flag(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(configured_finance())
        with patch.dict(os.environ, {"AIOS_GOODS_RECEIPT_ENABLED": "1"}, clear=True), self.assertRaises(ValueError):
            configured_finance()


    async def test_menu_buttons(self):
        service = Mock()
        service.press.return_value = [Reply(42, "Batalkan?")]
        event, query, _ = callback("fe:h:3")
        self.assertTrue(await handle_finance_callback(event, service))
        query.edit_message_reply_markup.assert_not_called()  # the list stays
        for data in ("fec:h:3", "fen", "fwc:h:2"):
            event, query, _ = callback(data)
            self.assertTrue(await handle_finance_callback(event, service))
            self.assertEqual(service.press.call_args.args[1], data)
            query.edit_message_reply_markup.assert_awaited_once_with(reply_markup=None)
        event, _, _ = callback("kb:" + "a" * 32)
        self.assertFalse(await handle_finance_callback(event, service))
        service.press.side_effect = RuntimeError("host=db password=secret")
        event, _, bot = callback("fec:h:3")
        self.assertTrue(await handle_finance_callback(event, service))
        self.assertNotIn("secret", bot.send_message.await_args.args[1])

if __name__ == "__main__":
    unittest.main()
