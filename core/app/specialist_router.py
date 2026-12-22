"""Specialist Router (rencana R1b, docs/business/orkestrator.md).

One door for every input of the Owner: text, photo and mutasi. The Router
only decides where an input goes; the agents (Admin usaha, Keuangan, the
pengenal jenis foto Q1) keep doing their own work through their own paths.

Owner decisions 2026-12-17 for R1b:
1. A question that touches two parts (e.g. stok and keuangan) gets one
   combined answer.
2. Only the Owner may change data through the Router. Commands typed as
   today keep their own access rules.
3. When the Router is not sure it asks, with at most 4 buttons.
4. Text: Claude first, the local AI as fallback (as the Otak O1); a
   sentence about money is answered by the local AI only.
5. Business only: a general question gets one sentence that it is not
   available yet. Business advice is answered now (Owner 2026-12-17, "2
   iya") by the same models; it is told only the sentence, never business
   data, and it changes nothing. Since the Advisor O12 (core.app.advisor,
   2026-12-22) the Owner's general questions are answered too, and advice
   reads matching 📚 Pengetahuan parts with the local AI only.
6. No Chief of Staff.
7. Router answers go to the Owner only; changed by the Owner 2026-12-17
   ("rubah menjadi admin dan owner"): the Router serves the Owner and Admins,
   each answered in their own chat. Karyawan keep today's path.
8. Every decision is logged: the kind of input and the agent chosen. Never
   the sentence, an amount, an account or an address.
9. Memories (M2, `ingat <kata> = <arti>`) are read before a proposal.

Owner additions 2026-12-17 (revisi form dan pilihan):
- "bagaimana cara ..." is answered at once with short steps; never asked back.
- When not sure, the choices are actions ("Catat pelanggan baru", "Lihat
  pelanggan"), never data (customer or wallet names); at most 4.
- An action that needs a form or command is handed to the module that owns
  it (its bare command through the business chain); the Router writes no form.
- No amount, account number, address or phone number in the Router's own
  choices and answers (`hide`). The modules' own answers are theirs.

Nothing here touches business data except reading the role and the memories.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
import re
import secrets
import threading
import time

from core.app import (admin_brain, advisor, business_advisor, decision_engine, finance, finance_advice,
                      owner_directives, sales, tech_questions, tech_status)
from core.app.business_members import Reply, _private
from core.app.choice_memory import apply_to_sentence
from core.app.goods_receipt import _access

WIB = timezone(timedelta(hours=7))
MAX_SENTENCE = admin_brain.MAX_SENTENCE
MAX_COMMANDS = 2  # a combined answer joins at most two parts
MAX_BUTTONS = 4  # Owner decision 3, Batal included
KEEP_SECONDS = 600
MAX_PENDING = 50
TELEGRAM_LIMIT = 4000
BUTTON = re.compile(r"sr:([0-2]|b):([0-9a-f]{16})")

# Kinds of input and agents: the only words the decision log holds.
TEKS, FOTO, MUTASI = "teks", "foto", "mutasi"
ADMIN, KEUANGAN, PENGENAL, OTAK = "admin_usaha", "keuangan", "pengenal_foto", "otak"
AGENT_NAMES = {ADMIN: "📦 Admin usaha", KEUANGAN: "💰 Keuangan"}

THINKING = admin_brain.THINKING
BUSY = admin_brain.BUSY
FAILED = admin_brain.FAILED
GENERAL = "🧠 Pertanyaan umum belum tersedia; saat ini saya hanya melayani urusan usaha."
ADVICE_LEAD = "💡 Saran usaha (pendapat AI, tidak mengubah data):\n"
MAX_ADVICE = 1500
ADVICE_SCHEMA = {"type": "object", "properties": {"saran": {"type": "string"}}, "required": ["saran"]}
ADVICE_INSTRUCTIONS = (
    "Kamu penasihat untuk pemilik usaha kecil (pabrik dan toko kardus) di Indonesia. Jawab pertanyaan saran "
    "usaha dengan bahasa Indonesia sederhana, singkat (paling banyak 6 kalimat atau 5 butir), praktis, dan "
    "jujur bila ada risiko. Kamu tidak punya data usaha ini; jangan mengarang angka, nama, atau data. Bila "
    "perlu data, sarankan perintah yang bisa diketik (mis. laporan penjualan, hpp, piutang, dompet). Hanya "
    "urusan usaha. Jawab hanya JSON: {\"saran\": \"...\"}")
# R1e-2: advice from the records' own numbers, read by the local AI only.
DATA_ADVICE_LEAD = "💡 Penasihat usaha (dirangkai AI di server ini dari catatan AIOS, tidak mengubah data):\n"
FACTS_LEAD = "\n\n📊 Angka dari catatan:\n"
MAX_COMBINED_FACTS = 4000  # money facts and business facts together, for the local AI
# K5 (Owner 2026-12-20: "ingat hanya saran"): money advice for the Owner, read by the local AI only.
MONEY_ADVICE_LEAD = ("💡 Penasihat keuangan (hanya saran, dirangkai AI di server ini dari catatan AIOS, tidak "
                     "mengubah data):\n")
HOWTO_LEAD = "📝 Caranya:\n"
HOWTO_SCHEMA = {"type": "object", "properties": {"langkah": {"type": "string"}}, "required": ["langkah"]}
HIDDEN = "•••"
HIDDEN_NOTE = "\n(Nominal dan nomor tidak ditampilkan; dipakai persis seperti yang Anda ketik.)"
PRIVATE_NOTE = "\n(Rekening, telepon, dan alamat tidak ditampilkan; dipakai persis seperti yang Anda ketik.)"
UNKNOWN = ("🧠 Maaf, saya belum paham maksudnya. Saya baru mengerti urusan Admin usaha dan Keuangan, mis.:\n"
           "- \"piutang siapa saja?\"\n- \"stok bahan sekarang\"\n- \"saldo dompet\"\nAtau pakai perintah biasa.")
STALE = "Tombol ini sudah tidak berlaku (lebih dari 10 menit atau sudah dipakai). Kirim kalimatnya lagi."
CANCELLED = "Dibatalkan. Tidak ada yang diubah."
REFUSED = "📜 Tidak dijalankan: {reason} (Aturan AIOS)."
USERS = {"owner", "admin"}
ONLY_USERS = "Specialist Router hanya untuk Owner dan Admin."
ONLY_OWNER = "Mengubah data lewat Specialist Router hanya bisa oleh Owner."
ADMIN_CHANGE = ("🧠 Maksud Anda:\n{command}\n\nPerintah ini mengubah data. Lewat Router hanya Owner yang bisa "
                "mengubah data. Bila Anda berhak, ketik sendiri perintahnya.")
COMBINED = "🧠 Jawaban gabungan"
NO_ANSWER = "(tidak ada jawaban)"
CHOOSE = "🧠 Saya belum yakin maksudnya. Pilih salah satu:"

# The actions a choice may offer (Owner 2026-12-17): bare commands, each answered by its own module with
# its form, list or how-to; labels name the action, never data. The same commands as the menu buttons.
ACTIONS = {
    "stok": "📦 Lihat stok bahan",
    "stok barang": "📦 Lihat stok barang jadi",
    "update stok": "✏️ Update stok",
    "produksi": "🏭 Catat produksi",
    "pemakaian": "📉 Lihat pemakaian bahan",
    "pesanan": "🧾 Lihat atau catat pesanan",
    "piutang": "💸 Lihat piutang",
    "pelanggan": "👥 Lihat pelanggan",
    "catat pelanggan": "➕ Catat pelanggan baru",
    "ubah pelanggan": "✏️ Ubah pelanggan",
    "laporan penjualan": "📊 Laporan penjualan",
    "produk": "🏷️ Lihat atau tambah produk",
    "hpp": "🧮 Lihat HPP",
    "catat barang masuk": "🚚 Catat barang masuk",
    "catat po": "📝 Catat PO",
    "sisa po": "📋 Lihat sisa PO",
    "laporan pembelian": "📊 Laporan pembelian",
    "harga": "💲 Lihat harga bahan",
    "supplier": "🏢 Lihat supplier",
    "dompet": "👛 Lihat saldo dompet",
    "catatan uang": "🧾 Lihat catatan uang",
    "keuangan": "❓ Cara catat uang",
    "ekspor": "📥 Ekspor Excel",
}
FINANCE_ACTIONS = {"dompet", "catatan uang", "keuangan"}
# The action of a command that carries data, for a choice button: by its kind, never its text.
SALES_LABELS = {"cancel": "❌ Batalkan pesanan", "pay": "💵 Catat pembayaran", "note": "🚚 Catat pengiriman",
                "date_pay": "📅 Ubah tanggal bayar", "date_note": "📅 Ubah tanggal nota",
                "date_order": "📅 Ubah tanggal pesanan", "report": "📊 Laporan penjualan",
                "receivables": "💸 Lihat piutang", "customers": "👥 Lihat pelanggan",
                "customer_show": "✏️ Ubah pelanggan", "show": "🧾 Lihat pesanan", "customer": "🧾 Lihat pesanan",
                "pdf": "📄 Nota PDF"}
FINANCE_LABELS = {"entry": "💵 Catat uang masuk atau keluar", "move": "🔁 Pindah uang antar dompet",
                  "cancel": "❌ Batalkan catatan uang", "recategorize": "🏷️ Ubah kategori uang",
                  "wallets": "👛 Lihat saldo dompet", "recent": "🧾 Lihat catatan uang",
                  "categories": "🏷️ Lihat kategori", "uncategorized": "🏷️ Belum dikategorikan",
                  "report": "📊 Laporan keuangan", "cashflow": "📊 Arus kas", "profit_loss": "📊 Laba rugi",
                  "balance_sheet": "⚖️ Neraca", "debts": "💳 Lihat utang",
                  "pay_loan": "💳 Bayar angsuran pinjaman", "pay_debt": "💳 Bayar utang supplier",
                  "new_debt": "💳 Catat utang supplier", "new_loan": "🏦 Catat pinjaman bank",
                  "cancel_debt": "❌ Batalkan catatan utang",
                  "help": "❓ Cara catat uang"}

_HIDE = (
    re.compile(r"\brp\.?\s*[0-9][0-9.,]*", re.IGNORECASE),  # Rp2.000.000
    re.compile(r"\b[0-9][0-9.,]*\s*(?:rb|ribu|k|jt|juta|m|miliar)\b", re.IGNORECASE),  # 850rb, 2 juta
    re.compile(r"(?:\+62|\b62|\b0)8[0-9][0-9 -]{6,}[0-9]"),  # telephone
    re.compile(r"\b[0-9]{1,3}(?:[.,][0-9]{3})+\b"),  # 1.500.000
    re.compile(r"\b[0-9]{5,}\b"),  # account or other long number
)
# Owner 2026-12-17 ("Tampilkan nominal"): in the Owner's "Maksud Anda" the amount is shown, so it can be
# checked before Jalankan. A telephone, an account number (10 digits or more) and an address stay hidden.
_HIDE_PRIVATE = (
    re.compile(r"\b(?:no\.?\s*)?(?:rek|rekening|norek|va)\b\.?:?\s*[0-9][0-9 .-]*[0-9]", re.IGNORECASE),  # rek 1234
    _HIDE[2],  # telephone
    re.compile(r"\b[0-9]{10,}\b"),  # account number without "rek"
)
_HIDE_ADDRESS = re.compile(r"\b(?:jl|jln|jalan|gg|gang|alamat)\b\.?:?\s*[^\n,;]*", re.IGNORECASE)
_HOWTO = re.compile(r"^\s*(?:(?:bagaimana|gimana|gmn|bgmn|bgaimana)\s+(?:sih\s+)?"
                    r"(?:cara(?:nya)?)\b|"
                    r"cara(?:nya)?\s+\w)", re.IGNORECASE)


def hide(text):
    """The text without amounts, account or telephone numbers and addresses (Owner 2026-12-17)."""
    if type(text) is not str:
        return text
    hidden = _HIDE_ADDRESS.sub("[alamat]", text)
    for pattern in _HIDE:
        hidden = pattern.sub(HIDDEN, hidden)
    return hidden


_DATE = re.compile(r"\b[0-9]{1,2}[-/.][0-9]{1,2}[-/.][0-9]{2,4}\b")
_NUMBER = re.compile(r"\b[0-9]{1,3}(?:[.,][0-9]{3})+\b|\b[0-9]{4,}\b")
# A number after a money word that finance.private_sentence does not know (dp 500, diskon 50).
_AMOUNT_WORD = re.compile(r"\b(?:dp|uang\s+muka|panjar|nominal|sebesar|senilai|total|potongan|diskon|ongkos|"
                          r"tarif|nilai|dibayarkan|setor|setoran)[a-z]*\W{0,3}[0-9]", re.IGNORECASE)  # totalnya 500


def stays_here(sentence):
    """True when a sentence may not leave this server: money talk, or any amount-like number
    (Owner 2026-12-17: an amount is shown in "Maksud Anda" only because it is read here, never by Claude).
    A date such as 03-12-2026 alone does not count."""
    if type(sentence) is not str:
        return False
    return (finance.private_sentence(sentence) or _AMOUNT_WORD.search(sentence) is not None
            or _NUMBER.search(_DATE.sub(" ", sentence)) is not None)


def hide_private(text):
    """The text with amounts kept, but without telephone or account numbers and addresses."""
    if type(text) is not str:
        return text
    hidden = _HIDE_ADDRESS.sub("[alamat]", text)
    for pattern in _HIDE_PRIVATE:
        hidden = pattern.sub(HIDDEN, hidden)
    return hidden


def is_howto(sentence):
    """True for "bagaimana cara ...", "gimana caranya ...", "cara ...": answered at once with steps."""
    return type(sentence) is str and _HOWTO.match(sentence) is not None


def action_label(command):
    """A button label naming the action of a command, never its data."""
    plain = admin_brain._plain(command or "").casefold()
    if plain in ACTIONS:
        return ACTIONS[plain]
    money = finance.command_kind(command)
    if money is not None:
        return FINANCE_LABELS.get(money, "💰 Keuangan")
    kind = sales.command_kind(command)
    if kind is not None and kind[0] in SALES_LABELS:
        return SALES_LABELS[kind[0]]
    first = plain.split(" ", 1)[0]
    return ACTIONS.get(first, "▶️ " + first.capitalize() if first else "▶️ Perintah")


def advice_instructions(instructions):
    """Advice instructions with the Owner's standing directives first (Ingatan M4)."""
    return owner_directives.block("penasihat") + instructions


