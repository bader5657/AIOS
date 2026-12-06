import os
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_telegram_business_members import members_update
from test_telegram_customer_registration import callback
from core.adapters.telegram.receipt_correction import (
    configured_receipt_correction, handle_receipt_correction, handle_receipt_correction_callback,
)
from core.app.business_members import Reply

PICK = "kb:" + "a" * 32
CONFIRM = "kbc:" + "a" * 32


class TelegramReceiptCorrectionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        pace = patch("core.adapters.telegram.business_members.asyncio.sleep", AsyncMock())
        pace.start()
        self.addCleanup(pace.stop)

    async def test_command_lists_notes_with_buttons(self):
        event, bot = members_update("koreksi barang masuk")
        service = Mock()
        service.handle.return_value = [Reply(7, "Pilih", (((("SJ-01", PICK),)),))]
        self.assertTrue(await handle_receipt_correction(event, service))
        self.assertEqual(service.handle.call_args.args[1], "koreksi barang masuk")
        markup = bot.send_message.await_args.kwargs["reply_markup"]
        self.assertEqual(markup.inline_keyboard[0][0].callback_data, PICK)

    async def test_other_text_disabled_forwarded_and_failure(self):
        for text in ("barang masuk", "stok", None):
            event, _ = members_update(text)
            self.assertFalse(await handle_receipt_correction(event, Mock()))
        event, _ = members_update("koreksi barang masuk")
        self.assertTrue(await handle_receipt_correction(event, None))
        self.assertIn("belum diaktifkan", event.message.reply_text.call_args.args[0])
        event, _ = members_update("koreksi barang masuk")
        event.message.forward_origin = object()
        service = Mock()
        self.assertTrue(await handle_receipt_correction(event, service))
        service.handle.assert_not_called()
        event, _ = members_update("koreksi barang masuk")
        service.handle.side_effect = RuntimeError("host=db password=secret")
        self.assertTrue(await handle_receipt_correction(event, service))
        self.assertNotIn("secret", event.message.reply_text.call_args.args[0])

    async def test_pick_keeps_the_list_and_confirm_removes_its_keyboard(self):
        event, query, _ = callback(PICK)
        service = Mock()
        service.press.return_value = [Reply(42, "Batalkan?")]
        self.assertTrue(await handle_receipt_correction_callback(event, service))
        query.edit_message_reply_markup.assert_not_called()  # another note may be picked
        for data in (CONFIRM, "kbn"):
            event, query, _ = callback(data)
            self.assertTrue(await handle_receipt_correction_callback(event, service))
            self.assertEqual(service.press.call_args.args[1], data)
            query.edit_message_reply_markup.assert_awaited_once_with(reply_markup=None)

    async def test_failed_cancel_keeps_the_keyboard_and_other_buttons_pass(self):
        event, query, _ = callback(CONFIRM)
        service = Mock()
        service.press.side_effect = RuntimeError("db down")
        self.assertTrue(await handle_receipt_correction_callback(event, service))
        query.edit_message_reply_markup.assert_not_called()
        for data in ("bm:" + "a" * 48, "sb:" + "a" * 48, "sp:baru:3", "kb:abc", None):
            event, query, _ = callback(data)
            self.assertFalse(await handle_receipt_correction_callback(event, Mock()))
            query.answer.assert_not_called()

    def test_needs_both_flags_and_a_connection(self):
        with patch.dict(os.environ, {"AIOS_RECEIPT_CORRECTION_ENABLED": "1"}, clear=True):
            self.assertIsNone(configured_receipt_correction())
        with patch.dict(os.environ, {"AIOS_GOODS_RECEIPT_ENABLED": "1"}, clear=True):
            self.assertIsNone(configured_receipt_correction())
        with patch.dict(os.environ, {"AIOS_RECEIPT_CORRECTION_ENABLED": "1", "AIOS_GOODS_RECEIPT_ENABLED": "1"},
                        clear=True), self.assertRaises(ValueError):
            configured_receipt_correction()


if __name__ == "__main__":
    unittest.main()
