import os
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_telegram_business_members import members_update
from test_telegram_customer_registration import callback
from core.adapters.telegram.stock_count import (
    configured_stock_count, handle_stock_count, handle_stock_count_callback, handle_stock_count_edit,
)
from core.app.business_members import Reply

TOKEN = "sb:" + "a" * 48


class TelegramStockCountTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        pace = patch("core.adapters.telegram.business_members.asyncio.sleep", AsyncMock())
        pace.start()
        self.addCleanup(pace.stop)

    async def test_form_is_sent_with_the_message_id(self):
        event, bot = members_update("Sisa bahan:\nLem: 2")
        event.message.message_id = 31
        service = Mock()
        service.handle.return_value = [Reply(7, "Periksa", (("✅ Simpan", TOKEN), ("❌ Batal", "sbx:" + "a" * 48)))]
        self.assertTrue(await handle_stock_count(event, service))
        actor, message_id, text = service.handle.call_args.args
        self.assertEqual((actor.user_id, message_id, text), (7, 31, "Sisa bahan:\nLem: 2"))
        markup = bot.send_message.await_args.kwargs["reply_markup"]
        self.assertEqual(markup.inline_keyboard[0][0].callback_data, TOKEN)

    async def test_other_text_disabled_and_forwarded(self):
        for text in ("stok", "Supplier: A", "sisa", None):
            event, _ = members_update(text)
            self.assertFalse(await handle_stock_count(event, Mock()))
        event, _ = members_update("sisa bahan")
        self.assertTrue(await handle_stock_count(event, None))
        self.assertIn("belum diaktifkan", event.message.reply_text.call_args.args[0])
        event, _ = members_update("sisa bahan")
        event.message.forward_origin = object()
        service = Mock()
        self.assertTrue(await handle_stock_count(event, service))
        service.handle.assert_not_called()

    async def test_failure_says_little(self):
        event, _ = members_update("sisa bahan")
        service = Mock()
        service.handle.side_effect = RuntimeError("host=db password=secret")
        self.assertTrue(await handle_stock_count(event, service))
        self.assertNotIn("secret", event.message.reply_text.call_args.args[0])

    async def test_save_and_cancel_buttons(self):
        for data in (TOKEN, "sbx:" + "a" * 48):
            event, query, _ = callback(data)
            service = Mock()
            service.press.return_value = [Reply(42, "ok")]
            self.assertTrue(await handle_stock_count_callback(event, service))
            self.assertEqual(service.press.call_args.args[1], data)
            query.edit_message_reply_markup.assert_awaited_once_with(reply_markup=None)

    async def test_failed_save_keeps_the_keyboard_and_other_buttons_pass(self):
        event, query, _ = callback(TOKEN)
        service = Mock()
        service.press.side_effect = RuntimeError("db down")
        self.assertTrue(await handle_stock_count_callback(event, service))
        query.edit_message_reply_markup.assert_not_called()
        for data in ("bm:" + "a" * 48, "sp:baru:3", "batal_barang", "batal_sisa", "sb:abc", None):
            event, query, _ = callback(data)
            self.assertFalse(await handle_stock_count_callback(event, Mock()))
            query.answer.assert_not_called()

    async def test_an_edited_form_cancels_its_preview(self):
        event, bot = members_update("Sisa bahan:\nLem: 3")
        event.edited_message, event.message = event.message, None
        event.edited_message.message_id = 31
        service = Mock()
        service.invalidate_edit.return_value = [Reply(7, "Edit tidak disimpan.")]
        self.assertTrue(await handle_stock_count_edit(event, service))
        self.assertEqual(service.invalidate_edit.call_args.args[1], 31)
        self.assertEqual(bot.send_message.await_args.args[1], "Edit tidak disimpan.")
        service.invalidate_edit.return_value = None  # not a count form: goods / customers handle it
        self.assertFalse(await handle_stock_count_edit(event, service))
        service.invalidate_edit.side_effect = RuntimeError("db down")
        self.assertFalse(await handle_stock_count_edit(event, service))
        self.assertFalse(await handle_stock_count_edit(event, None))

    def test_needs_both_flags_and_a_connection(self):
        with patch.dict(os.environ, {"AIOS_STOCK_COUNT_ENABLED": "1"}, clear=True):
            self.assertIsNone(configured_stock_count())
        with patch.dict(os.environ, {"AIOS_GOODS_RECEIPT_ENABLED": "1"}, clear=True):
            self.assertIsNone(configured_stock_count())
        with patch.dict(os.environ, {"AIOS_STOCK_COUNT_ENABLED": "1", "AIOS_GOODS_RECEIPT_ENABLED": "1"},
                        clear=True), self.assertRaises(ValueError):
            configured_stock_count()


if __name__ == "__main__":
    unittest.main()
