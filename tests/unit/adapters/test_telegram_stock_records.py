import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_telegram_business_members import members_update
from test_telegram_customer_registration import callback
from core.adapters.telegram.stock_records import handle_stock_records, handle_stock_records_callback
from core.app.business_members import Reply

PICK = "sr:h:" + "a" * 32
CONFIRM = "src:h:" + "a" * 32


class TelegramStockRecordsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        pace = patch("core.adapters.telegram.business_members.asyncio.sleep", AsyncMock())
        pace.start()
        self.addCleanup(pace.stop)

    async def test_commands_reach_the_service_and_other_text_passes(self):
        event, bot = members_update("hapus produksi")
        service = Mock()
        service.handle.return_value = [Reply(7, "Pilih", ((("17-12 · Produk Uji A", PICK),),))]
        self.assertTrue(await handle_stock_records(event, service))
        self.assertEqual(service.handle.call_args.args[1], "hapus produksi")
        self.assertEqual(bot.send_message.await_args.kwargs["reply_markup"].inline_keyboard[0][0].callback_data, PICK)
        for text in ("produksi", "stok barang", None):
            event, _ = members_update(text)
            self.assertFalse(await handle_stock_records(event, Mock()))

    async def test_failure_hides_details(self):
        event, _ = members_update("riwayat beli jadi")
        service = Mock()
        service.handle.side_effect = RuntimeError("host=db password=secret")
        self.assertTrue(await handle_stock_records(event, service))
        self.assertNotIn("secret", event.message.reply_text.call_args.args[0])

    async def test_pick_keeps_the_list_and_confirm_removes_its_keyboard(self):
        event, query, _ = callback(PICK)
        service = Mock()
        service.press.return_value = [Reply(42, "Hapus?")]
        self.assertTrue(await handle_stock_records_callback(event, service))
        query.edit_message_reply_markup.assert_not_called()
        for data in (CONFIRM, "srn"):
            event, query, _ = callback(data)
            self.assertTrue(await handle_stock_records_callback(event, service))
            self.assertEqual(service.press.call_args.args[1], data)
            query.edit_message_reply_markup.assert_awaited_once_with(reply_markup=None)
        event, _, _ = callback("kb:" + "a" * 32)
        self.assertFalse(await handle_stock_records_callback(event, service))


if __name__ == "__main__":
    unittest.main()