def howto_instructions():
    """For "bagaimana cara ...": short steps naming the commands to type; the module shows its own form."""
    return owner_directives.block("cara") + (
        "Kamu membantu pemilik usaha kecil memakai AIOS (web AIOS dan bot Telegram). Jawab pertanyaan "
        "\"bagaimana cara\" LANGSUNG dengan langkah singkat bernomor (paling banyak 5 langkah), bahasa "
        "Indonesia sederhana. Jangan balik bertanya. Sebut perintah yang diketik untuk membuka form atau "
        "daftar; JANGAN menulis isi form sendiri, karena form ditampilkan oleh modulnya. Jangan menulis "
        "nominal, nomor rekening, alamat, atau nomor telepon. Bila tidak ada perintah yang cocok, katakan "
        "singkat bahwa AIOS belum bisa.\n\n"
        "Perintah yang membuka form atau daftar:\n"
        + "\n".join(f"- {command} : {label.split(' ', 1)[1]}" for command, label in ACTIONS.items())
        + "\n\n" + admin_brain.CATALOG.replace("{year}", "YYYY")
        + "\n" + FINANCE_CATALOG.replace("{year}", "YYYY")
        + "\n\nJawab hanya JSON: {\"langkah\": \"...\"}")


FINANCE_READ = {"help", "wallets", "categories", "recent", "uncategorized", "report", "cashflow", "profit_loss",
                "balance_sheet", "debts"}
