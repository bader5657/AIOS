import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from test_telegram_customer_registration import callback, update
from core.adapters.telegram.customer_registration import handle_customer_callback
from core.adapters.telegram.goods_receipt import (
    CANCEL_DATA,
    configured_goods_receipt,
    handle_goods_callback,
    handle_goods_receipt,
)

TOKEN = "cd" * 24
FORM = "Supplier: A\nBarang:\nLem; 1 kg"


class TelegramGoodsReceiptTests(unittest.IsolatedAsyncioTestCase):
    async def test_unrelated_text_is_left_for_other_routes(self):
        for text in ("halo", "catat pelanggan", "status"):
            event = update(text)
            self.assertFalse(await handle_goods_receipt(event, Mock()))
            event.message.reply_text.assert_not_called()

    async def test_disabled_is_terminal_and_does_not_open_database(self):
        for text in ("catat barang masuk", "stok", FORM):
            event = update(text)
            self.assertTrue(await handle_goods_receipt(event, None))
            self.assertIn("barang masuk belum diaktifkan", event.message.reply_text.call_args.args[0])

    async def test_transport_passes_numeric_identity_and_exact_text(self):
        event = update(FORM)
        service = Mock()
        service.handle.return_value = "ok"
        self.assertTrue(await handle_goods_receipt(event, service))
        actor, message_id, text = service.handle.call_args.args
        self.assertEqual((actor.user_id, actor.chat_id, actor.chat_type, actor.is_bot), (42, 42, "private", False))
        self.assertEqual((message_id, text), (10, FORM))
        event.message.reply_text.assert_awaited_once_with("ok", parse_mode=None)

    async def test_forwarded_and_anonymous_senders_never_reach_service(self):
        for field in ("forward_origin", "sender_chat", "via_bot"):
            event = update(FORM)
            setattr(event.message, field, object())
            service = Mock()
            await handle_goods_receipt(event, service)
            service.handle.assert_not_called()
            self.assertEqual(event.message.reply_text.call_args.args[0], "Akses ditolak.")

    async def test_preview_is_offered_as_prefixed_buttons_without_token_text(self):
        event = update(FORM)
        service = Mock()
        service.handle.return_value = "Periksa barang masuk:\nKirim: konfirmasi_barang " + TOKEN
        await handle_goods_receipt(event, service)
        call = event.message.reply_text.await_args
        self.assertNotIn(TOKEN, call.args[0])
        self.assertIn("Tekan Simpan", call.args[0])
        row = call.kwargs["reply_markup"].inline_keyboard[0]
        self.assertEqual((row[0].callback_data, row[1].callback_data), ("bm:" + TOKEN, CANCEL_DATA))
        self.assertLessEqual(len(row[0].callback_data.encode()), 64)

    async def test_failure_does_not_claim_success_or_leak_details(self):
        event = update(FORM)
        service = Mock()
        service.handle.side_effect = RuntimeError("password=secret host=db")
        await handle_goods_receipt(event, service)
        reply = event.message.reply_text.call_args.args[0]
        self.assertNotIn("secret", reply)
        self.assertIn("belum dapat dipastikan", reply)

    async def test_edit_of_a_goods_form_invalidates_only_through_goods(self):
        message = SimpleNamespace(text=FORM, message_id=10, forward_origin=None,
                                  sender_chat=None, via_bot=None, reply_text=AsyncMock())
        event = update(FORM, message=None, edited_message=message)
        service = Mock()
        service.invalidate_edit.return_value = "Edit tidak disimpan."
        self.assertTrue(await handle_goods_receipt(event, service))
        service.invalidate_edit.assert_called_once()
        service.handle.assert_not_called()
        other = SimpleNamespace(text="halo", message_id=11, reply_text=AsyncMock())
        service.invalidate_edit.return_value = None  # not a stored goods draft
        self.assertFalse(await handle_goods_receipt(update("halo", message=None, edited_message=other), service))
        self.assertEqual(service.invalidate_edit.call_args.args[1:], (11, True))
        other.reply_text.assert_not_called()

    async def test_draft_edited_into_non_form_text_is_still_cancelled(self):
        message = SimpleNamespace(text="Lem; 9 kg", message_id=10, reply_text=AsyncMock())
        service = Mock()
        service.invalidate_edit.return_value = "Edit tidak disimpan."
        self.assertTrue(await handle_goods_receipt(update("x", message=None, edited_message=message), service))
        self.assertEqual(service.invalidate_edit.call_args.args[1:], (10, True))
        message.reply_text.assert_awaited_once()
        service.handle.assert_not_called()
        # Disabled or failing goods never swallow an edit meant for customers.
        self.assertFalse(await handle_goods_receipt(update("x", message=None, edited_message=message), None))
        service.invalidate_edit.side_effect = RuntimeError("db down")
        self.assertFalse(await handle_goods_receipt(update("x", message=None, edited_message=message), service))

    async def test_save_button_maps_to_typed_confirmation_and_removes_keyboard(self):
        event, query, bot = callback("bm:" + TOKEN)
        service = Mock()
        service.handle.return_value = "Barang masuk tersimpan"
        self.assertTrue(await handle_goods_callback(event, service))
        actor, message_id, text = service.handle.call_args.args
        self.assertEqual((actor.user_id, message_id, text), (42, 11, "konfirmasi_barang " + TOKEN))
        bot.send_message.assert_awaited_once_with(42, "Barang masuk tersimpan", parse_mode=None)
        query.edit_message_reply_markup.assert_awaited_once_with(reply_markup=None)

    async def test_cancel_button_and_failed_delivery_keeps_keyboard(self):
        event, query, bot = callback(CANCEL_DATA)
        service = Mock()
        service.handle.return_value = "Draft barang masuk dibatalkan."
        await handle_goods_callback(event, service)
        self.assertEqual(service.handle.call_args.args[2], "batal barang")
        event, query, bot = callback("bm:" + TOKEN)
        bot.send_message.side_effect = RuntimeError("network")
        with self.assertRaises(RuntimeError):
            await handle_goods_callback(event, service)
        query.edit_message_reply_markup.assert_not_called()

    async def test_buttons_of_the_two_features_never_collide(self):
        customer_token = "ab" * 32
        event, query, _ = callback(customer_token)
        self.assertFalse(await handle_goods_callback(event, Mock()))
        for data in ("bm:" + TOKEN, CANCEL_DATA):
            event, query, _ = callback(data)
            self.assertFalse(await handle_customer_callback(event, Mock()))
        for data in ("bm:xyz", "bm:" + TOKEN + "0", None):
            event, _, _ = callback(data)
            self.assertFalse(await handle_goods_callback(event, Mock()))

    async def test_disabled_button_reports_disabled(self):
        event, query, bot = callback("bm:" + TOKEN)
        self.assertTrue(await handle_goods_callback(event, None))
        self.assertIn("belum diaktifkan", bot.send_message.call_args.args[1])

    def test_configuration_requires_explicit_enable(self):
        with patch.dict(os.environ, {"AIOS_GOODS_RECEIPT_ENABLED": "0"}):
            self.assertIsNone(configured_goods_receipt())
        with patch.dict(os.environ, {"AIOS_GOODS_RECEIPT_ENABLED": "1",
                                     "AIOS_GOODS_RECEIPT_DATABASE_URL": ""}):
            with self.assertRaises(ValueError):
                configured_goods_receipt()


if __name__ == "__main__":
    unittest.main()
