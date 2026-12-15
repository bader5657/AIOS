"""Menu tombol (rencana M1): the Admin usaha commands as buttons.

`menu`, `/menu`, the 📋 Menu button under the chat box and `/start` show the
main menu. A section button swaps the menu in place; a command button runs
the command through main's business chain as if the person had typed it, so
every role check and every Simpan / Batal step stays exactly as for typed
text. Callback data names a fixed key from this file, never free text.
"""
import re

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup

from core.adapters.telegram.admin_brain import CommandMessage, CommandUpdate

MENU_BUTTON = "📋 Menu"
MENU_WORDS = {"menu", MENU_BUTTON.casefold()}
SECTION = re.compile(r"mn:([a-z]{1,16})")
RUN = re.compile(r"mr:([a-z_]{1,24})")

MAIN_TITLE = "📋 Menu AIOS\nPilih bagian:"
NOT_ACTIVE = "Fitur ini belum aktif di server."

# key: (button label, command typed for the person, or None for INFO text)
COMMANDS = {
    "stok": ("📦 Stok bahan", "stok"),
    "stok_barang": ("📦 Stok barang jadi", "stok barang"),
    "update_stok": ("✏️ Update stok (hitung ulang)", "update stok"),
    "produksi": ("🏭 Catat produksi / beli jadi", "produksi"),
    "pemakaian": ("📉 Pemakaian bahan", "pemakaian"),
    "pesanan": ("🧾 Pesanan (lihat dan catat)", "pesanan"),
    "piutang": ("💸 Piutang", "piutang"),
    "pelanggan": ("👥 Daftar pelanggan", "pelanggan"),
    "catat_pelanggan": ("➕ Tambah pelanggan", "catat pelanggan"),
    "laporan_penjualan": ("📊 Laporan penjualan", "laporan penjualan"),
    "produk": ("🏷️ Daftar dan tambah produk", "produk"),
    "baca_produk": ("📷 Baca produk dari foto", None),
    "hpp": ("🧮 HPP", "hpp"),
    "barang_masuk": ("🚚 Catat barang masuk", "catat barang masuk"),
    "catat_po": ("📝 Catat PO", "catat po"),
    "sisa_po": ("📋 Sisa PO", "sisa po"),
    "laporan_pembelian": ("📊 Laporan pembelian", "laporan pembelian"),
    "harga": ("💲 Harga bahan", "harga"),
    "supplier": ("🏢 Daftar supplier", "supplier"),
    "dompet": ("👛 Saldo dompet", "dompet"),
    "keuangan": ("❓ Cara pakai keuangan", "keuangan"),
    "ekspor": ("📥 Ekspor Excel", "ekspor"),
    "status": ("🩺 Status bot", "status"),
}

INFO = {
    "baca_produk": ("Baca produk dari foto:\n"
                    "Kirim foto daftar produk, lalu tulis keterangan foto: baca produk\n"
                    "Bot menampilkan pratinjau per barang. Tidak ada yang disimpan sebelum Anda menekan Simpan."),
}

# key: (button label, title, command keys)
SECTIONS = {
    "stok": ("📦 Stok", "📦 Stok", ("stok", "stok_barang", "update_stok", "produksi", "pemakaian")),
    "jual": ("🧾 Penjualan", "🧾 Penjualan",
             ("pesanan", "piutang", "pelanggan", "catat_pelanggan", "laporan_penjualan")),
    "produk": ("🏷️ Produk", "🏷️ Produk", ("produk", "baca_produk", "hpp")),
    "beli": ("🛒 Pembelian", "🛒 Pembelian",
             ("barang_masuk", "catat_po", "sisa_po", "laporan_pembelian", "harga", "supplier")),
    "uang": ("💰 Keuangan", "💰 Keuangan", ("dompet", "keuangan")),
    "lain": ("⚙️ Lainnya", "⚙️ Lainnya", ("ekspor", "status")),
}
MAIN_ROWS = (("stok", "jual"), ("produk", "beli"), ("uang", "lain"))


def reply_keyboard():
    """The 📋 Menu button that stays under the chat box."""
    return ReplyKeyboardMarkup([[MENU_BUTTON]], resize_keyboard=True, is_persistent=True)


def main_menu():
    return InlineKeyboardMarkup([[InlineKeyboardButton(SECTIONS[key][0], callback_data="mn:" + key) for key in row]
                                 for row in MAIN_ROWS])


def section_menu(section):
    rows = [[InlineKeyboardButton(COMMANDS[key][0], callback_data="mr:" + key)] for key in SECTIONS[section][2]]
    rows.append([InlineKeyboardButton("⬅️ Kembali", callback_data="mn:main")])
    return InlineKeyboardMarkup(rows)


def is_menu_text(text):
    return type(text) is str and " ".join(text.split()).casefold() in MENU_WORDS


def _private(chat):
    return getattr(chat, "type", None) == "private"


async def show_menu(message, chat):
    """The main menu; in a private chat the 📋 Menu button under the chat box comes along."""
    if _private(chat):
        await message.reply_text("Tekan 📋 Menu di bawah kapan saja untuk membuka menu.",
                                 reply_markup=reply_keyboard())
    await message.reply_text(MAIN_TITLE, reply_markup=main_menu())


async def handle_menu(update):
    """True when the message asked for the menu."""
    message = getattr(update, "message", None)
    if message is None or not is_menu_text(getattr(message, "text", None)):
        return False
    await message.reply_text(MAIN_TITLE, reply_markup=main_menu())
    return True


async def handle_menu_callback(update, route):
    """True for a menu button. `route(update)` is main's business chain."""
    query = getattr(update, "callback_query", None)
    data = getattr(query, "data", None)
    if type(data) is not str:
        return False
    section, run = SECTION.fullmatch(data), RUN.fullmatch(data)
    if section is None and run is None:
        return False
    await query.answer()
    message, user = query.message, query.from_user
    chat = getattr(message, "chat", None)
    if message is None or user is None or chat is None:
        return True
    if section is not None:
        key = section.group(1)
        if key == "main":
            await _swap(query, MAIN_TITLE, main_menu())
        elif key in SECTIONS:
            await _swap(query, SECTIONS[key][1] + "\nPilih:", section_menu(key))
        return True
    key = run.group(1)
    if key not in COMMANDS:
        return True
    command = COMMANDS[key][1]
    if command is None:
        await query.get_bot().send_message(chat.id, INFO[key], parse_mode=None)
        return True
    # A fresh message carries the command: handlers that refuse a message older
    # than the person's last one (catat pelanggan) see it as the newest, as when typed.
    sent = await query.get_bot().send_message(chat.id, "▶️ " + command, parse_mode=None)
    if not await route(CommandUpdate(CommandMessage(sent, command, user), user, chat)):
        await query.get_bot().send_message(chat.id, NOT_ACTIVE, parse_mode=None)
    return True


async def _swap(query, text, markup):
    try:
        await query.edit_message_text(text, reply_markup=markup)
    except Exception:
        pass  # Same menu pressed twice ("message is not modified"): nothing to change.