FINANCE_WRITE = {"entry", "move", "cancel", "recategorize", "new_debt", "new_loan", "pay_loan", "pay_debt",
                 "cancel_debt"}

FINANCE_CATALOG = """\
Perintah KEUANGAN yang HANYA MELIHAT:
- dompet : saldo semua dompet dan ringkasan bulan ini
- catatan uang : catatan uang terakhir
- kategori : daftar kategori uang
- belum dikategorikan : catatan impor bank yang belum punya kategori
- laporan keuangan {year} : laba per tahun
- arus kas {year} : uang masuk dan keluar per tahun
- laba rugi {year} : rincian biaya per kategori
- neraca : harta, utang, dan modal usaha hari ini (perkiraan)
- utang : daftar utang supplier dan pinjaman bank beserta sisanya
Perintah KEUANGAN yang MENGUBAH DATA:
- keluar <jumlah> <keterangan> dari <dompet> : catat uang keluar
- masuk <jumlah> <keterangan> ke <dompet> : catat uang masuk
- pindah <jumlah> dari <dompet> ke <dompet> : pindah uang antar dompet
- batal uang K-12 : batalkan satu catatan uang
- bayar angsuran <nama pinjaman> dari <dompet> : bayar angsuran bulan ini (pokok dan bunga dihitung sendiri)
- bayar angsuran <nama pinjaman> <jumlah> dari <dompet> : bayar lebih atau pelunasan
- bayar utang <supplier> <jumlah> dari <dompet> : bayar utang supplier
- catat utang <supplier> <jumlah> jatuh tempo <dd-mm-yyyy> : catat utang ke supplier
- catat pinjaman <nama> sisa pokok <jumlah> angsuran <jumlah> sisa <n> kali tanggal <tgl> : catat pinjaman bank
- batal utang U-3 : batalkan satu catatan utang"""

