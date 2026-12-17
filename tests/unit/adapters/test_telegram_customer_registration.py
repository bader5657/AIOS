import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from core.adapters.telegram.customer_registration import (
    CANCEL_DATA,
    configured_registration,
    handle_customer_callback,
    handle_customer_registration,
)

from core.app.customer_form import HOW, TEMPLATE
from core.app.customer_registration import Answer

TOKEN = "ab" * 32


def callback(data, message_id=11, chat_type="private", user_id=42):
    chat = SimpleNamespace(id=42, type=chat_type)
    bot = SimpleNamespace(send_message=AsyncMock())
    query = SimpleNamespace(
        data=data, answer=AsyncMock(), edit_message_reply_markup=AsyncMock(),
        message=SimpleNamespace(message_id=message_id, chat=chat),
        from_user=SimpleNamespace(id=user_id, is_bot=False),
        get_bot=lambda: bot)
    return SimpleNamespace(callback_query=query), query, bot

def update(text="catat_pelanggan {}", **changes):
    message = SimpleNamespace(text=text, message_id=10, forward_origin=None,
                              sender_chat=None, via_bot=None, reply_text=AsyncMock())
    result = SimpleNamespace(message=message, edited_message=None,
        effective_user=SimpleNamespace(id=42, is_bot=False),
        effective_chat=SimpleNamespace(id=42, type="private"))
    for key, value in changes.items():
        setattr(result, key, value)
    return result

class TelegramCustomerRegistrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_disabled_does_not_fall_through_or_open_database(self):
        event = update()
        self.assertTrue(await handle_customer_registration(event, None))
        self.assertIn("belum diaktifkan", event.message.reply_text.call_args.args[0])

    async def test_transport_passes_numeric_identity_and_exact_text(self):
        event = update('catat_pelanggan {"notes":"  x  "}')
        service = Mock()
        service.handle.return_value = "committed"
        self.assertTrue(await handle_customer_registration(event, service))
        actor, message_id, text = service.handle.call_args.args
        self.assertEqual((actor.user_id, actor.chat_id, actor.chat_type), (42,42,"private"))
        self.assertEqual((message_id, text), (10,event.message.text))
        event.message.reply_text.assert_awaited_once_with("committed", parse_mode=None)

    async def test_start_sends_the_cara_then_the_form_as_its_own_message(self):
        event = update("catat pelanggan")
        answer = Answer(HOW)
        answer.followups = (TEMPLATE,)
        service = Mock()
        service.handle.return_value = answer
        self.assertTrue(await handle_customer_registration(event, service))
        self.assertEqual([c.args for c in event.message.reply_text.await_args_list], [(HOW,), (TEMPLATE,)])

    async def test_forwarded_and_anonymous_sender_never_reach_service(self):
        for field in ("forward_origin", "sender_chat", "via_bot"):
            event = update()
            setattr(event.message, field, object())
            service = Mock()
            await handle_customer_registration(event, service)
            service.handle.assert_not_called()

    async def test_failure_does_not_claim_success_or_leak_secret(self):
        event = update("konfirmasi_pelanggan token")
        service = Mock()
        service.handle.side_effect = RuntimeError("postgres://secret")
        await handle_customer_registration(event, service)
        reply = event.message.reply_text.call_args.args[0]
        self.assertNotIn("secret", reply)
        self.assertNotIn("tersimpan", reply)

    async def test_edit_routes_to_invalidation_even_when_command_removed(self):
        event = update("now ordinary text")
        event.edited_message, event.message = event.message, None
        service = Mock()
        service.invalidate_edit.return_value = "invalidated"
        await handle_customer_registration(event, service)
        service.invalidate_edit.assert_called_once()
        service.handle.assert_not_called()

    async def test_unrelated_text_preserves_ingestion_path(self):
        service = Mock()
        self.assertFalse(await handle_customer_registration(update("status"), service))
        service.handle.assert_not_called()

    async def test_preview_offers_save_and_cancel_buttons_once(self):
        event = update("Nama: Ani")
        service = Mock()
        service.handle.return_value = "Periksa data pelanggan:\nNama: \"Ani\"\nKirim: konfirmasi_pelanggan " + TOKEN
        await handle_customer_registration(event, service)
        event.message.reply_text.assert_awaited_once()
        text = event.message.reply_text.call_args.args[0]
        self.assertIn("Periksa data pelanggan", text)
        self.assertNotIn("Kirim:", text)
        buttons = event.message.reply_text.call_args.kwargs["reply_markup"].inline_keyboard[0]
        self.assertEqual([b.callback_data for b in buttons], [TOKEN, CANCEL_DATA])
        self.assertTrue(all(len(b.callback_data.encode()) <= 64 for b in buttons))

    async def test_malformed_confirmation_line_gets_no_buttons(self):
        event = update("Nama: Ani")
        service = Mock()
        service.handle.return_value = "x\nKirim: konfirmasi_pelanggan nothex"
        await handle_customer_registration(event, service)
        self.assertNotIn("reply_markup", event.message.reply_text.call_args.kwargs)

    async def test_save_button_uses_existing_confirmation_path(self):
        event, query, bot = callback(TOKEN, message_id=11)
        service = Mock()
        service.handle.return_value = "Pelanggan tersimpan. ID: x"
        self.assertTrue(await handle_customer_callback(event, service))
        actor, message_id, text = service.handle.call_args.args
        self.assertEqual((actor.user_id, actor.chat_id, actor.chat_type, actor.is_bot), (42, 42, "private", False))
        self.assertEqual((message_id, text), (11, "konfirmasi_pelanggan " + TOKEN))
        query.answer.assert_awaited_once()
        query.edit_message_reply_markup.assert_awaited_once_with(reply_markup=None)
        bot.send_message.assert_awaited_once_with(42, "Pelanggan tersimpan. ID: x", parse_mode=None)

    async def test_cancel_button_uses_existing_cancel_path(self):
        event, query, bot = callback(CANCEL_DATA)
        service = Mock()
        service.handle.return_value = "Draft pelanggan dibatalkan."
        await handle_customer_callback(event, service)
        self.assertEqual(service.handle.call_args.args[2], "batal pelanggan")
        bot.send_message.assert_awaited_once_with(42, "Draft pelanggan dibatalkan.", parse_mode=None)

    async def test_foreign_or_unknown_buttons_never_reach_service(self):
        for data in (None, "", "status", TOKEN.upper(), TOKEN + "0", "konfirmasi_pelanggan " + TOKEN):
            event, query, _ = callback(data)
            service = Mock()
            self.assertFalse(await handle_customer_callback(event, service))
            service.handle.assert_not_called()
            query.answer.assert_not_awaited()
        self.assertFalse(await handle_customer_callback(SimpleNamespace(callback_query=None), Mock()))

    async def test_group_or_other_user_press_is_decided_by_service(self):
        event, _, bot = callback(TOKEN, chat_type="group", user_id=7)
        service = Mock()
        service.handle.return_value = "Akses ditolak."
        await handle_customer_callback(event, service)
        actor = service.handle.call_args.args[0]
        self.assertEqual((actor.user_id, actor.chat_type), (7, "group"))
        bot.send_message.assert_awaited_once_with(42, "Akses ditolak.", parse_mode=None)

    async def test_button_failure_keeps_keyboard_and_hides_secret(self):
        event, query, bot = callback(TOKEN)
        service = Mock()
        service.handle.side_effect = RuntimeError("postgres://secret")
        await handle_customer_callback(event, service)
        query.edit_message_reply_markup.assert_not_awaited()
        reply = bot.send_message.call_args.args[1]
        self.assertNotIn("secret", reply)
        self.assertNotIn("tersimpan", reply)

    async def test_outcome_is_sent_before_keyboard_is_removed(self):
        event, query, bot = callback(TOKEN)
        order = []
        bot.send_message.side_effect = lambda *a, **k: order.append("send")
        query.edit_message_reply_markup.side_effect = lambda **k: order.append("remove")
        service = Mock()
        service.handle.return_value = "Pelanggan tersimpan. ID: x"
        await handle_customer_callback(event, service)
        self.assertEqual(order, ["send", "remove"])

    async def test_failed_delivery_keeps_keyboard_for_retry(self):
        event, query, bot = callback(TOKEN)
        bot.send_message.side_effect = RuntimeError("telegram unavailable")
        service = Mock()
        service.handle.return_value = "Pelanggan tersimpan. ID: x"
        with self.assertRaises(RuntimeError):
            await handle_customer_callback(event, service)
        query.edit_message_reply_markup.assert_not_awaited()

    async def test_button_when_disabled_does_not_open_database(self):
        event, _, bot = callback(TOKEN)
        self.assertTrue(await handle_customer_callback(event, None))
        self.assertIn("belum diaktifkan", bot.send_message.call_args.args[1])

    async def test_inaccessible_message_is_denied(self):
        event, query, bot = callback(TOKEN)
        query.message = None
        service = Mock()
        self.assertTrue(await handle_customer_callback(event, service))
        service.handle.assert_not_called()
        bot.send_message.assert_not_awaited()

    def test_configuration_defaults_disabled(self):
        with patch.dict("os.environ", {}, clear=True):
            self.assertIsNone(configured_registration())

