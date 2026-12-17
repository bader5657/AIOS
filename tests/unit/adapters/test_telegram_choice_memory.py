"""Telegram transport of memori pilihan (rencana M2), with made-up words."""
import os
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_telegram_business_members import members_update
from core.adapters.telegram import choice_memory as transport
from core.adapters.telegram.choice_memory import (
    KEPT, STALE_USE, configured_choice_memory, handle_choice_memory, handle_choice_memory_callback, offer_choices,
    recall_then, remember_reading,
)
from core.app.business_members import Reply
from core.app.choice_memory import Found
from core.app.customer_registration import Actor

ACTOR = Actor(7, 7, "private", False)
FORM = "Supplier: Uji\nBarang:\nInner EF Batlle EF; 500 lembar"
FOUND = [Found(1, "Batlle EF", "Battle EF", "ejaan")]


def press(data, user_id=7):
    bot = SimpleNamespace(send_message=AsyncMock())
    query = SimpleNamespace(data=data, answer=AsyncMock(), from_user=SimpleNamespace(id=user_id, is_bot=False),
                            message=SimpleNamespace(chat=SimpleNamespace(id=user_id, type="private")),
                            get_bot=lambda: bot, edit_message_reply_markup=AsyncMock())
    return SimpleNamespace(callback_query=query), bot


class TelegramChoiceMemoryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        pace = patch("core.adapters.telegram.business_members.asyncio.sleep", AsyncMock())
        pace.start()
        self.addCleanup(pace.stop)
        transport._WAITING.clear()
        transport._READINGS.clear()

    async def ask(self, memory):
        event, bot = members_update("x")
        go = AsyncMock()
        await recall_then(event.message, ACTOR, memory, FORM, go)
        return go, bot

    async def test_without_memories_the_preview_follows_at_once(self):
        for memory in (None, Mock(recall=Mock(return_value=[])), Mock(recall=Mock(side_effect=RuntimeError))):
            go, bot = await self.ask(memory)
            go.assert_awaited_once_with(FORM)
            bot.send_message.assert_not_awaited()
        self.assertEqual(transport._READINGS[7][1], FORM)

    async def test_ya_uses_the_memories(self):
        memory = Mock(recall=Mock(return_value=FOUND))
        go, bot = await self.ask(memory)
        go.assert_not_awaited()
        args, kwargs = bot.send_message.await_args
        self.assertEqual(args[1], "Saya ingat: \"Batlle EF\" dibaca sebagai \"Battle EF\". Pakai ini?")
        ya, ubah = kwargs["reply_markup"].inline_keyboard[0]
        self.assertEqual((ya.text, ubah.text), ("✅ Ya", "✏️ Ubah"))
        event, pressed = press(ya.callback_data, user_id=8)  # someone else's press
        self.assertTrue(await handle_choice_memory_callback(event, memory))
        self.assertEqual(pressed.send_message.await_args.args[1], STALE_USE)
        go.assert_not_awaited()
        event, pressed = press(ya.callback_data)
        self.assertTrue(await handle_choice_memory_callback(event, memory))
        go.assert_awaited_once_with("Supplier: Uji\nBarang:\nInner EF Battle EF; 500 lembar")
        memory.used.assert_called_once_with(ACTOR, FOUND)
        event, pressed = press(ya.callback_data)  # used once
        await handle_choice_memory_callback(event, memory)
        self.assertEqual(pressed.send_message.await_args.args[1], STALE_USE)
        self.assertEqual(go.await_count, 1)

    async def test_ubah_keeps_the_reading(self):
        memory = Mock(recall=Mock(return_value=FOUND))
        go, bot = await self.ask(memory)
        ubah = bot.send_message.await_args.kwargs["reply_markup"].inline_keyboard[0][1]
        event, pressed = press(ubah.callback_data)
        self.assertTrue(await handle_choice_memory_callback(event, memory))
        self.assertEqual(pressed.send_message.await_args.args[1], KEPT)
        go.assert_awaited_once_with(FORM)
        memory.used.assert_not_called()

    async def test_other_buttons_are_not_ours(self):
        event, _ = press("bm:" + "0" * 48)
        self.assertFalse(await handle_choice_memory_callback(event, Mock()))

    async def test_proposal_buttons_go_to_the_service(self):
        memory = Mock()
        memory.press.return_value = [Reply(7, "✅ Diingat")]
        event, bot = press("mi:y:" + "a" * 24)
        self.assertTrue(await handle_choice_memory_callback(event, memory))
        self.assertEqual(memory.press.call_args.args[1], "mi:y:" + "a" * 24)
        self.assertEqual(bot.send_message.await_args.args[1], "✅ Diingat")

    async def test_menu_edit_buttons_go_to_the_service(self):
        memory = Mock()
        memory.press.return_value = [Reply(7, "Hapus?")]
        event, _ = press("mi:f:3")
        self.assertTrue(await handle_choice_memory_callback(event, memory))
        event.callback_query.edit_message_reply_markup.assert_not_awaited()  # the list stays
        event, _ = press("mi:c:3")
        self.assertTrue(await handle_choice_memory_callback(event, memory))
        self.assertEqual(memory.press.call_args.args[1], "mi:c:3")
        event.callback_query.edit_message_reply_markup.assert_awaited_once_with(reply_markup=None)

    async def test_commands(self):
        event, bot = members_update("ingatan")
        memory = Mock()
        memory.handle.return_value = [Reply(7, "🧠 Ingatan bot (1):")]
        self.assertTrue(await handle_choice_memory(event, memory))
        self.assertEqual(bot.send_message.await_args.args[1], "🧠 Ingatan bot (1):")
        event, _ = members_update("stok")
        self.assertFalse(await handle_choice_memory(event, memory))
        event, _ = members_update("lupa Uji")
        self.assertTrue(await handle_choice_memory(event, None))
        self.assertIn("belum aktif", event.message.reply_text.call_args.args[0])
        event, _ = members_update("ingatan")
        memory.handle.side_effect = RuntimeError("host=db password=secret")
        self.assertTrue(await handle_choice_memory(event, memory))
        self.assertNotIn("secret", event.message.reply_text.call_args.args[0])

    async def test_a_corrected_reading_is_offered_once(self):
        remember_reading(7, FORM)
        memory = Mock()
        memory.offer.return_value = [Reply(7, "Anda memperbaiki hasil baca: ...", (("✅ Ya, ingat", "mi:y:x"),))]
        corrected = FORM.replace("Batlle", "Battle")
        event, bot = members_update(corrected)
        await offer_choices(event, memory)
        self.assertEqual(memory.offer.call_args.args[1:], (FORM, corrected))
        self.assertEqual(bot.send_message.await_count, 1)
        event, bot = members_update(corrected)
        await offer_choices(event, memory)
        bot.send_message.assert_not_awaited()
        event, bot = members_update("stok")  # one-line commands are never compared
        remember_reading(7, FORM)
        await offer_choices(event, memory)
        self.assertEqual(memory.offer.call_count, 1)

    def test_an_older_photo_finishing_later_never_replaces_the_newer_reading(self):
        remember_reading(7, "baru", photo_id=20)
        remember_reading(7, "lama", photo_id=10)
        self.assertEqual(transport._READINGS[7][1], "baru")
        remember_reading(7, "lebih baru", photo_id=30)
        self.assertEqual(transport._READINGS[7][1], "lebih baru")

    def test_follows_the_goods_receipt_flag(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(configured_choice_memory())
        with patch.dict(os.environ, {"AIOS_GOODS_RECEIPT_ENABLED": "1"}, clear=True), self.assertRaises(ValueError):
            configured_choice_memory()


if __name__ == "__main__":
    unittest.main()
