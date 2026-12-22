"""Menu tombol (rencana M1): the Admin usaha commands as buttons.

`menu`, `/menu`, the 📋 Menu button under the chat box and `/start` show the
main menu. A section button swaps the menu in place; a command button runs
the command through main's business chain as if the person had typed it, so
every role check and every Simpan / Batal step stays exactly as for typed
text. Callback data names a fixed key from this file, never free text.

M1b (Owner 2026-12-17): inside a section every menu opens four buttons,
📋 Lihat, ➕ Tambah, ✏️ Ubah and 🗑️ Hapus. Each runs a typed command or, when
the action means nothing for that menu, says where to go instead. `mr:`
buttons from menus sent before M1b still work.
"""
import re

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup

from core.adapters.telegram.admin_brain import CommandMessage, CommandUpdate

MENU_BUTTON = "📋 Menu"
MENU_WORDS = {"menu", MENU_BUTTON.casefold()}
SECTION = re.compile(r"mn:([a-z]{1,16})")
RUN = re.compile(r"mr:([a-z_]{1,24})")  # buttons in menus sent before M1b
OBJECT = re.compile(r"mo:([a-z_]{1,16})")
ACTION = re.compile(r"ma:([a-z_]{1,16}):([lthu])")

MAIN_TITLE = "📋 Menu AIOS\nPilih bagian:"
NOT_ACTIVE = "Fitur ini belum aktif di server."

# key: (button label, command typed for the person, or None for INFO text)
COMMANDS = {
    "stok": ("📦 Stok bahan", "stok"),
    "stok_barang": ("📦 Stok barang jadi", "stok barang"),
    "update_stok": ("✏️ Update stok (hitung ulang)", "update stok"),
    "catat_stok": ("📝 Catat stok masuk (satu form)", "catat stok"),
    "produksi": ("🏭 Catat produksi", "produksi"),
    "beli_jadi": ("🛍️ Catat beli jadi", "beli jadi"),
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
    "ingatan": ("🧠 Ingatan ejaan dan nama", "ingatan"),
}

INFO = {
    "baca_produk": ("Baca produk dari foto:\n"
                    "Kirim foto daftar produk, lalu tulis keterangan foto: baca produk\n"
                    "Excel/CSV juga bisa (kolom Nama, Ukuran, out 1, out 2), dengan keterangan yang sama.\n"
                    "Bot menampilkan pratinjau per barang. Tidak ada yang disimpan sebelum Anda menekan Simpan."),
}

# The four actions of every menu (rencana M1b, Owner 2026-12-17: "semua menu
# beri input update delete"). key: button label.
ACTIONS = {"l": "📋 Lihat", "t": "➕ Tambah", "u": "✏️ Ubah", "h": "🗑️ Hapus"}


def cmd(command):
    return "cmd", command


def info(text):
    return "info", text


