import os
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_telegram_customer_registration import callback, update
from core.adapters.telegram.business_members import (
    configured_members,
    display_name,
    handle_members,
    handle_members_callback,
)
from core.app.business_members import Reply, pending_buttons


def members_update(text="daftar", **user):
    event = update(text)
    event.effective_user = SimpleNamespace(id=7, is_bot=False, **user)
    event.effective_chat = SimpleNamespace(id=7, type="private")
    bot = SimpleNamespace(send_message=AsyncMock())
    event.message.get_bot = lambda: bot
    return event, bot


class TelegramBusinessMembersTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        pace = patch("core.adapters.telegram.business_members.asyncio.sleep", AsyncMock())
        self.sleep = pace.start()
        self.addCleanup(pace.stop)

    async def test_messages_to_the_same_chat_are_paced(self):
        event, bot = members_update("pengguna")
        service = Mock()
        service.handle.return_value = [Reply(42, "a"), Reply(42, "b"), Reply(7, "c"), Reply(42, "d")]
        self.assertTrue(await handle_members(event, service))
        self.assertEqual(bot.send_message.await_count, 4)
        self.assertEqual(self.sleep.await_count, 1)

    async def test_too_many_requests_is_retried_once_after_the_given_wait(self):
        slow = RuntimeError("Flood control")
        slow.retry_after = 3
        event, bot = members_update("pengguna")
        bot.send_message.side_effect = [None, slow, None]
        service = Mock()
        service.handle.return_value = [Reply(42, "a"), Reply(42, "b")]
        self.assertTrue(await handle_members(event, service))
        self.assertEqual([c.args[1] for c in bot.send_message.await_args_list], ["a", "b", "b"])
        self.assertEqual(self.sleep.await_args_list[-1].args, (3,))

    async def test_other_text_is_left_for_other_routes(self):
        for text in ("halo", "catat barang masuk", "stok", None):
            event, _ = members_update(text)
            self.assertFalse(await handle_members(event, Mock()))
            event.message.reply_text.assert_not_called()

    async def test_disabled_is_terminal(self):
        event, _ = members_update("daftar")
        self.assertTrue(await handle_members(event, None))
        self.assertIn("belum diaktifkan", event.message.reply_text.call_args.args[0])

    async def test_request_passes_identity_and_name_and_sends_every_reply(self):
        event, bot = members_update("daftar", first_name="Budi", last_name="S", username="budi")
        service = Mock()
        service.handle.return_value = [Reply(7, "dikirim"), Reply(42, "baru", pending_buttons(7, 1))]
        self.assertTrue(await handle_members(event, service))
        actor, text, name = service.handle.call_args.args
        self.assertEqual((actor.user_id, actor.chat_id, actor.chat_type, actor.is_bot), (7, 7, "private", False))
        self.assertEqual((text, name), ("daftar", "Budi S (@budi)"))
        first, second = bot.send_message.await_args_list
        self.assertEqual(first.args, (7, "dikirim"))
        self.assertIsNone(first.kwargs["reply_markup"])
        self.assertEqual(second.args, (42, "baru"))
        buttons = second.kwargs["reply_markup"].inline_keyboard[0]
        self.assertEqual([b.callback_data for b in buttons], ["pg:karyawan:7:1", "pg:admin:7:1", "pg:tolak:7:1"])

    async def test_forwarded_or_failing_requests_say_little(self):
        event, _ = members_update("daftar")
        event.message.forward_origin = object()
        service = Mock()
        self.assertTrue(await handle_members(event, service))
        service.handle.assert_not_called()
        self.assertEqual(event.message.reply_text.call_args.args[0], "Akses ditolak.")
        event, _ = members_update("pengguna")
        service.handle.side_effect = RuntimeError("host=db password=secret")
        self.assertTrue(await handle_members(event, service))
        self.assertNotIn("secret", event.message.reply_text.call_args.args[0])

    async def test_a_failed_notice_does_not_fail_the_request(self):
        event, bot = members_update("daftar")
        bot.send_message.side_effect = [None, RuntimeError("blocked")]
        service = Mock()
        service.handle.return_value = [Reply(7, "dikirim"), Reply(42, "baru")]
        self.assertTrue(await handle_members(event, service))
        self.assertEqual(bot.send_message.await_count, 2)

    async def test_button_press_is_decided_and_keyboard_removed(self):
        event, query, bot = callback("pg:admin:7:1")
        service = Mock()
        service.decide.return_value = [Reply(42, "ok"), Reply(7, "disetujui")]
        self.assertTrue(await handle_members_callback(event, service))
        actor, data = service.decide.call_args.args
        self.assertEqual((actor.user_id, actor.chat_id, data), (42, 42, "pg:admin:7:1"))
        self.assertEqual([c.args[0] for c in bot.send_message.await_args_list], [42, 7])
        query.edit_message_reply_markup.assert_awaited_once_with(reply_markup=None)

    async def test_failed_decision_keeps_the_keyboard(self):
        event, query, bot = callback("pg:tolak:7:1")
        service = Mock()
        service.decide.side_effect = RuntimeError("db down")
        self.assertTrue(await handle_members_callback(event, service))
        query.edit_message_reply_markup.assert_not_called()
        self.assertIn("belum dapat diproses", bot.send_message.call_args.args[1])

    async def test_other_buttons_are_left_alone(self):
        for data in ("bm:" + "a" * 48, "batal_barang", "pg:hapus:7", None):
            event, query, _ = callback(data)
            self.assertFalse(await handle_members_callback(event, Mock()))
            query.answer.assert_not_called()

    def test_display_name_and_configuration(self):
        self.assertEqual(display_name(SimpleNamespace(first_name="Ani", last_name=None, username=None)), "Ani")
        self.assertEqual(display_name(SimpleNamespace()), "")
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(configured_members())
        with patch.dict(os.environ, {"AIOS_BUSINESS_MEMBERS_ENABLED": "1"}, clear=True), \
                self.assertRaises(ValueError):
            configured_members()  # never runs without an explicit connection string


if __name__ == "__main__":
    unittest.main()
