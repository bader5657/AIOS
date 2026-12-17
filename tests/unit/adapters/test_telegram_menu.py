from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

from telegram import ReplyKeyboardMarkup

from core.adapters.telegram.menu import (
    COMMANDS,
    INFO,
    MAIN_TITLE,
    MENU_BUTTON,
    NOT_ACTIVE,
    SECTIONS,
    handle_menu,
    handle_menu_callback,
    main_menu,
    section_menu,
    show_menu,
)


def message(text, chat_type="private"):
    return SimpleNamespace(text=text, chat=SimpleNamespace(id=7, type=chat_type), reply_text=AsyncMock())


def press(data):
    bot = SimpleNamespace(send_message=AsyncMock())
    query = SimpleNamespace(data=data, message=message("📋 Menu AIOS"), from_user=SimpleNamespace(id=11),
                            answer=AsyncMock(), edit_message_text=AsyncMock(), get_bot=lambda: bot)
    return SimpleNamespace(callback_query=query), query, bot


def buttons(markup):
    return [button for row in markup.inline_keyboard for button in row]


class MenuTests(unittest.IsolatedAsyncioTestCase):
    async def test_menu_words_show_the_main_menu(self):
        for text in ("menu", " Menu ", MENU_BUTTON):
            sent = message(text)
            self.assertTrue(await handle_menu(SimpleNamespace(message=sent)))
            self.assertEqual(sent.reply_text.await_args.args[0], MAIN_TITLE)
        for text in ("menu baru", "stok", None):
            self.assertFalse(await handle_menu(SimpleNamespace(message=message(text))))

    async def test_start_adds_the_menu_button_in_private_chats_only(self):
        private = message("/start")
        await show_menu(private, private.chat)
        first, second = private.reply_text.await_args_list
        self.assertIsInstance(first.kwargs["reply_markup"], ReplyKeyboardMarkup)
        self.assertEqual(second.args[0], MAIN_TITLE)
        group = message("/start", "group")
        await show_menu(group, group.chat)
        self.assertEqual(group.reply_text.await_count, 1)

    def test_every_button_is_known_and_fits_telegram(self):
        for button in buttons(main_menu()):
            self.assertIn(button.callback_data[3:], SECTIONS)
        for section in SECTIONS:
            for button in buttons(section_menu(section)):
                self.assertLessEqual(len(button.callback_data.encode()), 64)
                key = button.callback_data[3:]
                self.assertTrue(key == "main" or key in COMMANDS)
        for key, (label, command) in COMMANDS.items():
            self.assertTrue(command is not None or key in INFO)

    def test_produksi_and_beli_jadi_are_separate_buttons(self):
        stok = SECTIONS["stok"][2]
        self.assertEqual((COMMANDS["produksi"][1], COMMANDS["beli_jadi"][1]), ("produksi", "beli jadi"))
        self.assertLess(stok.index("produksi"), stok.index("beli_jadi"))

    async def test_section_button_swaps_the_menu(self):
        update, query, _ = press("mn:stok")
        route = AsyncMock()
        self.assertTrue(await handle_menu_callback(update, route))
        text = query.edit_message_text.await_args.args[0]
        self.assertTrue(text.startswith("📦 Stok"))
        route.assert_not_awaited()
        update, query, _ = press("mn:main")
        await handle_menu_callback(update, route)
        self.assertEqual(query.edit_message_text.await_args.args[0], MAIN_TITLE)

    async def test_command_button_runs_the_command_as_the_person(self):
        update, query, bot = press("mr:stok_barang")
        route = AsyncMock(return_value=True)
        self.assertTrue(await handle_menu_callback(update, route))
        sent = route.await_args.args[0]
        self.assertEqual(sent.message.text, "stok barang")
        self.assertIs(sent.effective_user, query.from_user)
        self.assertIsNone(sent.message.photo)
        bot.send_message.assert_not_awaited()

    async def test_command_nobody_answers_says_not_active(self):
        update, _, bot = press("mr:dompet")
        self.assertTrue(await handle_menu_callback(update, AsyncMock(return_value=False)))
        self.assertEqual(bot.send_message.await_args.args, (7, NOT_ACTIVE))

    async def test_info_button_explains_without_running(self):
        update, _, bot = press("mr:baca_produk")
        route = AsyncMock()
        await handle_menu_callback(update, route)
        route.assert_not_awaited()
        self.assertIn("baca produk", bot.send_message.await_args.args[1])

    async def test_other_buttons_and_unknown_keys(self):
        update, _, _ = press("bm:abc")
        self.assertFalse(await handle_menu_callback(update, AsyncMock()))
        update, query, bot = press("mr:hapus_semua")
        route = AsyncMock()
        self.assertTrue(await handle_menu_callback(update, route))
        route.assert_not_awaited()
        bot.send_message.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