class TelegramHandlerSelectionTests(unittest.TestCase):
    def test_startup_reports_customer_feature_state_with_flush(self):
        from telegram.ext import Application
        from core.adapters.telegram import main
        for registration, expected in ((None, "DISABLED"), (object(), "enabled")):
            with self.subTest(expected=expected):
                app = Application.builder().token("123456:TEST_ONLY_TOKEN").build()
                builder = Mock()
                builder.token.return_value.build.return_value = app
                with patch.object(main, "TOKEN", "123456:TEST_ONLY_TOKEN"), \
                     patch.object(main.Application, "builder", return_value=builder), \
                     patch.object(main, "configured_registration", return_value=registration), \
                     patch.object(Application, "run_polling"), \
                     patch("builtins.print") as printed:
                    main.main()
                lines = {call.args[0]: call.kwargs for call in printed.call_args_list}
                self.assertEqual(lines["Customer registration: " + expected], {"flush": True})
                self.assertEqual(lines["AIOS Telegram Adapter Online..."], {"flush": True})

    def test_command_edits_select_invalidation_before_start_or_generic_handler(self):
        from datetime import datetime, timezone
        from telegram import Chat, Message, MessageEntity, Update, User
        from telegram.ext import Application
        from core.adapters.telegram import main
        app = Application.builder().token("123456:TEST_ONLY_TOKEN").build()
        builder = Mock()
        builder.token.return_value.build.return_value = app
        with patch.object(main, "TOKEN", "123456:TEST_ONLY_TOKEN"), \
             patch.object(main.Application, "builder", return_value=builder), \
             patch.object(main, "configured_registration", return_value=None), \
             patch.object(Application, "run_polling"):
            main.main()
        for text in ("/start", "/unknown", "ordinary edit"):
            entities = [MessageEntity("bot_command", 0, len(text))] if text.startswith("/") else []
            message = Message(10, datetime.now(timezone.utc), Chat(42, "private"),
                              from_user=User(42, "Owner", False), text=text, entities=entities)
            event = Update(2, edited_message=message)
            first = next(handler for handler in app.handlers[0] if handler.check_update(event))
            self.assertIs(first.callback, main.handle_update)
        from telegram import CallbackQuery
        press = Update(3, callback_query=CallbackQuery("1", User(42, "Owner", False), "chat", data=TOKEN))
        first = next(handler for handler in app.handlers[0] if handler.check_update(press))
        self.assertIs(first.callback, main.handle_callback)


class CustomerNoticeTests(unittest.IsolatedAsyncioTestCase):
    async def test_member_save_sends_the_owner_notice_after_the_reply(self):
        from core.app.customer_registration import Answer
        answer = Answer("Pelanggan tersimpan. ID: tg-customer-x")
        answer.notice = (99, "ℹ️ Budi (Karyawan) mencatat pelanggan baru.")
        service = Mock()
        service.handle.return_value = answer
        event, query, bot = callback("ab" * 32)
        self.assertTrue(await handle_customer_callback(event, service))
        self.assertEqual([c.args[:2] for c in bot.send_message.await_args_list],
                         [(42, str(answer)), (99, answer.notice[1])])
        event = update("konfirmasi_pelanggan " + "ab" * 32)
        typed_bot = SimpleNamespace(send_message=AsyncMock(side_effect=RuntimeError("blocked")))
        event.message.get_bot = lambda: typed_bot
        self.assertTrue(await handle_customer_registration(event, service))  # failed notice is harmless
        event.message.reply_text.assert_awaited_once_with(answer, parse_mode=None)

    async def test_owner_is_told_even_when_the_members_reply_fails(self):
        from core.app.customer_registration import Answer
        answer = Answer("Pelanggan tersimpan. ID: tg-customer-x")
        answer.notice = (99, "ℹ️ Budi (Karyawan) mencatat pelanggan baru.")
        service = Mock()
        service.handle.return_value = answer
        event, query, bot = callback("ab" * 32)
        bot.send_message.side_effect = [RuntimeError("member chat down"), None]
        with self.assertRaises(RuntimeError):
            await handle_customer_callback(event, service)
        self.assertEqual(bot.send_message.await_args_list[-1].args[:2], (99, answer.notice[1]))
        event = update("konfirmasi_pelanggan " + "ab" * 32)
        event.message.reply_text.side_effect = RuntimeError("member chat down")
        typed_bot = SimpleNamespace(send_message=AsyncMock())
        event.message.get_bot = lambda: typed_bot
        with self.assertRaises(RuntimeError):
            await handle_customer_registration(event, service)
        typed_bot.send_message.assert_awaited_once_with(99, answer.notice[1], parse_mode=None)