# key: (button label, {action: ("cmd", command typed for the person) or ("info", text)}).
# An action that means nothing for its menu says in one sentence where to go;
# the Owner removes those buttons after trying them (M1b-5).
OBJECTS = {
    # 📦 Stok
    "bahan": ("📦 Stok bahan", {
        "l": cmd("stok"),
        "t": info("Stok bahan bertambah dari barang masuk: 🛒 Pembelian → 🚚 Barang masuk → ➕ Tambah."),
        "u": cmd("sisa bahan"),
        "h": info("Stok bahan tidak dihapus per angka. Salah barang masuk: 🛒 Pembelian → 🚚 Barang masuk → "
                  "🗑️ Hapus. Salah hitung: 📦 Stok bahan → ✏️ Ubah (hitung ulang)."),
    }),
    "barang": ("📦 Stok barang jadi", {
        "l": cmd("stok barang"),
        "t": cmd("catat stok"),
        "u": cmd("update stok"),
        "h": info("Salah catat produksi atau beli jadi: 📦 Stok → 🏭 Produksi atau 🛍️ Beli jadi → 🗑️ Hapus. "
                  "Salah hitung: 📦 Stok barang jadi → ✏️ Ubah (hitung ulang)."),
    }),
    "produksi": ("🏭 Produksi", {
        "l": cmd("riwayat produksi"),
        "t": cmd("produksi"),
        "u": cmd("ubah produksi"),
        "h": cmd("hapus produksi"),
    }),
    "beli_jadi": ("🛍️ Beli jadi", {
        "l": cmd("riwayat beli jadi"),
        "t": cmd("beli jadi"),
        "u": cmd("ubah beli jadi"),
        "h": cmd("hapus beli jadi"),
    }),
    "batas": ("🚨 Batas stok bahan", {
        "l": cmd("batas"),
        "t": cmd("atur batas"),
        "u": cmd("atur batas"),
        "h": info("Hapus batas: 🚨 Batas stok bahan → ✏️ Ubah, lalu tulis jumlah 0 untuk bahan itu."),
    }),
    "pemakaian": ("📉 Pemakaian bahan", {
        "l": cmd("pemakaian"),
        "t": info("Pemakaian dihitung dari hitung ulang bahan: 📦 Stok bahan → ✏️ Ubah."),
        "u": info("Pemakaian dihitung dari hitung ulang bahan: 📦 Stok bahan → ✏️ Ubah."),
        "h": info("Pemakaian tidak dihapus; salah hitung dibetulkan dengan hitung ulang: 📦 Stok bahan → ✏️ Ubah."),
    }),
    # 🧾 Penjualan
    "pesanan": ("🧾 Pesanan dan nota", {
        "l": cmd("pesanan"),
        "t": cmd("catat pesanan"),
        "u": cmd("ubah pesanan"),
        "h": cmd("hapus pesanan"),
    }),
    "bayar": ("💵 Pembayaran", {
        "l": cmd("piutang"),
        "t": cmd("bayar"),
        "u": cmd("ubah tanggal"),
        "h": cmd("hapus pembayaran"),
    }),
    "pelanggan": ("👥 Pelanggan", {
        "l": cmd("pelanggan"),
        "t": cmd("catat pelanggan"),
        "u": cmd("ubah pelanggan"),
        "h": cmd("hapus pelanggan"),
    }),
    # Perencana O9 (docs/business/perencana.md): read only, computed from the records.
    "rencana": ("🗺️ Rencana pesanan", {
        "l": cmd("rencana"),
        "t": info("Ketik: rencana 500 <nama produk> untuk melihat yang perlu disiapkan bila ada pesanan baru."),
        "u": info("Rencana dihitung dari pesanan, stok, resep bahan, dan PO; ubah datanya di menunya masing-masing."),
        "h": info("Rencana tidak disimpan, jadi tidak ada yang dihapus."),
    }),
    "laporan_jual": ("📊 Laporan penjualan", {
        "l": cmd("laporan penjualan"),
        "t": info("Laporan dihitung dari pesanan: 🧾 Pesanan dan nota → ➕ Tambah."),
        "u": info("Laporan dihitung dari pesanan; ubah lewat 🧾 Pesanan dan nota."),
        "h": info("Laporan dihitung dari pesanan; hapus lewat 🧾 Pesanan dan nota."),
    }),
    # 🏷️ Produk
    "produk": ("🏷️ Produk", {
        "l": cmd("produk"),
        "t": cmd("tambah produk"),
        "u": cmd("ubah produk"),
        "h": cmd("hapus produk"),
    }),
    "foto_produk": ("📷 Baca produk dari foto", {
        "l": info(INFO["baca_produk"]),
        "t": info(INFO["baca_produk"]),
        "u": info("Hasil baca foto diubah di pratinjau sebelum Simpan, atau lewat 🏷️ Produk → ✏️ Ubah."),
        "h": info("Produk dari foto dihapus lewat 🏷️ Produk → 🗑️ Hapus."),
    }),
    "hpp": ("🧮 HPP dan biaya", {
        "l": cmd("hpp"),
        "t": cmd("atur biaya"),
        "u": cmd("atur biaya"),
        "h": cmd("hapus biaya"),
    }),
    # Pembuat Konten KT1 (docs/business/pembuat_konten.md): drafts to copy; AIOS never posts. Owner and Admin.
    "konten": ("📣 Konten", {
        "l": cmd("konten"),
        "t": info("Ketik: buat konten <nama produk> untuk <instagram, facebook, tiktok, atau youtube> "
                  "[santai atau resmi] [catatan: ...], mis. buat konten Produk Uji A untuk instagram santai "
                  "catatan: promo akhir tahun. Di web: 🏷️ Produk → 📣 Konten → ➕ Tambah."),
        "u": info("Draf konten tidak diubah: buat draf baru dengan catatan yang lain. Setelah diposting, tandai: "
                  "pakai konten D-3 (atau tombol ✅ di bawah draf). Cari draf: cari konten <kata>."),
        "h": info("Draf konten disimpan sebagai riwayat dan tidak dihapus."),
    }),
    # Digital Asset Generator AS1–AS3 (docs/business/aset_digital.md): pictures to download; Owner and Admin.
    "gambar": ("🖼️ Gambar", {
        "l": cmd("gambar"),
        "t": info("Kirim foto produk dengan keterangan: gambar <nama produk> [polos, bingkai, atau label] "
                  "[latar putih] [tulisan: ...], mis. gambar Produk Uji A label latar putih tulisan: promo akhir "
                  "tahun. Di web: 🏷️ Produk → "
                  "🖼️ Gambar → ➕ Tambah. Dua ukuran sekaligus; tanpa harga dan tanpa nama produk."),
        "u": info("Gambar tidak diubah: buat gambar baru dengan gaya atau tulisan lain."),
        "h": info("Gambar disimpan sebagai riwayat dan tidak dihapus."),
    }),
    # Creative Agent CR1 (docs/business/creative_agent.md): plans; Owner and Admin.
    "kampanye": ("🎨 Kampanye", {
        "l": cmd("kampanye"),
        "t": info("Ketik: buat kampanye [bulan ini, bulan depan, minggu ini, atau minggu depan] [catatan: ...], "
                  "mis. buat kampanye bulan depan catatan: fokus pembeli toko online. Di web: 🏷️ Produk → "
                  "🎨 Kampanye → ➕ Tambah. Di bawah rencana ada tombol 📣 (draf konten) dan 🖼️ (gambar)."),
        "u": info("Rencana tidak diubah: buat rencana baru."),
        "h": info("Rencana disimpan sebagai riwayat dan tidak dihapus."),
    }),
    # Pengetahuan I4 (docs/business/baca_dokumen.md): files the local AI answers from; Owner only.
    "pengetahuan": ("📚 Pengetahuan", {
        "l": cmd("pengetahuan"),
        "t": info("Kirim berkas Word, Excel, CSV, PDF, atau teks dengan keterangan simpan pengetahuan (boleh diberi "
                  "judul: simpan pengetahuan: Jurnal kemasan). Di web: ⚙️ Lainnya → 📚 Pengetahuan → 📎. "
                  "Link web atau YouTube umum: ketik baca <link>, periksa ringkasannya, lalu tekan ✅ Simpan ke "
                  "Pengetahuan. Lalu tanya isinya: tanya: <pertanyaan>. Jawaban disusun AI lokal di server ini."),
        "u": info("Berkas tidak diubah: simpan versi barunya, lalu sembunyikan yang lama: sembunyikan pengetahuan "
                  "P-3 (nomornya)."),
        "h": info("Ketik sembunyikan pengetahuan P-3 (nomornya): tidak dipakai lagi untuk menjawab, isinya tetap "
                  "tersimpan di server."),
    }),
    # 🛒 Pembelian
    "barang_masuk": ("🚚 Barang masuk", {
        "l": cmd("laporan pembelian"),
        "t": cmd("catat barang masuk"),
        "u": cmd("koreksi barang masuk"),
        "h": cmd("koreksi barang masuk"),
    }),
    "po": ("📝 PO", {
        "l": cmd("sisa po"),
        "t": cmd("catat po"),
        "u": cmd("koreksi po"),
        "h": cmd("koreksi po"),
    }),
    "supplier": ("🏢 Supplier", {
        "l": cmd("supplier"),
        "t": info("Supplier baru tercatat dari surat jalan: nama yang belum terdaftar muncul di 🏢 Supplier → "
                  "📋 Lihat dengan tombol untuk menambahkannya."),
        "u": cmd("ubah supplier"),
        "h": cmd("hapus supplier"),
    }),
    "harga": ("💲 Harga bahan", {
        "l": cmd("harga"),
        "t": info("Harga bahan diambil dari PO dan barang masuk: 🛒 Pembelian → 📝 PO atau 🚚 Barang masuk."),
        "u": info("Harga bahan diubah lewat PO: 🛒 Pembelian → 📝 PO → ✏️ Ubah."),
        "h": info("Harga bahan dihapus lewat PO atau barang masuk: 🛒 Pembelian → 📝 PO atau 🚚 Barang masuk → 🗑️ Hapus."),
    }),
    # 💰 Keuangan
    "dompet": ("👛 Dompet", {
        "l": cmd("dompet"),
        "t": info("Ketik: buat dompet <nama> <usaha|campuran> <saldo awal>, mis. buat dompet Kas Toko usaha 1,5jt."),
        "u": cmd("ubah dompet"),
        "h": cmd("hapus dompet"),
    }),
    "uang": ("🧾 Catatan uang", {
        "l": cmd("catatan uang"),
        "t": cmd("keuangan"),
        "u": cmd("ubah uang"),
        "h": cmd("hapus uang"),
    }),
    "utang": ("🏦 Utang", {
        "l": cmd("utang"),
        "t": info("Utang supplier: catat utang <supplier> <jumlah> jatuh tempo <tanggal>, mis. catat utang "
                  "Supplier Uji 25jt jatuh tempo 15-01-2027.\nPinjaman bank (sekali saja): catat pinjaman <nama> "
                  "sisa pokok <jumlah> angsuran <jumlah> sisa <n> kali tanggal <tgl bayar>, mis. catat pinjaman "
                  "Bank Uji sisa pokok 100jt angsuran 3,2jt sisa 36 kali tanggal 5.\nBayar: bayar angsuran <nama> "
                  "dari <dompet>, atau bayar utang <supplier> <jumlah|lunas> dari <dompet>. Hanya Owner."),
        "u": info("Utang diubah dengan membatalkan catatannya lalu ketik ulang: batal utang U-3 (nomornya ada "
                  "di balasan bayar). Hanya Owner."),
        "h": info("Batalkan pembayaran: batal utang U-3 (catatan uangnya ikut batal). Hapus utang yang belum "
                  "ada pembayarannya: batal utang <nama>. Hanya Owner."),
    }),
    # K5b (Owner 2026-12-20: "melaporkan saran setiap bulan, ingat hanya saran"): Owner only.
    "saran": ("📈 Saran bulanan", {
        "l": cmd("saran bulanan"),
        "t": cmd("buat saran bulanan"),
        "u": info("Saran bulanan tidak diubah: isinya hanya saran dari angka bulan itu. Untuk diskusi, tanya "
                  "Penasihat lewat ketik, mis. \"bagaimana keuangan bulan lalu?\""),
        "h": info("Saran bulanan disimpan sebagai riwayat dan tidak dihapus."),
    }),
    # ⚙️ Lainnya
    "ingatan": ("🧠 Ingatan ejaan dan nama", {
        "l": cmd("ingatan"),
        "t": cmd("ingat"),
        "u": cmd("ubah ingatan"),
        "h": cmd("hapus ingatan"),
    }),
    "ekspor": ("📥 Ekspor Excel", {
        "l": cmd("ekspor"),
        "t": info("Ekspor hanya membuat file dari data yang ada."),
        "u": info("Ekspor hanya membuat file dari data yang ada."),
        "h": info("Ekspor hanya membuat file dari data yang ada."),
    }),
    "status": ("🩺 Status bot", {
        "l": cmd("status"),
        "t": info("Status hanya untuk dilihat."),
        "u": info("Status hanya untuk dilihat."),
        "h": info("Status hanya untuk dilihat."),
    }),
}