EXAMPLES = """\
Contoh:
- "piutang siapa saja?" -> {"bagian": "perintah", "perintah": ["piutang"], "pilihan": []}
- "stok bahan dan saldo dompet sekarang" -> {"bagian": "perintah", "perintah": ["stok", "dompet"], "pilihan": []}
- "tanggal pesanan P-1 harusnya 3 Desember" ->
  {"bagian": "perintah", "perintah": ["ubah tanggal P-1 03-12-{year}"], "pilihan": []}
- "laporan bulan ini" ->
  {"bagian": "tidak_jelas", "perintah": [], "pilihan": ["laporan penjualan", "laporan pembelian", "dompet"]}
- "pelanggan baru gimana" ->
  {"bagian": "tidak_jelas", "perintah": [], "pilihan": ["catat pelanggan", "pelanggan", "ubah pelanggan"]}
- "mau tambah pelanggan" -> {"bagian": "perintah", "perintah": ["catat pelanggan"], "pilihan": []}
- "sebaiknya harga produk dinaikkan?" -> {"bagian": "saran", "perintah": [], "pilihan": []}
- "strategi apa agar usaha kardus saya berkembang tahun depan?" -> {"bagian": "saran", "perintah": [], "pilihan": []}
- "sebaiknya saya beli mesin baru atau tambah karyawan?" -> {"bagian": "saran", "perintah": [], "pilihan": []}
- "bagaimana supaya saya lebih fokus dan tidak menunda pekerjaan?" -> {"bagian": "umum", "perintah": [], "pilihan": []}
- "cuaca hari ini bagaimana?" -> {"bagian": "umum", "perintah": [], "pilihan": []}"""

