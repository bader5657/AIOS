import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_telegram_business_members import members_update
from test_telegram_customer_registration import callback
from core.adapters.telegram.record_edits import handle_record_edits, handle_record_edits_callback
from core.app.business_members import Reply

PICK = "me:p:h:" + "a" * 32
CONFIRM = "mec:p:h:" + "a" * 32


class TelegramRecordEditsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        pace = patch("core.adapters.telegram.business_members.asyncio.sleep", AsyncMock())
        pace.start()
        self.addCleanup(pace.stop)

    async def test_commands_reach_the_service_and_other_text_passes(self):
        event, bot = members_update("hapus produk")
        service = Mock()
        service.handle.return_value = [Reply(7, "Pilih", ((("Produk Uji A", PICK),),))]
        self.assertTrue(await handle_record_edits(event, service))
        self.assertEqual(service.handle.call_args.args[1], "hapus produk")
        self.assertEqual(bot.send_message.await_args.kwargs["reply_markup"].inline_keyboard[0][0].callback_data, PICK)
        for text in ("produk", "hapus produk Produk Uji A", None):
            event, _ = members_update(text)
            self.assertFalse(await handle_record_edits(event, Mock()))

    async def test_failure_hides_details(self):
        event, _ = members_update("ubah pesanan")
        service = Mock()
        service.handle.side_effect = RuntimeError("host=db password=secret")
        self.assertTrue(await handle_record_edits(event, service))
        self.assertNotIn("secret", event.message.reply_text.call_args.args[0])

    async def test_pick_keeps_the_list_and_confirm_removes_its_keyboard(self):
        event, query, _ = callback(PICK)
        service = Mock()
        service.press.return_value = [Reply(42, "Hapus?")]
        self.assertTrue(await handle_record_edits_callback(event, service))
        query.edit_message_reply_markup.assert_not_called()
        for data in (CONFIRM, "men"):
            event, query, _ = callback(data)
            self.assertTrue(await handle_record_edits_callback(event, service))
            self.assertEqual(service.press.call_args.args[1], data)
            query.edit_message_reply_markup.assert_awaited_once_with(reply_markup=None)
        event, _, _ = callback("kb:" + "a" * 32)
        self.assertFalse(await handle_record_edits_callback(event, service))


if __name__ == "__main__":
    unittest.main()
