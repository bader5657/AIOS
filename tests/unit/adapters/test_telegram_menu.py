from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

from telegram import ReplyKeyboardMarkup

from core.adapters.telegram.menu import (
    ACTIONS,
    COMMANDS,
    INFO,
    MAIN_TITLE,
    MENU_BUTTON,
    NOT_ACTIVE,
    OBJECTS,
    SECTIONS,
    handle_menu,
    handle_menu_callback,
    main_menu,
    HIDDEN,
    object_menu,
    shown_actions,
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
                self.assertTrue(key == "main" or key in OBJECTS)
        for key in OBJECTS:
            for button in buttons(object_menu(key)):
                self.assertLessEqual(len(button.callback_data.encode()), 64)
        for key, (label, command) in COMMANDS.items():
            self.assertTrue(command is not None or key in INFO)

    def test_every_menu_has_lihat_tambah_ubah_hapus(self):
        listed = [key for _, _, keys in SECTIONS.values() for key in keys]
        self.assertEqual(sorted(listed), sorted(OBJECTS))
        for key, (label, actions) in OBJECTS.items():
            self.assertEqual(set(actions), set(ACTIONS), key)
            for kind, value in actions.values():
                self.assertIn(kind, ("cmd", "info"))
                self.assertTrue(value.strip())
            labels = [button.text for button in buttons(object_menu(key))]
            if key in ("pemakaian", "laporan_jual", "harga", "ekspor", "status", "rencana"):
                self.assertEqual(labels, ["📋 Lihat", "⬅️ Kembali"])  # M1b-5: read-only pages
            elif key in ("saran", "konten", "gambar", "kampanye"):
                self.assertEqual(labels, ["📋 Lihat", "➕ Tambah", "⬅️ Kembali"])  # K5b, KT1: kept, never changed
            else:
                self.assertEqual(labels, ["📋 Lihat", "➕ Tambah", "✏️ Ubah", "🗑️ Hapus", "⬅️ Kembali"])

    def test_m1b5_hides_the_buttons_that_only_pointed_elsewhere(self):
        self.assertEqual(len(HIDDEN), 26)  # six read-only menus (O9 rencana too) x Tambah, Ubah, Hapus; Ubah, Hapus of saran, konten, gambar, kampanye
        for key, action in HIDDEN:
            self.assertEqual(OBJECTS[key][1][action][0], "info")  # never a button that runs something
        self.assertEqual(list(shown_actions("foto_produk")), ["l", "t", "u", "h"])  # Owner kept these
        self.assertEqual(list(shown_actions("harga")), ["l"])

    def test_finance_edits_are_buttons(self):
        self.assertEqual(OBJECTS["dompet"][1]["u"], ("cmd", "ubah dompet"))
        self.assertEqual(OBJECTS["dompet"][1]["h"], ("cmd", "hapus dompet"))
        self.assertEqual(OBJECTS["uang"][1]["u"], ("cmd", "ubah uang"))
        self.assertEqual(OBJECTS["uang"][1]["h"], ("cmd", "hapus uang"))

    def test_supplier_and_memory_edits_are_buttons(self):
        self.assertEqual(OBJECTS["supplier"][1]["u"], ("cmd", "ubah supplier"))
        self.assertEqual(OBJECTS["supplier"][1]["h"], ("cmd", "hapus supplier"))
        self.assertEqual(OBJECTS["ingatan"][1]["u"], ("cmd", "ubah ingatan"))
        self.assertEqual(OBJECTS["ingatan"][1]["h"], ("cmd", "hapus ingatan"))

    def test_sales_and_product_edits_are_buttons(self):
        self.assertEqual(OBJECTS["pesanan"][1]["u"], ("cmd", "ubah pesanan"))
        self.assertEqual(OBJECTS["pesanan"][1]["h"], ("cmd", "hapus pesanan"))
        self.assertEqual(OBJECTS["produk"][1]["u"], ("cmd", "ubah produk"))
        self.assertEqual(OBJECTS["produk"][1]["h"], ("cmd", "hapus produk"))
        self.assertEqual(OBJECTS["hpp"][1]["h"], ("cmd", "hapus biaya"))
        self.assertEqual(OBJECTS["bayar"][1]["h"], ("cmd", "hapus pembayaran"))

    def test_produksi_and_beli_jadi_are_separate_menus(self):
        stok = SECTIONS["stok"][2]
        self.assertLess(stok.index("produksi"), stok.index("beli_jadi"))
        self.assertEqual(OBJECTS["produksi"][1]["t"], ("cmd", "produksi"))
        self.assertEqual(OBJECTS["beli_jadi"][1]["t"], ("cmd", "beli jadi"))
        self.assertEqual(OBJECTS["produksi"][1]["h"], ("cmd", "hapus produksi"))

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

    async def test_menu_button_opens_its_four_actions(self):
        update, query, _ = press("mo:pelanggan")
        route = AsyncMock()
        self.assertTrue(await handle_menu_callback(update, route))
        text, markup = query.edit_message_text.await_args.args[0], query.edit_message_text.await_args.kwargs
        self.assertTrue(text.startswith("👥 Pelanggan"))
        back = buttons(markup["reply_markup"])[-1]
        self.assertEqual(back.callback_data, "mn:jual")
        route.assert_not_awaited()

    async def test_action_button_runs_the_command_as_the_person(self):
        update, query, bot = press("ma:pelanggan:u")
        route = AsyncMock(return_value=True)
        self.assertTrue(await handle_menu_callback(update, route))
        sent = route.await_args.args[0]
        self.assertEqual(sent.message.text, "ubah pelanggan")
        self.assertIs(sent.effective_user, query.from_user)
        bot.send_message.assert_not_awaited()

    async def test_action_without_meaning_says_where_to_go(self):
        update, _, bot = press("ma:laporan_jual:h")
        route = AsyncMock()
        await handle_menu_callback(update, route)
        route.assert_not_awaited()
        self.assertIn("Pesanan", bot.send_message.await_args.args[1])

    async def test_unknown_menu_or_action_does_nothing(self):
        for data in ("mo:rahasia", "ma:rahasia:l", "ma:pelanggan:x"):
            update, query, bot = press(data)
            route = AsyncMock()
            handled = await handle_menu_callback(update, route)
            route.assert_not_awaited()
            bot.send_message.assert_not_awaited()
            query.edit_message_text.assert_not_awaited()
            self.assertEqual(handled, data != "ma:pelanggan:x")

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