SCHEMA = {
    "type": "object",
    "properties": {
        "bagian": {"type": "string", "enum": ["perintah", "tidak_jelas", "cara", "saran", "umum"]},
        "perintah": {"type": "array", "items": {"type": "string"}},
        "pilihan": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["bagian", "perintah", "pilihan"],
}


def instructions(today):
    """What the model is told: rules, today, the command lists. Never business data."""
    year = str(today.year)
    return (
        "Kamu adalah Specialist Router untuk usaha kecil di Telegram. Tugasmu hanya mengarahkan kalimat "
        "pengguna ke perintah yang sudah ada, persis dengan bentuk yang ditulis. Jangan mengarang perintah.\n"
        f"Hari ini {today:%d-%m-%Y} (WIB). Tanggal ditulis DD-MM-YYYY, bulan ditulis MM-YYYY.\n"
        "- Bila kalimat jelas: bagian \"perintah\", isi satu perintah. Bila kalimat menanyakan DUA hal "
        "(mis. stok dan keuangan), isi dua perintah melihat.\n"
        "- Bila kalimat bisa berarti beberapa perintah: bagian \"tidak_jelas\", isi pilihan paling banyak "
        "3 TINDAKAN dari daftar tindakan di bawah (tanpa nama pelanggan, dompet, atau data lain).\n"
        "- Bila kalimat menanyakan cara memakai bot: bagian \"cara\".\n"
        "- Bila kalimat meminta saran, strategi, atau pendapat tentang usaha, termasuk menimbang keputusan usaha: "
        "bagian \"saran\".\n"
        "- Bila kalimat bukan urusan usaha (produktivitas pribadi, diskusi umum, topik lain): bagian \"umum\".\n"
        "Bila kalimat ingin MENGUBAH sebuah pesanan tetapi tidak menyebut nomornya, jawab dengan perintah "
        "melihat \"pesanan <nama pelanggan>\".\n\n"
        + admin_brain.CATALOG.replace("{year}", year)
        + "\n" + FINANCE_CATALOG.replace("{year}", year)
        + "\nTINDAKAN (membuka form, daftar, atau cara pakai dari modulnya):\n"
        + "\n".join(f"- {command}" for command in ACTIONS)
        + "\n\n" + EXAMPLES.replace("{year}", year)
        + "\n\nJawab hanya JSON: {\"bagian\": \"...\", \"perintah\": [...], \"pilihan\": [...]}"
    )


def _shown(command):
    """A command as the Router shows it: hidden amounts and numbers, with a note when something was hidden."""
    shown = hide(command)
    return shown + HIDDEN_NOTE if shown != command else shown


def _shown_to_owner(command):
    """A change as the Owner sees it before Jalankan: the amount shown, private numbers hidden."""
    shown = hide_private(command)
    return shown + PRIVATE_NOTE if shown != command else shown


def check(command):
    """(agent, 'read' | 'write') for a command the Router may pass on, else None."""
    if type(command) is not str or "\n" in command:
        return None
    command = admin_brain._plain(command.strip().strip("`\"'"))
    if not command or len(command) > admin_brain.MAX_COMMAND:
        return None
    if command.casefold() in ACTIONS:
        # A bare action only opens its module's form, list or how-to: nothing changes by running it.
        return (KEUANGAN if command.casefold() in FINANCE_ACTIONS else ADMIN), "read"
    money = finance.command_kind(command)
    if money is not None:
        if money in FINANCE_READ:
            return KEUANGAN, "read"
        if money in FINANCE_WRITE:
            return KEUANGAN, "write"
        return None
    kind = admin_brain.classify(command)
    return (ADMIN, kind) if kind else None


def _kind(command):
    """'read', 'write' or None (unknown) for the Decision Engine."""
    checked = check(command)
    return checked[1] if checked else None


def agent_for(text):
    """The agent a typed command belongs to (for the log): Keuangan or Admin usaha."""
    return KEUANGAN if finance.command_kind(text) is not None else ADMIN


def input_kind(text=None, caption=None, picture=False, pdf=False, transfer_caption=False):
    """teks, foto or mutasi. A PDF (bank e-Statement) or a photo captioned as a transfer is mutasi."""
    if pdf or transfer_caption:
        return MUTASI
    if picture:
        return FOTO
    return TEKS


def record(kind, agent):
    """The decision log (Owner decision 8): fixed words only, never the input itself."""
    print(f"Specialist router: input={kind} agent={agent}", flush=True)


def _commands(raw, limit):
    """The checked, distinct commands of a list from the model."""
    if not isinstance(raw, list):
        return []
    found = []
    for item in raw:
        if type(item) is not str:
            continue
        command = admin_brain._plain(item.strip().strip("`\"'"))
        if check(command) is not None and command.casefold() not in (c.casefold() for c in found):
            found.append(command)
        if len(found) >= limit:
            break
    return found


def _actions(raw, limit):
    """The distinct bare actions of the model's choices: never a command that carries data."""
    if not isinstance(raw, list):
        return []
    found = []
    for item in raw:
        if type(item) is not str:
            continue
        command = admin_brain._plain(item.strip().strip("`\"'")).casefold()
        if command in ACTIONS and command not in found:
            found.append(command)
        if len(found) >= limit:
            break
    return found


def parse(answer):
    """(bagian, commands, options, raw first command) from the model's answer; bagian None when unreadable."""
    if isinstance(answer, str):
        try:
            answer = json.loads(answer)
        except ValueError:
            return None, [], [], None
    if not isinstance(answer, dict) or answer.get("bagian") not in ("perintah", "tidak_jelas", "cara", "saran", "umum"):
        return None, [], [], None
    raw = answer.get("perintah")
    first = raw[0] if isinstance(raw, list) and raw and type(raw[0]) is str else None
    return (answer["bagian"], _commands(raw, MAX_COMMANDS), _actions(answer.get("pilihan"), MAX_BUTTONS - 1),
            first)


@dataclass(frozen=True)
class Outcome:
    """replies: send these; runs: put these commands through the normal handlers;
    combine: send the answers of `runs` as one message; agents: for the log."""
    replies: tuple = ()
    runs: tuple = ()
    combine: bool = False
    agents: tuple = ()


def combined_messages(parts):
    """The combined answer from [(agent, command, [texts])], as few messages of Telegram's size as needed.

    Nothing is cut: a section that does not fit starts a new message, and a section longer than one
    message is split over several."""
    messages, current = [], COMBINED
    for agent, command, texts in parts:
        body = "\n".join(text for text in texts if text) or NO_ANSWER
        section = f"{AGENT_NAMES.get(agent, agent)} ({command}):\n{body}"
        if len(current) + 2 + len(section) <= TELEGRAM_LIMIT:
            current += "\n\n" + section
            continue
        messages.append(current)
        while len(section) > TELEGRAM_LIMIT:
            messages.append(section[:TELEGRAM_LIMIT])
            section = section[TELEGRAM_LIMIT:]
        current = section
    messages.append(current)
    return messages


def _within(lines, room):
    kept = []
    for line in lines:
        room -= len(line) + 1
        if room < 0:
            break
        kept.append(line)
    return kept


class SpecialistRouter:
    def __init__(self, transactions, model, memory=None, today=None, clock=time.monotonic):
        self._transactions = transactions
        self._model = model
        self._memory = memory
        self._today = today or (lambda: datetime.now(WIB).date())
        self._clock = clock
        self._pending = {}
        self._lock = threading.Lock()
        self._thinking = threading.Lock()  # one sentence at a time, like the Otak

    def role(self, actor):
        """'owner' or 'admin' for someone the Router serves in a private chat, else None (decision 7)."""
        if not _private(actor):
            return None
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
        return access[0] if access is not None and access[0] in USERS else None

    def serves(self, actor):
        """True for the Owner and Admins in a private chat."""
        return self.role(actor) is not None

    def owner(self, actor):
        """True for the Owner only: the only one who changes data through the Router (decision 2)."""
        return self.role(actor) == "owner"

    def _recall(self, actor, sentence):
        if self._memory is None:
            return []
        try:
            return self._memory.recall_sentence(actor, sentence)
        except Exception:
            return []  # memories are a help; the sentence goes on without them

    def think(self, actor, text):
        """Outcome for a sentence no command understood (call `serves` first)."""
        sentence = admin_brain._plain(text or "")[:MAX_SENTENCE]
        # Decided on the sentence as written, before memories change any word: money talk stays here.
        private = stays_here(sentence)
        if not sentence:
            record(TEKS, "tidak_paham")
            return Outcome((Reply(actor.chat_id, UNKNOWN),))
        # Owner decision 9: memories first, so the proposal uses the chosen meaning and says so.
        found = self._recall(actor, sentence)
        sentence = apply_to_sentence(sentence, found)
        private = private or stays_here(sentence)  # a remembered word may carry a number too
        note = ""
        if found:
            note = "🧠 Saya ingat: " + "; ".join(f"\"{item.read_text}\" = \"{item.chosen_text}\""
                                               for item in found) + "\n"
        if tech_questions.is_question(sentence) and not is_howto(sentence) and not private and self.owner(actor):
            return self._technical(actor, sentence, note)  # CT5: the server's own summary, read by the local AI
        if not self._thinking.acquire(blocking=False):
            return Outcome((Reply(actor.chat_id, BUSY),))
        try:
            if is_howto(sentence):
                # Owner 2026-12-17: "bagaimana cara ..." gets short steps at once, never a question back.
                part, commands, options, first = "cara", [], [], None
            else:
                answer = self._model_answer(instructions(self._today()), sentence, SCHEMA, private)
                part, commands, options, first = parse(answer)
            facts, money, hits = [], False, []
            general = part == "umum" and self.owner(actor)  # Advisor O12: general talk is for the Owner
            if part == "saran" or general:
                facts, money = self._facts(actor, sentence) if part == "saran" else ([], False)
                hits = self._knowledge(sentence)
                if facts:
                    rules = finance_advice.INSTRUCTIONS if money else business_advisor.INSTRUCTIONS
                    rules += "\n".join(facts)
                else:
                    rules = advisor.GENERAL if general else ADVICE_INSTRUCTIONS
                # Records and 📚 Pengetahuan are read by the local AI only.
                advice = self._model_answer(advice_instructions(advisor.instructions(rules, sentence, hits)),
                                            sentence, ADVICE_SCHEMA, private or bool(facts) or bool(hits))
            if part == "cara":
                steps = self._model_answer(howto_instructions(), sentence, HOWTO_SCHEMA, private)
        except Exception as error:
            print(f"Specialist router: model failed ({type(error).__name__})", flush=True)
            record(TEKS, "gagal")
            return Outcome((Reply(actor.chat_id, FAILED),))
        finally:
            self._thinking.release()
        if part == "umum" and not general:
            record(TEKS, "umum")
            return Outcome((Reply(actor.chat_id, advisor.ONLY_OWNER if self._model is not None else GENERAL),))
        if part in ("saran", "cara", "umum"):
            answer, field, lead, agent = ((advice, "saran", ADVICE_LEAD, "penasihat") if part == "saran"
                                          else (advice, "saran", advisor.LEAD, "advisor") if part == "umum"
                                          else (steps, "langkah", HOWTO_LEAD, "cara"))
            text = answer.get(field) if isinstance(answer, dict) else None
            if type(text) is not str or not text.strip():
                record(TEKS, "gagal")
                return Outcome((Reply(actor.chat_id, FAILED),))
            if facts:
                # Read here only (local AI): amounts may stay; phones, accounts and addresses never.
                text = hide_private(text.strip())
                lead = MONEY_ADVICE_LEAD if money else DATA_ADVICE_LEAD
            else:
                text = hide(text.strip())
            if len(text) > MAX_ADVICE:
                text = text[:MAX_ADVICE - 1] + "…"
            if facts:
                text += FACTS_LEAD + hide_private("\n".join(facts))
            if hits:
                text += advisor.sources(hits)
            record(TEKS, agent)
            return Outcome((Reply(actor.chat_id, note + lead + text),))
        if part == "perintah" and commands:
            return self._commands(actor, commands, note)
        if part == "perintah" and first is not None:
            shown = admin_brain.by_name(first)
            if shown is not None:
                record(TEKS, ADMIN)
                return Outcome((Reply(actor.chat_id, f"{note}🧠 Saya jalankan: {shown}\n"
                                      + admin_brain.WHICH_ORDER.format(name=shown[len("pesanan "):])),),
                               runs=(shown,), agents=(ADMIN,))
        if len(options) == 1:
            # One possible action is no choice: act on it (a change still asks Jalankan or Batal).
            return self._commands(actor, options, note)
        if options:
            return self._ask(actor, options, note)
        record(TEKS, "tidak_paham")
        return Outcome((Reply(actor.chat_id, note + UNKNOWN),))

    def _technical(self, actor, sentence, note):
        """CT5 Tanya teknis: the local AI answers from the health check's summary; the summary is shown too.
        Without a local AI, or when it fails, the summary alone."""
        lines = tech_questions.facts(tech_status.load())
        if not lines:
            record(TEKS, "cto")
            return Outcome((Reply(actor.chat_id, note + tech_questions.NO_SUMMARY),))
        text = None
        if hasattr(self._model, "answer_local") and self._thinking.acquire(blocking=False):
            try:
                answer = self._model_answer(advice_instructions(tech_questions.instructions(lines)), sentence,
                                            ADVICE_SCHEMA, True)
                text = answer.get("saran") if isinstance(answer, dict) else None
            except Exception as error:
                print(f"Specialist router: technical answer failed ({type(error).__name__})", flush=True)
            finally:
                self._thinking.release()
        body = hide(text.strip()) if type(text) is str and text.strip() else ""
        if len(body) > MAX_ADVICE:
            body = body[:MAX_ADVICE - 1] + "…"
        record(TEKS, "cto")
        return Outcome((Reply(actor.chat_id, note + tech_questions.LEAD + body
                              + (tech_questions.FACTS_LEAD if body else "") + "\n".join(lines)),))

    def _knowledge(self, sentence):
        """📚 Pengetahuan parts for an advice or general question (Advisor O12); only with a local AI to read them."""
        if not hasattr(self._model, "answer_local"):
            return []
        with self._transactions() as tx:
            return advisor.knowledge_for(tx, sentence)

    def _facts(self, actor, sentence):
        """(facts, money): facts from the records for an advice question about them; [] when the question is
        not about the records, when there is no local AI to read them, or when they cannot be read.
        money: the Owner asked about the business's money (K5), so the facts are the money ones; an Admin
        asking the same gets the Penasihat usaha's facts (R1e-2) when the question is about those."""
        if not hasattr(self._model, "answer_local"):
            return [], False
        about_data = business_advisor.needs_data(sentence)
        try:
            money = finance_advice.needs_money(sentence) and self.owner(actor)
            if not money and not about_data:
                return [], False
            with self._transactions() as tx:
                found = finance_advice.facts(tx, self._today()) if money else []
                if found:
                    # Also about customers, products or stock: those facts too, within what the local AI reads.
                    more = business_advisor.facts(tx, self._today()) if about_data else []
                    return found + _within(more, MAX_COMBINED_FACTS - sum(len(line) + 1 for line in found)), True
                return (business_advisor.facts(tx, self._today()) if about_data else []), False
        except Exception as error:
            print(f"Specialist router: business facts unavailable ({type(error).__name__})", flush=True)
            return [], False

    def _model_answer(self, instructions, sentence, schema, private):
        """The model's answer; a sentence about money goes to the local model only (decision 4)."""
        started = self._clock()
        ask = self._model.answer
        if decision_engine.local_only(private) and hasattr(self._model, "answer_local"):
            ask = self._model.answer_local
        answer = ask(instructions, sentence, schema)
        print(f"Specialist router: answered in {self._clock() - started:.0f} s", flush=True)
        if isinstance(answer, str):
            try:
                answer = json.loads(answer)
            except ValueError:
                return None
        return answer

    def _commands(self, actor, commands, note):
        checked = [(command,) + check(command) for command in commands]
        agents = tuple(dict.fromkeys(agent for _, agent, _ in checked))
        # Decision Engine O10: the rule book decides, for every command the AI suggested.
        owner = self.owner(actor)
        levels = [decision_engine.judged(decision_engine.kind_of(command, _kind), owner) for command in commands]
        if len(checked) == 1:
            command, agent, kind = checked[0]
            level, reason = levels[0]
            if level == decision_engine.SENDIRI:
                record(TEKS, agent)
                return Outcome((Reply(actor.chat_id, f"{note}🧠 Saya jalankan: {hide(command)}"),),
                               runs=(command,), agents=(agent,))
            if level == decision_engine.TANYA or reason == decision_engine.NOT_OWNER:
                return self._propose(actor, command, agent, note)
            record(TEKS, "ditolak")
            return Outcome((Reply(actor.chat_id, note + REFUSED.format(reason=reason)),), agents=(agent,))
        if all(level == decision_engine.SENDIRI for level, _ in levels):
            # Owner decision 1: two parts, one combined answer.
            record(TEKS, "+".join(agents))
            return Outcome((Reply(actor.chat_id, note + "🧠 Saya jalankan: " + " dan ".join(map(hide, commands))),),
                           runs=tuple(commands), combine=True, agents=tuple(agent for _, agent, _ in checked))
        # A change mixed with another command: not sure, so ask (decision 3).
        return self._ask(actor, commands, note)

    def _propose(self, actor, command, agent, note):
        record(TEKS, agent)
        if not self.owner(actor):
            # Owner decision 2: an Admin sees the command but gets no [Jalankan] here.
            return Outcome((Reply(actor.chat_id, note + ADMIN_CHANGE.format(command=_shown(command))),),
                           agents=(agent,))
        token = self._keep(actor, ("jalan", (command,)))
        return Outcome((Reply(
            actor.chat_id,
            f"{note}🧠 Maksud Anda:\n{_shown_to_owner(command)}\n\nPerintah ini mengubah data. Tekan Jalankan bila benar, "
            "atau Batal. (berlaku 10 menit)",
            ((("✅ Jalankan", f"sr:0:{token}"), ("❌ Batal", f"sr:b:{token}")),)),), agents=(agent,))

    def _ask(self, actor, options, note):
        options = list(options)[:MAX_BUTTONS - 1]
        record(TEKS, "tidak_yakin")
        token = self._keep(actor, ("pilih", tuple(options)))
        # Owner 2026-12-17: a choice names an action, never data.
        rows = tuple(((action_label(option), f"sr:{number}:{token}"),) for number, option in enumerate(options))
        return Outcome((Reply(actor.chat_id, f"{note}{CHOOSE}", rows + ((("❌ Batal", f"sr:b:{token}"),),)),))

    def _keep(self, actor, held):
        now = self._clock()
        with self._lock:
            for key in [k for k, v in self._pending.items() if v[3] <= now]:
                del self._pending[key]
            while len(self._pending) >= MAX_PENDING:
                del self._pending[min(self._pending, key=lambda k: self._pending[k][3])]
            token = secrets.token_hex(8)
            self._pending[token] = (actor.user_id, actor.chat_id, held, now + KEEP_SECONDS)
        return token

    def press(self, actor, data):
        """Outcome for a Router button; None for other buttons. The Owner is checked again here."""
        match = BUTTON.fullmatch(data) if type(data) is str else None
        if match is None:
            return None
        with self._lock:
            kept = self._pending.get(match.group(2))
            if (kept is None or kept[3] <= self._clock() or kept[0] != actor.user_id
                    or kept[1] != actor.chat_id):
                return Outcome((Reply(actor.chat_id, STALE),))
            mode, commands = kept[2]
            number = None if match.group(1) == "b" else int(match.group(1))
            if number is not None and number >= len(commands):
                return Outcome((Reply(actor.chat_id, STALE),))
            del self._pending[match.group(2)]
        if number is None:
            return Outcome((Reply(actor.chat_id, CANCELLED),))
        role = self.role(actor)
        if role is None:
            return Outcome((Reply(actor.chat_id, ONLY_USERS),))
        command = commands[number]
        checked = check(command)
        if checked is None:
            return Outcome((Reply(actor.chat_id, STALE),))
        agent, kind = checked
        level, _ = decision_engine.judged(decision_engine.kind_of(command, _kind), role == "owner")
        if level == decision_engine.TOLAK:
            return Outcome((Reply(actor.chat_id, ONLY_OWNER),))  # Owner decision 2
        if mode == "pilih" and level == decision_engine.TANYA:
            # A chosen change is still shown first with [Jalankan].
            return self._propose(actor, command, agent, "")
        record(TEKS, agent)
        return Outcome(runs=(command,), agents=(agent,))