# key: (button label, title, object keys)
SECTIONS = {
    "stok": ("📦 Stok", "📦 Stok", ("bahan", "barang", "produksi", "beli_jadi", "batas", "pemakaian")),
    "jual": ("🧾 Penjualan", "🧾 Penjualan", ("pesanan", "bayar", "pelanggan", "rencana", "laporan_jual")),
    "produk": ("🏷️ Produk", "🏷️ Produk", ("produk", "foto_produk", "hpp", "konten", "gambar", "kampanye")),
    "beli": ("🛒 Pembelian", "🛒 Pembelian", ("barang_masuk", "po", "supplier", "harga")),
    "uang": ("💰 Keuangan", "💰 Keuangan", ("dompet", "uang", "utang", "saran")),
    "lain": ("⚙️ Lainnya", "⚙️ Lainnya", ("pengetahuan", "ingatan", "ekspor", "status")),
}
SECTION_OF = {key: section for section, (_, _, keys) in SECTIONS.items() for key in keys}
MAIN_ROWS = (("stok", "jual"), ("produk", "beli"), ("uang", "lain"))


# M1b-5 (Owner 2026-12-20): Tambah, Ubah and Hapus of the five read-only menus (15 buttons) only said
# where to go, so they are not shown. Their answers stay in OBJECTS, so an old button still answers, and
# the typed commands are unchanged. Baca produk dari foto keeps Ubah and Hapus (Owner's choice).
HIDDEN = frozenset([(key, action) for key in ("pemakaian", "laporan_jual", "harga", "ekspor", "status", "rencana")
                    for action in ("t", "u", "h")] + [("saran", "u"), ("saran", "h"), ("konten", "u"), ("konten", "h"),
                                                      ("gambar", "u"), ("gambar", "h"), ("kampanye", "u"),
                                                      ("kampanye", "h")])


