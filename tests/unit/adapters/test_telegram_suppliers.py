import os
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_telegram_business_members import members_update
from test_telegram_customer_registration import callback
from core.adapters.telegram.suppliers import (
    configured_suppliers, handle_suppliers, handle_suppliers_callback,
)
from core.app.business_members import Reply


class TelegramSuppliersTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        pace = patch("core.adapters.telegram.business_members.asyncio.sleep", AsyncMock())
        pace.start()
        self.addCleanup(pace.stop)

    async def test_list_is_sent_with_buttons(self):
        event, bot = members_update("supplier")
        service = Mock()
        service.handle.return_value = [Reply(7, "Daftar"), Reply(7, "Tanya", (("➕ Supplier baru", "sp:baru:3"),))]
        self.assertTrue(await handle_suppliers(event, service))
        actor, text = service.handle.call_args.args
        self.assertEqual((actor.user_id, actor.chat_id, text), (7, 7, "supplier"))
        second = bot.send_message.await_args_list[1]
        self.assertEqual(second.kwargs["reply_markup"].inline_keyboard[0][0].callback_data, "sp:baru:3")

    async def test_rename_merge_text_and_merge_button_are_routed(self):
        for text in ("ganti nama supplier A menjadi B", "gabung supplier A ke B"):
            event, _ = members_update(text)
            service = Mock()
            service.handle.return_value = [Reply(7, "ok")]
            self.assertTrue(await handle_suppliers(event, service))
            self.assertEqual(service.handle.call_args.args[1], text)
        event, query, _ = callback("sp:gabung:2:1")
        service = Mock()
        service.decide.return_value = [Reply(42, "ok")]
        self.assertTrue(await handle_suppliers_callback(event, service))
        self.assertEqual(service.decide.call_args.args[1], "sp:gabung:2:1")

    async def test_reply_to_the_bots_rename_question_is_a_rename(self):
        prompt = "Ketik nama baru untuk supplier A (no. 3), lalu kirim sebagai balasan pesan ini."
        event, bot = members_update("PT Baru")
        bot.id = 555
        event.message.reply_to_message = SimpleNamespace(text=prompt, from_user=SimpleNamespace(id=555, is_bot=True))
        service = Mock()
        service.rename_reply.return_value = [Reply(7, "ok")]
        self.assertTrue(await handle_suppliers(event, service))
        self.assertEqual(service.rename_reply.call_args.args[1:], (prompt, "PT Baru"))
        # Replies to other people's messages, or another bot, are not renames.
        for author in (SimpleNamespace(id=556, is_bot=True), SimpleNamespace(id=555, is_bot=False)):
            event, bot = members_update("PT Baru")
            bot.id = 555
            event.message.reply_to_message = SimpleNamespace(text=prompt, from_user=author)
            self.assertFalse(await handle_suppliers(event, Mock()))
        # The bot's other messages that merely quote the sentence are not rename questions.
        event, bot = members_update("PT Baru")
        bot.id = 555
        event.message.reply_to_message = SimpleNamespace(
            text='Supplier "X (no. 3), lalu kirim sebagai balasan pesan ini." belum ada di daftar supplier.',
            from_user=SimpleNamespace(id=555, is_bot=True))
        self.assertFalse(await handle_suppliers(event, Mock()))
        # A photo or sticker reply gets a hint instead of silence.
        event, bot = members_update(None)
        bot.id = 555
        event.message.reply_to_message = SimpleNamespace(text=prompt, from_user=SimpleNamespace(id=555, is_bot=True))
        service.rename_reply.return_value = None
        self.assertTrue(await handle_suppliers(event, service))
        self.assertEqual(bot.send_message.await_args.args[1], "Ketik nama barunya sebagai teks.")

    def test_rows_and_force_reply_markup(self):
        from core.adapters.telegram.business_members import _markup
        rows = _markup(((("a", "sp:ubah:1"), ("b", "sp:pilih:1")), (("c", "sp:ubah:2"), ("d", "sp:pilih:2"))))
        self.assertEqual([[b.callback_data for b in row] for row in rows.inline_keyboard],
                         [["sp:ubah:1", "sp:pilih:1"], ["sp:ubah:2", "sp:pilih:2"]])
        self.assertEqual(len(_markup((("a", "x"), ("b", "y"))).inline_keyboard), 1)
        self.assertTrue(_markup((), True).force_reply)
        self.assertIsNone(_markup(()))

    async def test_other_text_and_disabled(self):
        for text in ("Supplier: A", "stok", "daftar", None):
            event, _ = members_update(text)
            self.assertFalse(await handle_suppliers(event, Mock()))
        event, _ = members_update("supplier")
        self.assertTrue(await handle_suppliers(event, None))
        self.assertIn("belum diaktifkan", event.message.reply_text.call_args.args[0])

    async def test_forwarded_or_failing_requests_say_little(self):
        event, _ = members_update("supplier")
        event.message.forward_origin = object()
        service = Mock()
        self.assertTrue(await handle_suppliers(event, service))
        service.handle.assert_not_called()
        event, _ = members_update("supplier")
        service.handle.side_effect = RuntimeError("host=db password=secret")
        self.assertTrue(await handle_suppliers(event, service))
        self.assertNotIn("secret", event.message.reply_text.call_args.args[0])

    async def test_button_is_decided_and_keyboard_removed(self):
        event, query, bot = callback("sp:sama:3:1")
        service = Mock()
        service.decide.return_value = [Reply(42, "ok")]
        self.assertTrue(await handle_suppliers_callback(event, service))
        self.assertEqual(service.decide.call_args.args[1], "sp:sama:3:1")
        query.edit_message_reply_markup.assert_awaited_once_with(reply_markup=None)

    async def test_failed_decision_keeps_the_keyboard_and_other_buttons_pass(self):
        event, query, bot = callback("sp:baru:3")
        service = Mock()
        service.decide.side_effect = RuntimeError("db down")
        self.assertTrue(await handle_suppliers_callback(event, service))
        query.edit_message_reply_markup.assert_not_called()
        for data in ("pg:admin:7:1", "bm:" + "a" * 48, "sp:hapus:1", None):
            event, query, _ = callback(data)
            self.assertFalse(await handle_suppliers_callback(event, Mock()))
            query.answer.assert_not_called()

    def test_needs_both_flags_and_a_connection(self):
        with patch.dict(os.environ, {"AIOS_SUPPLIERS_ENABLED": "1"}, clear=True):
            self.assertIsNone(configured_suppliers())
        with patch.dict(os.environ, {"AIOS_SUPPLIERS_ENABLED": "1", "AIOS_GOODS_RECEIPT_ENABLED": "1"},
                        clear=True), self.assertRaises(ValueError):
            configured_suppliers()


if __name__ == "__main__":
    unittest.main()