def reply_keyboard():
    """The 📋 Menu button that stays under the chat box."""
    return ReplyKeyboardMarkup([[MENU_BUTTON]], resize_keyboard=True, is_persistent=True)


def main_menu():
    return InlineKeyboardMarkup([[InlineKeyboardButton(SECTIONS[key][0], callback_data="mn:" + key) for key in row]
                                 for row in MAIN_ROWS])


def section_menu(section):
    rows = [[InlineKeyboardButton(OBJECTS[key][0], callback_data="mo:" + key)] for key in SECTIONS[section][2]]
    rows.append([InlineKeyboardButton("⬅️ Kembali", callback_data="mn:main")])
    return InlineKeyboardMarkup(rows)


def shown_actions(key):
    """The buttons one menu shows, in order: the four, less those the Owner hid (M1b-5)."""
    return {action: label for action, label in ACTIONS.items() if (key, action) not in HIDDEN}


def object_menu(key):
    """The shown buttons of one menu (Lihat, Tambah, Ubah, Hapus), two per row, then ⬅️ Kembali."""
    buttons = [InlineKeyboardButton(label, callback_data=f"ma:{key}:{action}")
               for action, label in shown_actions(key).items()]
    rows = [buttons[start:start + 2] for start in range(0, len(buttons), 2)]
    return InlineKeyboardMarkup(rows + [[InlineKeyboardButton("⬅️ Kembali", callback_data="mn:" + SECTION_OF[key])]])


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
    opened, action = OBJECT.fullmatch(data), ACTION.fullmatch(data)
    if section is None and run is None and opened is None and action is None:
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
    if opened is not None:
        key = opened.group(1)
        if key in OBJECTS:
            await _swap(query, OBJECTS[key][0] + "\nPilih:", object_menu(key))
        return True
    if action is not None:
        key, act = action.groups()
        if key not in OBJECTS:
            return True
        kind, value = OBJECTS[key][1][act]
    else:
        key = run.group(1)
        if key not in COMMANDS:
            return True
        kind, value = ("cmd", COMMANDS[key][1]) if COMMANDS[key][1] is not None else ("info", INFO[key])
    if kind == "info":
        await query.get_bot().send_message(chat.id, value, parse_mode=None)
        return True
    if not await route(CommandUpdate(CommandMessage(message, value, user), user, chat)):
        await query.get_bot().send_message(chat.id, NOT_ACTIVE, parse_mode=None)
    return True


async def _swap(query, text, markup):
    try:
        await query.edit_message_text(text, reply_markup=markup)
    except Exception:
        pass  # Same menu pressed twice ("message is not modified"): nothing to change.
