"""Keuangan: dompet dan catatan uang (rencana K1-a, docs/business/keuangan.md).

Owner decisions 2026-12-11 (business only; personal finance is not built):
- A wallet is usaha or campuran (a mixed bank account, used for business
  and personal money for now; the two are split later). Every entry is a
  business entry with a usaha category.
- Only the Owner and Admins: Admins see and record usaha wallets only;
  mixed wallets are the Owner's.
- Entries are add-only (cancel, then type again). A wallet's balance is
  worked out when read: opening balance, entries, and sales payments
  (tunai / transfer) going to the wallet chosen for that method.
- Finance stays on this server: sentences that look like money talk are
  never sent to an outside AI (see `private_sentence`).

Commands: keuangan, dompet, buat dompet, dompet tunai / transfer <nama>,
masuk, keluar, pindah, kategori, tambah kategori, catatan uang,
batal uang K-<n>.

The 💰 Keuangan menu (rencana M1b-4) shows records as buttons:
- `hapus uang` / `batal uang`: pick an entry, Ya / Batal, then it is cancelled.
- `ubah uang`: pick an entry. A typed one is cancelled after Ya and the bot
  sends the sentence to type again; an imported one gets category buttons.
- `ubah dompet` (Owner): pick a wallet; the bot sends
  `ganti nama dompet <lama> menjadi <lama>` to copy and change.
- `hapus dompet` (Owner, migration 0034): pick a wallet with nothing left in
  it and not taking sales payments, Ya / Batal; it is closed (kept with its
  entries, no longer offered).
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import re

from core.app import debts
from core.app.business_members import DENIED, Reply, _private
from core.app.category_habits import Habits
from core.app.goods_receipt import ROLE_NAMES, _access, operator_reference
from core.app.goods_receipt_form import _date, rupiah as _rupiah

WIB = timezone(timedelta(hours=7))
KINDS = ("usaha", "campuran")
SIDES = ("usaha",)
METHODS = ("tunai", "transfer")
MAX_AMOUNT = Decimal("10000000000")  # Rp10 miliar per entry
MAX_WALLETS = 20
MAX_CATEGORIES = 60
NAME_LIMIT = 40
NOTE_LIMIT = 200
RECENT = 15
OTHER = "lain-lain"
UNCATEGORIZED_SHOWN = 30
NOT_READY = "Keuangan belum dipasang di server (migrasi 0028)."
OWNER_ONLY = "Hanya Owner yang bisa melakukan ini."
DEBT_KINDS = ("debts", "new_loan", "new_debt", "pay_loan", "pay_debt", "cancel_debt")
# Help text, one line per command, in groups (Owner 2026-12-17). Keuangan only
# supplies the command lines; "bagaimana cara ..." questions are answered by Otak.
HELP_GROUPS = (
    ("👛 Lihat saldo", (
        "dompet: saldo semua dompet dan ringkasan bulan ini",
        "catatan uang: 15 catatan terakhir",
        "buat dompet <nama> <usaha|campuran> <saldo awal> (Owner), mis. \"buat dompet Kas Toko usaha 1,5jt\"; "
        "rekening yang dipakai campur: campuran",
        "dompet tunai <nama> / dompet transfer <nama> (Owner): pembayaran pesanan masuk sendiri ke dompet itu",
    )),
    ("✍️ Catat uang", (
        "masuk <jumlah> <keterangan> ke <dompet>, mis. \"masuk 2jt modal ke Bank\"",
        "keluar <jumlah> <keterangan> dari <dompet>, mis. \"keluar 850rb listrik dari Kas Toko\"",
        "batal uang K-12: salah catat, batalkan lalu ketik ulang",
    )),
    ("🔁 Pindah dompet", (
        "pindah <jumlah> dari <dompet> ke <dompet>, mis. \"pindah 5jt dari Bank ke Kas Toko\"",
    )),
    ("📊 Laporan (Owner)", (
        "laporan keuangan 2026: laba per tahun",
        "arus kas 2026: uang masuk dan keluar per tahun",
        "laba rugi 2026: rincian biaya per kategori",
        "neraca: harta, utang, dan modal usaha hari ini (perkiraan)",
    )),
    ("💳 Utang (Owner)", debts.HELP_LINES),
    ("🏷️ Kategori", (
        "kategori: daftar kategori (dibaca dari keterangan: bahan baku, gaji, listrik, ...)",
        "tambah kategori usaha <nama> (Owner)",
        "ubah kategori K-12 listrik (Owner, hanya catatan impor bank)",
        "belum dikategorikan (Owner): catatan impor bank yang masih lain-lain, dengan nomornya",
    )),
    ("📥 Impor (Owner)", (
        "impor: cara mengimpor riwayat rekening bank dari PDF e-Statement",
    )),
)
HELP_NOTES = (
    "tanggal lain: tambahkan \"tgl 05-12-2026\"",
    "jumlah boleh 850rb, 1,5jt, 2 juta atau 2.000.000",
)


def help_text():
    """The finance help: one line per command, grouped, then the notes."""
    parts = ["Perintah Keuangan:"]
    for title, lines in HELP_GROUPS:
        parts.append("\n" + title + "\n" + "\n".join("- " + line for line in lines))
    parts.append("\nCatatan untuk masuk, keluar, pindah:\n" + "\n".join("- " + line for line in HELP_NOTES))
    return "\n".join(parts)


HOW = help_text()

_SPACES = re.compile(r"\s+")
_YEAR = re.compile(r"laporan keuangan\s+(?P<year>20[0-9]{2})")
_CASH_YEAR = re.compile(r"arus kas\s+(?P<year>20[0-9]{2})")
_PL_YEAR = re.compile(r"laba rugi\s+(?P<year>20[0-9]{2})")
_AMOUNT = (r"(?:rp\.?\s*)?[0-9][0-9.,]*(?:\s*(?:rb|ribu|k|jt|juta|m|miliar)\b)?")
_ENTRY = re.compile(r"(?P<verb>masuk|keluar)\s+(?P<amount>" + _AMOUNT + r")(?P<rest>.*)", re.IGNORECASE)
_MOVE = re.compile(r"pindah\s+(?P<amount>" + _AMOUNT + r")\s+dari\s+(?P<from>.+?)\s+ke\s+(?P<to>.+)",
                   re.IGNORECASE)
_DAY = re.compile(r"\s*\b(?:tgl|tanggal)\.?\s*(?P<day>[0-9]{1,2}[-/.][0-9]{1,2}[-/.][0-9]{4})\b", re.IGNORECASE)
_NEW_WALLET = re.compile(r"buat dompet\s+(?P<name>.+?)\s+(?P<kind>usaha|campuran)"
                         r"(?:\s+(?:saldo(?:\s+awal)?\s+)?(?P<amount>" + _AMOUNT + r"))?", re.IGNORECASE)
_SALES_WALLET = re.compile(r"dompet\s+(?P<method>tunai|transfer)\s+(?P<name>.+)", re.IGNORECASE)
_NEW_CATEGORY = re.compile(r"tambah kategori\s+(?P<side>usaha)\s+(?P<name>.+)", re.IGNORECASE)
_CANCEL = re.compile(r"batal uang\s+k-?(?P<number>[0-9]{1,9})", re.IGNORECASE)
_RENAME_WALLET = re.compile(r"ganti nama dompet\s+(?P<old>.+?)\s+menjadi\s+(?P<new>.+)", re.IGNORECASE)
# Menu buttons (M1b-4): an entry (by number) or a wallet (by id) picked; c = after Ya; fek: a category.
ENTRY_PICK = re.compile(r"fe:([hu]):([1-9][0-9]{0,8})")
ENTRY_CONFIRM = re.compile(r"fec:([hu]):([1-9][0-9]{0,8})")
ENTRY_CATEGORY = re.compile(r"fek:([1-9][0-9]{0,8}):([1-9][0-9]{0,4})")
WALLET_PICK = re.compile(r"fw:([hu]):([1-9][0-9]{0,4})")
WALLET_CONFIRM = re.compile(r"fwc:h:([1-9][0-9]{0,4})")
KEEP = "fen"
BUTTONS = (ENTRY_PICK, ENTRY_CONFIRM, ENTRY_CATEGORY, WALLET_PICK, WALLET_CONFIRM)
CATEGORY_BUTTONS = 40
CHANGES_NOT_READY = "Ubah nama dan hapus dompet belum dipasang di server (migrasi 0034)."
STALE = "Pilihan ini sudah tidak berlaku (sudah berubah atau dibatalkan). Buka lagi dari menu."
_RECATEGORIZE = re.compile(r"ubah kategori\s+k-?(?P<number>[0-9]{1,9})\s+(?P<category>.+)", re.IGNORECASE)
_NUMBER = re.compile(r"(?:rp\.?\s*)?(?P<num>[0-9][0-9.,]*)\s*(?P<unit>rb|ribu|k|jt|juta|m|miliar)?", re.IGNORECASE)
_SCALE = {"rb": 1000, "ribu": 1000, "k": 1000, "jt": 1_000_000, "juta": 1_000_000,
          "m": 1_000_000_000, "miliar": 1_000_000_000}
# Money talk: such a sentence goes to the local AI only (finance stays here).
_PRIVATE = re.compile(
    r"\b(?:uang|duit|dompet|saldo|rekening|bank|bca|mutasi|keuangan|gaji|utang|hutang|cicilan|tabungan|"
    r"pribadi|pengeluaran|pemasukan|modal|prive|kas|transfer|tf|keluar|masuk|pindah|kategori|listrik|sewa|"
    r"pajak|pinjam|pinjaman|investasi|aset|harta|neraca|laba|rugi|untung|biaya|bayar|membayar|dibayar|bayaran|beli|"
    r"membeli|belanja|tagihan|lunas|tunai|cash|ongkir|harga|ribu|juta|rupiah)\b"
    # amounts: 850rb, 1,5jt, 2 juta, Rp2.000.000, 15k
    r"|\b[0-9][0-9.,]*\s*(?:rb|ribu|k|jt|juta|m|miliar)\b|\brp\.?\s*[0-9]", re.IGNORECASE)


def rupiah(value):
    """Rp1.500.000; a negative balance as -Rp1.500.000."""
    value = Decimal(value)
    return ("-" if value < 0 else "") + _rupiah(abs(value))


class FinanceError(ValueError):
    """A sentence that cannot be read; the text says why."""


def _key(text):
    return _SPACES.sub(" ", str(text)).strip().casefold()


def private_sentence(text):
    """Whether a free sentence talks about money: it must stay on this server."""
    return type(text) is str and _PRIVATE.search(text) is not None


def command_kind(text):
    """The command's kind, or None when the text is not a finance command."""
    if type(text) is not str or "\n" in text.strip():
        return None
    key = _key(text)
    if key in ("keuangan", "dompet", "kategori", "catatan uang"):
        return {"keuangan": "help", "dompet": "wallets", "kategori": "categories",
                "catatan uang": "recent"}[key]
    if key.startswith("buat dompet ") or key == "buat dompet":
        return "new_wallet"
    if _SALES_WALLET.fullmatch(key):
        return "sales_wallet"
    if key.startswith("tambah kategori"):
        return "new_category"
    if key in ("batal uang", "hapus uang", "hapus catatan uang"):
        return "entry_pick_h"
    if key in ("ubah uang", "ubah catatan uang"):
        return "entry_pick_u"
    if key in ("ubah dompet", "hapus dompet"):
        return "wallet_pick_" + key[0]
    if key.startswith("ganti nama dompet "):
        return "rename_wallet"
    if key.startswith("batal uang"):
        return "cancel"
    if key.startswith("ubah kategori k"):
        return "recategorize"
    if key == "belum dikategorikan":
        return "uncategorized"
    if key.startswith("laporan keuangan"):
        return "report"
    if key.startswith("arus kas"):
        return "cashflow"
    if key.startswith("laba rugi"):
        return "profit_loss"
    if key == "neraca":
        return "balance_sheet"
    debt = debts.command_kind(key)
    if debt is not None:
        return debt
    if re.match(r"(?:masuk|keluar|pindah)\s+(?:rp\.?\s*)?[0-9]", key):
        return "move" if key.startswith("pindah") else "entry"
    return None


def parse_amount(raw):
    """Whole rupiah from 850rb, 1,5jt, 2 juta, Rp2.000.000 or 850000."""
    match = _NUMBER.fullmatch(_SPACES.sub(" ", raw.strip()))
    if not match:
        raise FinanceError(f"jumlah \"{raw.strip()}\" tidak terbaca")
    number, unit = match["num"].rstrip(".,"), (match["unit"] or "").casefold()
    try:
        if unit:
            # 1,5jt / 1.5jt: a decimal; 2.500rb: groups of three.
            if re.fullmatch(r"[0-9]+[.,][0-9]{1,2}", number):
                value = Decimal(number.replace(",", "."))
            elif re.fullmatch(r"[0-9]{1,3}(?:[.,][0-9]{3})*|[0-9]+", number):
                value = Decimal(re.sub(r"[.,]", "", number))
            else:
                raise InvalidOperation
            value *= _SCALE[unit]
        elif re.fullmatch(r"[0-9]{1,3}(?:[.,][0-9]{3})+|[0-9]+", number):
            value = Decimal(re.sub(r"[.,]", "", number))
        else:
            raise InvalidOperation
    except InvalidOperation:
        raise FinanceError(f"jumlah \"{raw.strip()}\" tidak terbaca") from None
    if value != value.to_integral_value() or not 0 < value <= MAX_AMOUNT:
        raise FinanceError(f"jumlah \"{raw.strip()}\" tidak terbaca (rupiah utuh, lebih dari 0)")
    return value


def _take_day(text, today):
    """(text without the day, the day) from \"tgl 05-12-2026\"; today when none."""
    match = _DAY.search(text)
    if not match:
        return text, today
    try:
        day = _date(match["day"])
    except ValueError:
        raise FinanceError(f"tanggal \"{match['day']}\" tidak terbaca, tulis tgl 05-12-2026") from None
    return (text[:match.start()] + " " + text[match.end():]), day


@dataclass(frozen=True)
class Wallet:
    wallet_id: int
    name: str
    kind: str
    opening: Decimal
    opened_on: date
    sales_method: str = None


def _wallet(wallets, name):
    """The wallet a name means: exact, else the only one it starts, else None."""
    key = _key(name)
    if not key:
        return None
    for wallet in wallets:
        if _key(wallet.name) == key:
            return wallet
    found = [wallet for wallet in wallets if _key(wallet.name).startswith(key)]
    if len(found) == 1:
        return found[0]
    found = [wallet for wallet in wallets if all(word in _key(wallet.name).split() for word in key.split())]
    return found[0] if len(found) == 1 else None


def _names(wallets):
    return ", ".join(wallet.name for wallet in wallets) or "(belum ada)"


def _category(categories, note, sides):
    """The longest category named in the note, from the allowed sides; None if none."""
    # Punctuation separates words: "listrik, bayar tagihan" names listrik.
    words = f" {_key(re.sub(r'[^\w/-]+', ' ', note))} "
    found = [c for c in categories if c[2] in sides and c[1].casefold() != OTHER and f" {_key(c[1])} " in words]
    return max(found, key=lambda c: (len(c[1]), c[2] == sides[0]), default=None)


def _month(day):
    start = day.replace(day=1)
    return start, (start.replace(year=start.year + 1, month=1) if start.month == 12
                   else start.replace(month=start.month + 1))


MONTHS = ("Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September",
          "Oktober", "November", "Desember")


def profit_numbers(tx, start, end):
    """The profit and loss of days [start, end), one formula for the laba rugi and the Penasihat keuangan (K5):
    sales and purchases counted once; lain-lain, modal and pokok pinjaman outside the profit."""
    sales = sum((Decimal(total or 0) for _, total, _ in tx.sales_payments_between(start, end)), Decimal(0))
    receipts = Decimal(tx.purchase_total(start, end) or 0)
    products = Decimal(tx.product_purchases_between(start, end) or 0)
    usaha = [(name, kind, Decimal(total)) for name, kind, total in tx.finance_usaha_totals(start, end)]
    expenses = sorted(((name, total) for name, kind, total in usaha
                       if kind == "OUT" and name not in ("bahan baku", "modal", OTHER, debts.PRINCIPAL_CATEGORY)),
                      key=lambda item: (-item[1], item[0]))
    expense_total = sum((total for _, total in expenses), Decimal(0))
    out = lambda wanted: sum((total for name, kind, total in usaha if kind == "OUT" and name == wanted), Decimal(0))
    supplier_gap = max(Decimal(0), out("bahan baku") - receipts)
    gross = sales - receipts - products
    return {"sales": sales, "receipts": receipts, "products": products, "expenses": expenses,
            "expense_total": expense_total, "uncategorized": out(OTHER), "principal": out(debts.PRINCIPAL_CATEGORY),
            "supplier_gap": supplier_gap, "gross": gross, "net": gross - expense_total}


class Finance:
    def __init__(self, transactions, today=None):
        self._transactions = transactions
        self._today = today or (lambda: datetime.now(WIB).date())

    def handle(self, actor, text):
        """Replies for a finance command; None for any other text."""
        kind = command_kind(text)
        if kind is None:
            return None
        if not _private(actor):
            chat = getattr(actor, "chat_id", None)
            return [Reply(chat, DENIED)] if type(chat) is int else []
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None or access[0] not in ("owner", "admin"):
                return [Reply(actor.chat_id, DENIED)]
            if not tx.finance_ready():
                return [Reply(actor.chat_id, NOT_READY)]
            owner = access[0] == "owner"
            wallets = [Wallet(*row) for row in tx.finance_wallets()]
            if not owner:
                wallets = [wallet for wallet in wallets if wallet.kind == "usaha"]
            try:
                if kind == "help":
                    return [Reply(actor.chat_id, HOW)]
                if kind == "wallets":
                    return [Reply(actor.chat_id, self._wallets(tx, wallets, owner))]
                if kind == "categories":
                    return [Reply(actor.chat_id, self._categories(tx, owner))]
                if kind == "recent":
                    return [Reply(actor.chat_id, self._recent(tx, wallets, owner))]
                if kind == "report" and not owner:
                    return [Reply(actor.chat_id, OWNER_ONLY)]
                if kind == "report":
                    return [Reply(actor.chat_id, self._report(tx, text, wallets))]
                if kind == "profit_loss" and not owner:
                    return [Reply(actor.chat_id, OWNER_ONLY)]
                if kind == "profit_loss":
                    return [Reply(actor.chat_id, self._profit_loss(tx, text, wallets))]
                if kind == "balance_sheet" and not owner:
                    return [Reply(actor.chat_id, OWNER_ONLY)]
                if kind == "balance_sheet":
                    from core.app import balance_sheet  # here: it reads products, which reads much more
                    return [Reply(actor.chat_id, balance_sheet.text(balance_sheet.build(tx, self._today())))]
                if kind in DEBT_KINDS:
                    if not owner:
                        return [Reply(actor.chat_id, OWNER_ONLY)]
                    if not tx.debts_ready():
                        return [Reply(actor.chat_id, debts.NOT_READY)]
                    return [Reply(actor.chat_id, self._debt(tx, actor, kind, text, wallets))]
                if kind == "cashflow" and not owner:
                    return [Reply(actor.chat_id, OWNER_ONLY)]
                if kind == "cashflow":
                    return [Reply(actor.chat_id, self._cashflow(tx, text, wallets))]
                if kind in ("new_wallet", "sales_wallet", "new_category") and not owner:
                    return [Reply(actor.chat_id, OWNER_ONLY)]
                if kind == "new_wallet":
                    return [Reply(actor.chat_id, self._new_wallet(tx, actor, text, wallets))]
                if kind == "sales_wallet":
                    return [Reply(actor.chat_id, self._sales_wallet(tx, text, wallets))]
                if kind == "new_category":
                    return [Reply(actor.chat_id, self._new_category(tx, text))]
                if kind == "uncategorized" and not owner:
                    return [Reply(actor.chat_id, OWNER_ONLY)]
                if kind == "uncategorized":
                    return [Reply(actor.chat_id, self._uncategorized(tx))]
                if kind == "recategorize" and not owner:
                    return [Reply(actor.chat_id, OWNER_ONLY)]
                if kind == "recategorize":
                    return [Reply(actor.chat_id, self._recategorize(tx, actor, text))]
                if kind.startswith("entry_pick_"):
                    return [self._pick_entry(tx, actor, wallets, kind[-1])]
                if kind.startswith("wallet_pick_") or kind == "rename_wallet":
                    if not owner:
                        return [Reply(actor.chat_id, OWNER_ONLY)]
                    if kind.startswith("wallet_pick_") and not tx.finance_wallet_changes_ready():
                        return [Reply(actor.chat_id, CHANGES_NOT_READY)]
                    if kind == "rename_wallet":
                        return [Reply(actor.chat_id, self._rename_wallet(tx, actor, text, wallets))]
                    return [self._pick_wallet(actor, wallets, kind[-1])]
                if kind == "cancel":
                    return self._cancel(tx, actor, text, wallets, access)
                if kind == "move":
                    return self._move(tx, actor, text, wallets, access)
                return self._entry(tx, actor, text, wallets, access)
            except (FinanceError, debts.DebtError) as error:
                return [Reply(actor.chat_id, f"Tidak bisa dicatat: {error}.\nKetik keuangan untuk caranya.")]

    # Reading.

    def _wallets(self, tx, wallets, owner):
        if not wallets:
            return ("Belum ada dompet." + (" Buat dulu, mis. \"buat dompet Kas Toko usaha 1,5jt\"."
                                           if owner else " Owner yang membuat dompet.") + "\n\n" + HOW)
        balances = tx.finance_balances()
        lines = ["Saldo dompet:"]
        total = Decimal(0)
        for wallet in wallets:
            balance = Decimal(balances.get(wallet.wallet_id, wallet.opening))
            total += balance
            extra = f" · terima bayar {wallet.sales_method}" if wallet.sales_method else ""
            lines.append(f"- {wallet.name} ({wallet.kind}): {rupiah(balance)}{extra}")
        if len(wallets) > 1:
            lines.append(f"Jumlah: {rupiah(total)}")
        today = self._today()
        start, end = _month(today)
        ids = {wallet.wallet_id for wallet in wallets}
        sums = {}
        for wallet_id, side, entry_kind, amount in tx.finance_totals(start, end):
            if wallet_id in ids:
                sums[(side, entry_kind)] = sums.get((side, entry_kind), Decimal(0)) + Decimal(amount)
        sales = Decimal(0)
        for method, amount in tx.finance_sales_totals(start, end):
            if any(wallet.sales_method == method for wallet in wallets):
                sales += Decimal(amount)
        lines.append(f"\nBulan ini ({MONTHS[start.month - 1]} {start.year}):")
        lines.append(f"- Usaha masuk {rupiah(sums.get(('usaha', 'IN'), 0) + sales)}"
                     + (f" (pembayaran pesanan {rupiah(sales)})" if sales else "")
                     + f", keluar {rupiah(sums.get(('usaha', 'OUT'), 0))}")
        missing = [method for method in METHODS if not any(w.sales_method == method for w in wallets)]
        if owner and missing:
            lines.append("\nPembayaran pesanan " + " dan ".join(missing) + " belum masuk dompet mana pun: "
                         + " / ".join(f"dompet {method} <nama>" for method in missing) + ".")
        lines.append("Catatan terakhir: catatan uang. Cara mencatat: keuangan.")
        return "\n".join(lines)

    @staticmethod
    def _categories(tx, owner):
        rows = tx.finance_categories()
        lines = ["Kategori (ditulis di keterangan, mis. \"keluar 850rb listrik dari Kas Toko\"):"]
        lines.append("- Usaha: " + ", ".join(name for _, name, _side in rows))
        if owner:
            lines.append("Tambah: tambah kategori usaha <nama>.")
        return "\n".join(lines)

    @staticmethod
    def _recent(tx, wallets, owner):
        ids = [wallet.wallet_id for wallet in wallets]
        names = {wallet.wallet_id: wallet.name for wallet in wallets}
        rows = tx.finance_entries(ids, RECENT)
        if not rows:
            return "Belum ada catatan uang. Ketik keuangan untuk caranya."
        lines = [f"Catatan uang terakhir ({len(rows)}):"]
        for number, entry_kind, amount, day, wallet_id, to_wallet_id, _side, category, note in rows:
            where = names.get(wallet_id, "?")
            if entry_kind == "TRANSFER":
                what = f"pindah {rupiah(amount)} {where} → {names.get(to_wallet_id, '?')}"
            else:
                what = f"{'masuk' if entry_kind == 'IN' else 'keluar'} {rupiah(amount)} · {category} · {where}"
            lines.append(f"K-{number} · {day:%d-%m} · {what}" + (f" · {note}" if note else ""))
        lines.append("Salah catat: batal uang K-<nomor>, lalu ketik ulang.")
        return "\n".join(lines)

    # Owner settings.

    def _new_wallet(self, tx, actor, text, wallets):
        rest, day = _take_day(_SPACES.sub(" ", text.strip()), self._today())
        match = _NEW_WALLET.fullmatch(_SPACES.sub(" ", rest.strip()))
        if not match:
            raise FinanceError("tulis buat dompet <nama> <usaha|campuran> <saldo awal>, "
                               "mis. \"buat dompet Kas Toko usaha 1,5jt\"")
        name, kind = match["name"].strip(), match["kind"].casefold()
        if len(name) > NAME_LIMIT:
            raise FinanceError(f"nama dompet paling panjang {NAME_LIMIT} huruf")
        if any(_key(wallet.name) == _key(name) for wallet in wallets):
            raise FinanceError(f"dompet {name} sudah ada")
        if len(wallets) >= MAX_WALLETS:
            raise FinanceError(f"paling banyak {MAX_WALLETS} dompet")
        zero = not match["amount"] or re.fullmatch(r"(?:rp\.?\s*)?0+", match["amount"].strip(), re.IGNORECASE)
        opening = Decimal(0) if zero else parse_amount(match["amount"])
        tx.add_finance_wallet(name, kind, opening, day, operator_reference(actor.user_id))
        return (f"✅ Dompet {name} ({kind}) dibuat, saldo awal {rupiah(opening)} per {day:%d-%m-%Y}.\n"
                + ("Hanya Owner yang melihat dompet ini.\n" if kind != "usaha" else
                   "Admin ikut melihat dan mencatat di dompet ini.\n")
                + "Ketik dompet untuk melihat saldo.")

    @staticmethod
    def _sales_wallet(tx, text, wallets):
        match = _SALES_WALLET.fullmatch(_SPACES.sub(" ", text.strip()))
        method = match["method"].casefold()
        wallet = _wallet(wallets, match["name"])
        if wallet is None:
            raise FinanceError(f"dompet \"{match['name'].strip()}\" tidak ada; dompet: {_names(wallets)}")
        tx.set_finance_sales_wallet(method, wallet.wallet_id)
        warn = ""
        return (f"✅ Pembayaran pesanan {method} masuk ke dompet {wallet.name}, mulai {wallet.opened_on:%d-%m-%Y} "
                "(hari dompet dibuat). Tidak perlu dicatat lagi dengan masuk." + warn)

    @staticmethod
    def _new_category(tx, text):
        match = _NEW_CATEGORY.fullmatch(_SPACES.sub(" ", text.strip()))
        if not match:
            raise FinanceError("tulis tambah kategori usaha <nama>")
        side, name = match["side"].casefold(), _SPACES.sub(" ", match["name"].strip()).casefold()
        if len(name) > NAME_LIMIT:
            raise FinanceError(f"nama kategori paling panjang {NAME_LIMIT} huruf")
        rows = tx.finance_categories()
        if any(row[1].casefold() == name and row[2] == side for row in rows):
            raise FinanceError(f"kategori {name} ({side}) sudah ada")
        if len(rows) >= MAX_CATEGORIES:
            raise FinanceError(f"paling banyak {MAX_CATEGORIES} kategori")
        tx.add_finance_category(name, side)
        return f"✅ Kategori {name} ({side}) ditambahkan. Tulis kata itu di keterangan agar terbaca."

    def _report(self, tx, text, wallets):
        """Yearly profit estimate: sales, purchases and expenses, each counted once. Bank rows are only a
        comparison, because transfers from customers and to suppliers are already in sales and purchases."""
        match = _YEAR.search(_key(text))
        year = int(match["year"]) if match else self._today().year
        start, end = date(year, 1, 1), date(year + 1, 1, 1)
        sales = sum((Decimal(total or 0) for _, total, _ in tx.sales_payments_between(start, end)), Decimal(0))
        receipts = Decimal(tx.purchase_total(start, end) or 0)
        products = Decimal(tx.product_purchases_between(start, end) or 0)
        expenses = Decimal(tx.finance_expenses_between(start, end) or 0)
        uncategorized = Decimal(tx.finance_uncategorized_between(start, end) or 0)
        usaha = {(name, kind): Decimal(total) for name, kind, total in tx.finance_usaha_totals(start, end)}
        supplier_gap = max(Decimal(0), usaha.get(("bahan baku", "OUT"), Decimal(0)) - receipts)
        bank = {w.wallet_id for w in wallets if w.kind == "campuran"}
        totals = tx.finance_totals(start, end)
        bank_in = sum((Decimal(total) for wallet_id, _, kind, total in totals
                       if wallet_id in bank and kind == "IN"), Decimal(0))
        bank_out = sum((Decimal(total) for wallet_id, _, kind, total in totals
                        if wallet_id in bank and kind == "OUT"), Decimal(0))
        profit = sales - receipts - products - expenses
        return (f"Laporan usaha {year} (per tahun, perkiraan laba)\n"
                f"Penjualan (pembayaran pesanan): {rupiah(sales)}\n"
                f"Pembelian bahan (barang masuk): {rupiah(receipts)}\n"
                f"Pembelian produk jadi: {rupiah(products)}\n"
                f"Biaya usaha (tanpa bahan baku, modal, dan lain-lain): {rupiah(expenses)}\n"
                f"Laba perkiraan: {rupiah(profit)}\n"
                f"Belum dikategorikan (lain-lain, tercatat, tidak masuk laba): {rupiah(uncategorized)}\n"
                f"Transfer ke supplier tanpa barang masuk (perkiraan, perlu dicek, tidak masuk laba): "
                f"{rupiah(supplier_gap)}\n"
                f"Pembanding mutasi bank (tidak dihitung ke laba): masuk {rupiah(bank_in)}, "
                f"keluar {rupiah(bank_out)}.\n"
                "Transfer pelanggan dan supplier di mutasi bank tidak dihitung lagi, karena sudah ada di "
                "penjualan dan pembelian. Modal dan pindah dompet bukan laba.")

    def _cashflow(self, tx, text, wallets):
        """Yearly cash flow of the business: money that really came in and went out, per year. Capital and
        uncategorized entries are shown apart and are not part of the business net. Pindah dompet is not in
        it, because it never leaves the business."""
        match = _CASH_YEAR.search(_key(text))
        year = int(match["year"]) if match else self._today().year
        start, end = date(year, 1, 1), date(year + 1, 1, 1)
        sales = sum((Decimal(total or 0) for _, total, _ in tx.sales_payments_between(start, end)), Decimal(0))
        receipts = Decimal(tx.purchase_total(start, end) or 0)
        products = Decimal(tx.product_purchases_between(start, end) or 0)
        expenses = Decimal(tx.finance_expenses_between(start, end) or 0)
        uncategorized_out = Decimal(tx.finance_uncategorized_between(start, end) or 0)
        usaha = {(name, kind): Decimal(total) for name, kind, total in tx.finance_usaha_totals(start, end)}
        other_in = sum((total for (name, kind), total in usaha.items()
                        if kind == "IN" and name not in ("penjualan", "modal", OTHER)), Decimal(0))
        uncategorized_in = usaha.get((OTHER, "IN"), Decimal(0))
        capital_in = usaha.get(("modal", "IN"), Decimal(0))
        capital_out = usaha.get(("modal", "OUT"), Decimal(0))
        principal = usaha.get((debts.PRINCIPAL_CATEGORY, "OUT"), Decimal(0))
        supplier_gap = max(Decimal(0), usaha.get(("bahan baku", "OUT"), Decimal(0)) - receipts)
        net = sales + other_in - receipts - products - expenses - supplier_gap
        bank = {w.wallet_id for w in wallets if w.kind == "campuran"}
        bank_in = bank_out = Decimal(0)
        for wallet_id, _, kind, total in tx.finance_totals(start, end):
            if wallet_id in bank and kind == "IN":
                bank_in += Decimal(total)
            if wallet_id in bank and kind == "OUT":
                bank_out += Decimal(total)
        return (f"Arus kas usaha {year} (per tahun)\n"
                f"Masuk dari penjualan (pembayaran pesanan): {rupiah(sales)}\n"
                f"Masuk lain usaha: {rupiah(other_in)}\n"
                f"Keluar untuk pembelian bahan (barang masuk): {rupiah(receipts)}\n"
                f"Keluar untuk pembelian produk jadi: {rupiah(products)}\n"
                f"Keluar untuk biaya usaha: {rupiah(expenses)}\n"
                f"Arus kas usaha bersih (sudah termasuk transfer supplier yang perlu dicek): {rupiah(net)}\n"
                f"Modal masuk {rupiah(capital_in)}, modal keluar {rupiah(capital_out)} (bukan laba).\n"
                f"Keluar untuk pokok pinjaman: {rupiah(principal)} (mengurangi utang, bukan biaya; bunganya "
                "ada di biaya usaha).\n"
                f"Transfer ke supplier tanpa barang masuk (perkiraan, perlu dicek): {rupiah(supplier_gap)}\n"
                f"Belum dikategorikan: masuk {rupiah(uncategorized_in)}, keluar {rupiah(uncategorized_out)} "
                "(tercatat, tidak masuk arus kas usaha).\n"
                f"Pembanding mutasi bank: masuk {rupiah(bank_in)}, keluar {rupiah(bank_out)} "
                "(tidak dihitung ke arus kas).")

    def _profit_loss(self, tx, text, wallets):
        """Yearly profit and loss with each expense category. Same rules as the profit estimate: sales and
        purchases counted once, lain-lain and modal outside the profit."""
        match = _PL_YEAR.search(_key(text))
        year = int(match["year"]) if match else self._today().year
        numbers = profit_numbers(tx, date(year, 1, 1), date(year + 1, 1, 1))
        sales, receipts, products = numbers["sales"], numbers["receipts"], numbers["products"]
        expenses, expense_total = numbers["expenses"], numbers["expense_total"]
        uncategorized, principal = numbers["uncategorized"], numbers["principal"]
        supplier_gap, gross, net = numbers["supplier_gap"], numbers["gross"], numbers["net"]
        lines = [f"Laba rugi usaha {year} (per tahun)",
                 f"Pendapatan penjualan (pembayaran pesanan): {rupiah(sales)}",
                 "Harga pokok:",
                 f"  Bahan baku (barang masuk): {rupiah(receipts)}",
                 f"  Produk jadi: {rupiah(products)}",
                 f"Laba kotor: {rupiah(gross)}",
                 "Biaya usaha:"]
        lines += [f"  {name}: {rupiah(total)}" for name, total in expenses] or ["  (belum ada)"]
        lines += [f"Jumlah biaya usaha: {rupiah(expense_total)}",
                  f"Laba bersih perkiraan: {rupiah(net)}",
                  f"Di luar laba: belum dikategorikan {rupiah(uncategorized)}; transfer ke supplier tanpa "
                  f"barang masuk (perkiraan) {rupiah(supplier_gap)}; modal, pindah dompet, dan pokok pinjaman "
                  f"yang dibayar ({rupiah(principal)}) bukan laba."]
        return "\n".join(lines)

    # Recording.

    def _entry(self, tx, actor, text, wallets, access):
        owner = access[0] == "owner"
        rest, day = _take_day(_SPACES.sub(" ", text.strip()), self._today())
        match = _ENTRY.fullmatch(_SPACES.sub(" ", rest.strip()))
        if not match:
            raise FinanceError("tulis keluar 850rb listrik dari Kas Toko")
        verb, amount = match["verb"].casefold(), parse_amount(match["amount"])
        note = match["rest"].strip()
        word = " dari " if verb == "keluar" else " ke "
        wallet = None
        cut = f" {note}".casefold().rfind(word)
        if cut >= 0:
            named = f" {note}"[cut + len(word):]
            wallet = _wallet(wallets, named)
            if wallet is not None:
                note = f" {note}"[:cut].strip()
            elif wallets:
                # A wallet named but not found is never put on another one.
                raise FinanceError(f"dompet \"{named.strip()}\" tidak ada; dompet: {_names(wallets)}. "
                                   f"Bila itu keterangan, tulis dompetnya di akhir: {word.strip()} <dompet>")
        if wallet is None:
            if not wallets:
                raise FinanceError("belum ada dompet" + ("; buat dulu: buat dompet <nama> usaha <saldo awal>"
                                                         if owner else "; Owner yang membuat dompet"))
            if len(wallets) > 1:
                raise FinanceError(f"tulis dompetnya di akhir: {word.strip()} <dompet>; dompet: {_names(wallets)}")
            wallet = wallets[0]
        warnings = []
        if len(note) > NOTE_LIMIT:
            note, _ = note[:NOTE_LIMIT].rstrip(), warnings.append(f"Keterangan dipotong {NOTE_LIMIT} huruf.")
        side = "usaha"
        categories = tx.finance_categories()
        category = _category(categories, note, (side,))
        if category is None:
            category = next(c for c in categories if c[1].casefold() == OTHER)
            warnings.append("Kategori tidak dikenali: dicatat usaha lain-lain. Ketik kategori untuk daftarnya.")
        if verb == "masuk" and category[1].casefold() == "penjualan" and wallet.sales_method:
            warnings.append("Pembayaran pesanan sudah masuk sendiri ke dompet ini dari catat bayar; "
                            "jangan dicatat dua kali.")
        if day < wallet.opened_on:
            warnings.append(f"Tanggal sebelum dompet dibuka ({wallet.opened_on:%d-%m-%Y}); tetap ikut saldo.")
        if day > self._today():
            warnings.append("Tanggalnya di masa depan; periksa lagi.")
        kind = "IN" if verb == "masuk" else "OUT"
        number = tx.add_finance_entry(kind, amount, day, wallet.wallet_id, None, category[0], note or None,
                                      operator_reference(actor.user_id))
        balance = Decimal(tx.finance_balances().get(wallet.wallet_id, 0))
        if balance < 0:
            warnings.append("Saldo dompet jadi minus: periksa saldo awal atau catatan yang terlewat.")
        title = "Uang masuk" if kind == "IN" else "Uang keluar"
        body = (f"{title} {rupiah(amount)} · {category[1]} ({category[2]}) · {wallet.name} · {day:%d-%m-%Y}"
                + (f"\nKeterangan: {note}" if note else ""))
        reply = (f"✅ K-{number} tercatat: {body}\nSaldo {wallet.name}: {rupiah(balance)}"
                 + "".join(f"\n⚠️ {warning}" for warning in warnings)
                 + f"\nSalah catat: batal uang K-{number}.")
        return self._with_notice(actor, access, reply, f"K-{number} {body}")

    def _move(self, tx, actor, text, wallets, access):
        rest, day = _take_day(_SPACES.sub(" ", text.strip()), self._today())
        match = _MOVE.fullmatch(_SPACES.sub(" ", rest.strip()))
        if not match:
            raise FinanceError("tulis pindah 5jt dari Bank ke Kas Toko")
        amount = parse_amount(match["amount"])
        source, target = _wallet(wallets, match["from"]), _wallet(wallets, match["to"])
        for wallet, raw in ((source, match["from"]), (target, match["to"])):
            if wallet is None:
                raise FinanceError(f"dompet \"{raw.strip()}\" tidak ada; dompet: {_names(wallets)}")
        if source.wallet_id == target.wallet_id:
            raise FinanceError("dompet asal dan tujuan sama")
        number = tx.add_finance_entry("TRANSFER", amount, day, source.wallet_id, target.wallet_id, None, None,
                                      operator_reference(actor.user_id))
        balances = tx.finance_balances()
        body = f"Pindah {rupiah(amount)} dari {source.name} ke {target.name} · {day:%d-%m-%Y}"
        warnings = []
        if Decimal(balances.get(source.wallet_id, 0)) < 0:
            warnings.append(f"Saldo {source.name} jadi minus: periksa saldo awal atau catatan yang terlewat.")
        reply = (f"✅ K-{number} tercatat: {body}\n"
                 f"Saldo {source.name}: {rupiah(balances.get(source.wallet_id, 0))}, "
                 f"{target.name}: {rupiah(balances.get(target.wallet_id, 0))}"
                 + "".join(f"\n⚠️ {warning}" for warning in warnings)
                 + f"\nSalah catat: batal uang K-{number}.")
        return self._with_notice(actor, access, reply, f"K-{number} {body}")

    def _cancel(self, tx, actor, text, wallets, access):
        match = _CANCEL.fullmatch(_SPACES.sub(" ", text.strip()))
        if not match:
            raise FinanceError("tulis batal uang K-12 (nomornya ada di catatan uang)")
        number = int(match["number"])
        entry = tx.finance_entry(number)
        ids = {wallet.wallet_id for wallet in wallets}
        if (entry is None or entry["wallet_id"] not in ids
                or (entry["to_wallet_id"] is not None and entry["to_wallet_id"] not in ids)):
            raise FinanceError(f"catatan K-{number} tidak ada")
        if entry["cancelled"]:
            raise FinanceError(f"K-{number} sudah dibatalkan")
        debt_entry = tx.debt_entry_of(number)
        if debt_entry is not None:
            raise FinanceError(f"K-{number} adalah pembayaran utang U-{debt_entry}; batalkan dengan: "
                               f"batal utang U-{debt_entry}")
        tx.cancel_finance_entry(entry["entry_id"], operator_reference(actor.user_id))
        body = f"K-{number} ({rupiah(entry['amount'])}, {entry['entry_date']:%d-%m-%Y}) dibatalkan"
        return self._with_notice(actor, access, f"✅ {body}. Saldo sudah dihitung ulang; ketik ulang bila perlu.",
                                 body)

    # Utang (rencana K6, Owner only).

    def _debt(self, tx, actor, kind, text, wallets):
        today = self._today()
        found = debts.states(tx.debts(), tx.debt_entries())
        if kind == "debts":
            return debts.list_text(found, today)
        reference = operator_reference(actor.user_id)
        if kind == "new_loan":
            return self._new_loan(tx, text, found, today, reference)
        if kind == "new_debt":
            return self._new_debt(tx, text, found, today, reference)
        if kind == "cancel_debt":
            return self._cancel_debt(tx, text, found, reference)
        return self._pay_debt(tx, text, found, wallets, today, reference)

    @staticmethod
    def _same(found, name):
        return next((state for state in found if _key(state.name) == _key(name)), None)

    def _new_loan(self, tx, text, found, today, reference):
        name, principal, installment, count, day = debts.parse_loan(text)
        if self._same(found, name) is not None:
            raise debts.DebtError(f"utang \"{name}\" sudah ada; ketik utang untuk melihatnya")
        debt_id = tx.add_debt(name, debts.LOAN, principal, installment, count, day, None, today, reference)
        state = debts.states([{"debt_id": debt_id, "name": name, "kind": debts.LOAN, "principal": principal,
                               "installment": installment, "installments": count, "due_day": day,
                               "due_date": None, "started_on": today}], [])[0]
        first, interest, _ = debts.split(state)
        warnings = []
        if installment * count < principal:
            warnings.append("Angsuran x sisa kali lebih kecil dari sisa pokok: periksa lagi angkanya.")
        if installment > principal:
            warnings.append("Angsuran lebih besar dari sisa pokok: periksa lagi angkanya.")
        return (f"✅ Pinjaman {name} tercatat: sisa pokok {rupiah(principal)}, angsuran {rupiah(installment)} "
                f"tiap tanggal {day}, sisa {count} kali.\n"
                f"Angsuran berikutnya (perkiraan): pokok {rupiah(first)}, bunga {rupiah(interest)}.\n"
                f"Setiap bulan ketik: bayar angsuran {name} dari <dompet>. Pengingat muncul di Kerja hari ini."
                + "".join(f"\n⚠️ {warning}" for warning in warnings)
                + f"\nSalah catat: batal utang {name}.")

    def _new_debt(self, tx, text, found, today, reference):
        name, amount, due = debts.parse_debt(text)
        warnings = []
        if due is not None and due < today:
            warnings.append("Jatuh temponya sudah lewat; periksa lagi.")
        if not any(_key(row[1]) == _key(name) for row in tx.suppliers()):
            warnings.append(f"\"{name}\" belum ada di daftar supplier; tetap dicatat. Ketik supplier untuk "
                            "daftarnya.")
        state = self._same(found, name)
        if state is not None and state.loan:
            raise debts.DebtError(f"\"{state.name}\" adalah pinjaman; untuk supplier pakai nama lain")
        if state is not None:
            number = tx.add_debt_entry(state.debt["debt_id"], "tambah", today, amount, amount, Decimal(0), False,
                                       None, None, None, due, reference)
            return (f"✅ U-{number} tercatat: utang {state.name} bertambah {rupiah(amount)}"
                    + (f", jatuh tempo {due:%d-%m-%Y}" if due else "") + "."
                    f"\nSisa utang {state.name}: {rupiah(state.remaining + amount)}"
                    + "".join(f"\n⚠️ {warning}" for warning in warnings)
                    + f"\nSalah catat: batal utang U-{number}.")
        tx.add_debt(name, debts.SUPPLIER, amount, None, None, None, due, today, reference)
        if due is None:
            warnings.append("Tanpa jatuh tempo, utang ini tidak muncul di pengingat. Tambahkan \"jatuh tempo "
                            "15-01-2027\" bila ada.")
        return (f"✅ Utang {name} tercatat: {rupiah(amount)}" + (f", jatuh tempo {due:%d-%m-%Y}" if due else "")
                + ".\nBayarnya: bayar utang " + name + " <jumlah|lunas> dari <dompet>."
                + "".join(f"\n⚠️ {warning}" for warning in warnings)
                + f"\nSalah catat: batal utang {name}.")

    def _pay_debt(self, tx, text, found, wallets, today, reference):
        rest, day = _take_day(_SPACES.sub(" ", text.strip()), today)
        what, name, amount, wallet_name = debts.parse_pay(rest)
        live = [state for state in found if not state.settled]
        state = debts.find(found, name)
        if state is None:
            raise debts.DebtError(f"utang \"{name}\" tidak ada; utang: "
                                  + (", ".join(state.name for state in live) or "(belum ada)"))
        if state.settled:
            raise debts.DebtError(f"utang {state.name} sudah lunas")
        if what == "angsuran" and not state.loan:
            raise debts.DebtError(f"{state.name} adalah utang supplier; tulis bayar utang {state.name} <jumlah> "
                                  "dari <dompet>")
        if wallet_name is not None:
            wallet = _wallet(wallets, wallet_name)
            if wallet is None:
                raise debts.DebtError(f"dompet \"{wallet_name.strip()}\" tidak ada; dompet: {_names(wallets)}")
        elif len(wallets) == 1:
            wallet = wallets[0]
        else:
            raise debts.DebtError(f"tulis dompetnya di akhir: dari <dompet>; dompet: {_names(wallets)}")
        warnings = []
        regular = False
        if amount == "lunas":
            amount = state.remaining
        if state.loan:
            installment = Decimal(state.debt["installment"])
            if amount is None or amount == installment:
                principal, interest, warnings = debts.split(state)
                amount, regular = principal + interest, True
                if debts.paid_this_month(state, day):
                    warnings.append("Angsuran bulan ini sudah tercatat sebelumnya. Bila ini angsuran bulan lain, "
                                    "abaikan; bila dobel: batal utang U-<nomor>.")
            elif amount > state.remaining:
                raise debts.DebtError(f"jumlahnya lebih dari sisa pokok {state.name} ({rupiah(state.remaining)}); "
                                      "angsuran biasa cukup: bayar angsuran " + state.name + " dari <dompet>")
            else:
                principal, interest = amount, Decimal(0)
        else:
            if amount is None:
                raise debts.DebtError(f"tulis jumlahnya, mis. bayar utang {state.name} 10jt dari {wallet.name}, "
                                      "atau lunas")
            if amount > state.remaining:
                raise debts.DebtError(f"jumlahnya lebih dari sisa utang {state.name} ({rupiah(state.remaining)})")
            principal, interest = amount, Decimal(0)
        if day > today:
            warnings.append("Tanggalnya di masa depan; periksa lagi.")
        categories = {row[1].casefold(): row[0] for row in tx.finance_categories()}
        wanted = ((debts.PRINCIPAL_CATEGORY, debts.INTEREST_CATEGORY) if state.loan else (debts.SUPPLIER_CATEGORY,))
        missing = [name for name in wanted if name not in categories]
        if missing:
            raise debts.DebtError("kategori " + ", ".join(missing) + " belum ada (migrasi 0037)")
        if state.loan:
            principal_entry = (tx.add_finance_entry("OUT", principal, day, wallet.wallet_id, None,
                                                    categories[debts.PRINCIPAL_CATEGORY],
                                                    f"angsuran {state.name}", reference) if principal else None)
            interest_entry = (tx.add_finance_entry("OUT", interest, day, wallet.wallet_id, None,
                                                   categories[debts.INTEREST_CATEGORY],
                                                   f"bunga angsuran {state.name} (perkiraan)", reference)
                              if interest else None)
        else:
            principal_entry = tx.add_finance_entry("OUT", principal, day, wallet.wallet_id, None,
                                                   categories[debts.SUPPLIER_CATEGORY], f"bayar utang {state.name}",
                                                   reference)
            interest_entry = None
        number = tx.add_debt_entry(state.debt["debt_id"], "bayar", day, amount, principal, interest, regular,
                                   wallet.wallet_id, principal_entry, interest_entry, None, reference)
        balance = Decimal(tx.finance_balances().get(wallet.wallet_id, 0))
        if balance < 0:
            warnings.append("Saldo dompet jadi minus: periksa saldo awal atau catatan yang terlewat.")
        left = state.remaining - principal
        money = ", ".join(f"K-{entry}" for entry in (principal_entry, interest_entry) if entry)
        if state.loan:
            body = (f"bayar angsuran {state.name} {rupiah(amount)} dari {wallet.name} · {day:%d-%m-%Y}\n"
                    f"Pokok {rupiah(principal)} (mengurangi utang)"
                    + (f", bunga {rupiah(interest)} (biaya usaha, perkiraan)" if interest else "") + ".\n"
                    + ("Lunas! 🎉" if left <= 0 else
                       f"Sisa pokok {rupiah(left)}, sisa {state.left - (1 if regular else 0)} kali."))
        else:
            body = (f"bayar utang {state.name} {rupiah(amount)} dari {wallet.name} · {day:%d-%m-%Y}\n"
                    + ("Lunas! 🎉" if left <= 0 else f"Sisa utang {rupiah(left)}."))
        return (f"✅ U-{number} tercatat: {body}\nCatatan uang: {money}. Saldo {wallet.name}: {rupiah(balance)}"
                + "".join(f"\n⚠️ {warning}" for warning in warnings)
                + f"\nSalah catat: batal utang U-{number}.")

    def _cancel_debt(self, tx, text, found, reference):
        what, target = debts.cancel_target(text)
        if what == "entry":
            entry = tx.debt_entry(target)
            if entry is None:
                raise debts.DebtError(f"catatan U-{target} tidak ada")
            if entry["cancelled"]:
                raise debts.DebtError(f"U-{target} sudah dibatalkan")
            for number in (entry["principal_entry"], entry["interest_entry"]):
                money = tx.finance_entry(number) if number else None
                if money is not None and not money["cancelled"]:
                    tx.cancel_finance_entry(money["entry_id"], reference)
            tx.cancel_debt_entry(target, reference)
            return (f"✅ U-{target} ({entry['name']}, {rupiah(entry['amount'])}, {entry['entry_date']:%d-%m-%Y}) "
                    "dibatalkan" + (", catatan uangnya ikut dibatalkan" if entry["principal_entry"] else "")
                    + ". Ketik ulang bila perlu.")
        state = debts.find(found, target)
        if state is None:
            raise debts.DebtError(f"utang \"{target}\" tidak ada")
        if state.entries:
            numbers = ", ".join(f"U-{entry['entry_id']}" for entry in state.entries)
            raise debts.DebtError(f"{state.name} sudah punya catatan ({numbers}); batalkan catatannya dulu: "
                                  "batal utang U-<nomor>")
        tx.cancel_debt(state.debt["debt_id"], reference)
        return f"✅ Utang {state.name} dihapus (dibatalkan). Ketik ulang bila perlu."

    # Menu buttons (M1b-4).

    @staticmethod
    def _entry_label(entry_row, names):
        number, entry_kind, amount, day, wallet_id, to_wallet_id, _side, category, note = entry_row
        if entry_kind == "TRANSFER":
            what = f"pindah {rupiah(amount)} → {names.get(to_wallet_id, '?')}"
        else:
            what = f"{'masuk' if entry_kind == 'IN' else 'keluar'} {rupiah(amount)} · {category}"
        return f"K-{number} · {day:%d-%m} · {what}"

    def _pick_entry(self, tx, actor, wallets, action):
        names = {wallet.wallet_id: wallet.name for wallet in wallets}
        rows = tx.finance_entries(list(names), RECENT)
        verb = "dibatalkan" if action == "h" else "diubah"
        if not rows:
            return Reply(actor.chat_id, f"Belum ada catatan uang yang bisa {verb}.")
        text = f"Pilih catatan uang yang mau {verb} (terbaru di atas)."
        if action == "u":
            text += (" Catatan ketikan dibatalkan lalu bot mengirim kalimatnya untuk diketik ulang; catatan impor "
                     "bank cukup diganti kategorinya.")
        buttons = tuple(((self._entry_label(row, names)[:60], f"fe:{action}:{row[0]}"),) for row in rows)
        return Reply(actor.chat_id, text, buttons)

    @staticmethod
    def _pick_wallet(actor, wallets, action):
        if not wallets:
            return Reply(actor.chat_id, "Belum ada dompet.")
        text = ("Pilih dompet yang mau diganti namanya." if action == "u" else
                "Pilih dompet yang mau dihapus. Hanya dompet yang saldonya 0 dan tidak menerima pembayaran "
                "pesanan; catatan lamanya tetap tersimpan.")
        buttons = tuple(((wallet.name, f"fw:{action}:{wallet.wallet_id}"),) for wallet in wallets)
        return Reply(actor.chat_id, text, buttons)

    def _rename_wallet(self, tx, actor, text, wallets):
        if not tx.finance_wallet_changes_ready():
            return CHANGES_NOT_READY
        match = _RENAME_WALLET.fullmatch(_SPACES.sub(" ", text.strip()))
        if not match:
            raise FinanceError("tulis ganti nama dompet <nama lama> menjadi <nama baru>")
        wallet = next((w for w in wallets if _key(w.name) == _key(match["old"])), None)
        if wallet is None:
            raise FinanceError(f"dompet \"{match['old'].strip()}\" tidak ada; dompet: {_names(wallets)}")
        new = match["new"].strip()
        if len(new) > NAME_LIMIT:
            raise FinanceError(f"nama dompet paling banyak {NAME_LIMIT} huruf")
        if _key(new) == _key(wallet.name):
            return "Nama barunya sama; tidak ada yang diubah."
        if any(_key(row[1]) == _key(new) for row in tx.finance_wallets(include_closed=True)):
            raise FinanceError(f"sudah ada dompet bernama {new} (juga yang sudah dihapus); pilih nama lain")
        if not tx.rename_finance_wallet(wallet.wallet_id, new, operator_reference(actor.user_id)):
            return STALE
        return f"✅ Dompet {wallet.name} sekarang bernama {new}. Catatan lamanya ikut nama baru."

    def press(self, actor, data):
        """Replies for a 💰 Keuangan menu button; None if the data is not ours."""
        if type(data) is not str or (data != KEEP and not any(p.fullmatch(data) for p in BUTTONS)):
            return None
        if not _private(actor):
            chat = getattr(actor, "chat_id", None)
            return [Reply(chat, DENIED)] if type(chat) is int else []
        if data == KEEP:
            return [Reply(actor.chat_id, "Tidak ada yang diubah.")]
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None or access[0] not in ("owner", "admin"):
                return [Reply(actor.chat_id, DENIED)]
            if not tx.finance_ready():
                return [Reply(actor.chat_id, NOT_READY)]
            owner = access[0] == "owner"
            wallets = [Wallet(*row) for row in tx.finance_wallets()]
            if not owner:
                wallets = [wallet for wallet in wallets if wallet.kind == "usaha"]
            try:
                wallet_pick, wallet_confirm = WALLET_PICK.fullmatch(data), WALLET_CONFIRM.fullmatch(data)
                if wallet_pick or wallet_confirm:
                    if not owner:
                        return [Reply(actor.chat_id, OWNER_ONLY)]
                    if wallet_pick and wallet_pick[1] == "u":
                        wallet = next((w for w in wallets if w.wallet_id == int(wallet_pick[2])), None)
                        if wallet is None:
                            return [Reply(actor.chat_id, STALE)]
                        return [Reply(actor.chat_id, "Salin perintah berikut, ganti nama di belakang \"menjadi\", "
                                                     "lalu kirim."),
                                Reply(actor.chat_id, f"ganti nama dompet {wallet.name} menjadi {wallet.name}")]
                    return self._close_wallet(tx, actor, wallets, int((wallet_pick or wallet_confirm)[
                        2 if wallet_pick else 1]), wallet_confirm is not None)
                category = ENTRY_CATEGORY.fullmatch(data)
                if category:
                    if not owner:
                        return [Reply(actor.chat_id, OWNER_ONLY)]
                    name = next((row[1] for row in tx.finance_categories() if row[0] == int(category[2])), None)
                    if name is None:
                        return [Reply(actor.chat_id, STALE)]
                    command = f"ubah kategori K-{category[1]} {name}"
                    return [Reply(actor.chat_id, self._recategorize(tx, actor, command))]
                match = ENTRY_PICK.fullmatch(data) or ENTRY_CONFIRM.fullmatch(data)
                return self._entry_button(tx, actor, access, wallets, match[1], int(match[2]),
                                          ENTRY_CONFIRM.fullmatch(data) is not None)
            except FinanceError as error:
                return [Reply(actor.chat_id, f"Tidak bisa: {error}.")]

    def _entry_button(self, tx, actor, access, wallets, action, number, confirmed):
        entry = tx.finance_entry(number)
        names = {wallet.wallet_id: wallet.name for wallet in wallets}
        if (entry is None or entry["cancelled"] or entry["wallet_id"] not in names
                or (entry["to_wallet_id"] is not None and entry["to_wallet_id"] not in names)):
            return [Reply(actor.chat_id, STALE)]
        amount, day = entry["amount"], entry["entry_date"]
        if entry["kind"] == "TRANSFER":
            shown = f"K-{number} · {day:%d-%m-%Y} · pindah {rupiah(amount)} dari {names[entry['wallet_id']]} ke " \
                    f"{names[entry['to_wallet_id']]}"
        else:
            shown = (f"K-{number} · {day:%d-%m-%Y} · {'masuk' if entry['kind'] == 'IN' else 'keluar'} "
                     f"{rupiah(amount)} · {entry['category']} · {names[entry['wallet_id']]}"
                     + (f" · {entry['note']}" if entry["note"] else ""))
        if action == "u" and entry["source"] == "import" and entry["to_wallet_id"] is None:
            if access[0] != "owner":
                return [Reply(actor.chat_id, OWNER_ONLY)]
            rows = [row for row in tx.finance_categories() if row[1] != entry["category"]][:CATEGORY_BUTTONS]
            buttons = tuple(((name, f"fek:{number}:{category_id}"),) for category_id, name, _ in rows)
            return [Reply(actor.chat_id, f"{shown}\nCatatan impor bank: pilih kategori yang benar. Jumlah dan "
                                         "tanggal tetap.", buttons)]
        if not confirmed:
            head = ("🗑️ Batalkan catatan ini?" if action == "h" else
                    "✏️ Ubah catatan ini? Catatan lama dibatalkan, lalu bot mengirim kalimatnya untuk diketik "
                    "ulang.")
            yes = "🗑️ Ya, batalkan" if action == "h" else "✏️ Ya, ubah"
            return [Reply(actor.chat_id, f"{head}\n{shown}", ((yes, f"fec:{action}:{number}"), ("❌ Batal", KEEP)))]
        replies = self._cancel(tx, actor, f"batal uang K-{number}", wallets, access)
        if action == "u":
            amount_text = format(Decimal(amount), ",f").replace(",", ".")
            if entry["kind"] == "TRANSFER":
                again = (f"pindah {amount_text} dari {names[entry['wallet_id']]} ke {names[entry['to_wallet_id']]} "
                         f"tgl {day:%d-%m-%Y}")
            else:
                verb, word = ("masuk", "ke") if entry["kind"] == "IN" else ("keluar", "dari")
                note = entry["note"] or ""
                again = " ".join(part for part in (verb, amount_text, note, word, names[entry["wallet_id"]],
                                                   f"tgl {day:%d-%m-%Y}") if part)
            replies.insert(1, Reply(actor.chat_id, "Salin kalimat berikut, ganti yang salah, lalu kirim:"))
            replies.insert(2, Reply(actor.chat_id, again))
        return replies

    def _close_wallet(self, tx, actor, wallets, wallet_id, confirmed):
        if not tx.finance_wallet_changes_ready():
            return [Reply(actor.chat_id, CHANGES_NOT_READY)]
        wallet = next((w for w in wallets if w.wallet_id == wallet_id), None)
        if wallet is None:
            return [Reply(actor.chat_id, STALE)]
        if wallet.sales_method:
            return [Reply(actor.chat_id, f"{wallet.name} menerima pembayaran pesanan {wallet.sales_method}. Pindahkan "
                                         f"dulu: dompet {wallet.sales_method} <dompet lain>.")]
        balance = Decimal(tx.finance_balances().get(wallet_id, wallet.opening))
        if balance != 0:
            return [Reply(actor.chat_id, f"Saldo {wallet.name} masih {rupiah(balance)}. Pindahkan dulu isinya, mis. "
                                         f"pindah {format(balance, ',f').replace(',', '.')} dari {wallet.name} ke "
                                         "<dompet lain>, lalu hapus lagi.")]
        if not confirmed:
            return [Reply(actor.chat_id, f"🗑️ Hapus dompet {wallet.name}? Saldonya 0. Catatan lamanya tetap "
                                         "tersimpan; dompet tidak ditawarkan lagi.",
                          (("🗑️ Ya, hapus", f"fwc:h:{wallet_id}"), ("❌ Batal", KEEP)))]
        if not tx.close_finance_wallet(wallet_id, operator_reference(actor.user_id)):
            return [Reply(actor.chat_id, STALE)]
        return [Reply(actor.chat_id, f"✅ Dompet {wallet.name} dihapus. Catatan lamanya tetap ada.")]

    def _uncategorized(self, tx):
        """Imported entries still in lain-lain, newest first, with their numbers for ubah kategori."""
        rows = tx.finance_uncategorized_imports(UNCATEGORIZED_SHOWN)
        if not rows:
            return "Tidak ada catatan impor yang belum dikategorikan."
        total = rows[0][5]
        lines = [f"Belum dikategorikan: {total} catatan impor" + (f" (menampilkan {len(rows)} terbaru)." if total > len(rows) else ".")]
        # Ingatan M3c (Owner 2026-12-20): the category the Owner usually gave the same description.
        habits = Habits(tx.finance_category_habits()) if hasattr(tx, "finance_category_habits") else None
        suggested = 0
        for number, kind, amount, day, note, _ in rows:
            label = "masuk" if kind == "IN" else "keluar"
            text = " ".join((note or "").split())[:40] or "-"
            lines.append(f"K-{number} {day:%d-%m-%Y} {label} {rupiah(amount)} {text}")
            usual = habits.usual(kind, note) if habits is not None else None
            if usual is not None:
                suggested += 1
                lines.append(f"   ↳ biasanya {usual}: ubah kategori K-{number} {usual}")
        lines.append("Ubah kategorinya dengan: ubah kategori K-<nomor> <kategori>, mis. ubah kategori K-12 listrik.")
        if suggested:
            lines.append(f"🧠 {suggested} saran \"biasanya\" dari catatan yang sudah Anda beri kategori "
                         "(keterangan yang sama, paling sedikit 2 kali). Tidak ada yang diubah sebelum Anda mengetik.")
        return "\n".join(lines)

    def _recategorize(self, tx, actor, text):
        """Changes the category of an imported business entry in place (Owner 2026-12-12). Amount, date,
        wallet, note and import stay the same; the change is kept on the entry. Owner only."""
        match = _RECATEGORIZE.fullmatch(_SPACES.sub(" ", text.strip()))
        if not match:
            raise FinanceError("tulis ubah kategori K-12 listrik (nomornya ada di catatan uang)")
        number = int(match["number"])
        name = _SPACES.sub(" ", match["category"].strip()).casefold()
        entry = tx.finance_entry(number)
        if entry is None:
            raise FinanceError(f"catatan K-{number} tidak ada")
        if entry["cancelled"]:
            raise FinanceError(f"K-{number} sudah dibatalkan")
        if entry["to_wallet_id"] is not None:
            raise FinanceError(f"K-{number} adalah pindah dompet, tidak punya kategori")
        if entry["source"] != "import":
            raise FinanceError(f"K-{number} bukan catatan impor; kategori hanya bisa diubah untuk catatan impor "
                               f"(batal uang K-{number}, lalu catat ulang)")
        category = next((row[0] for row in tx.finance_categories()
                         if row[1].casefold() == name and row[2] == "usaha"), None)
        if category is None:
            raise FinanceError(f"kategori {name} (usaha) tidak ada; ketik kategori untuk daftarnya")
        if not tx.set_finance_entry_category(number, category, operator_reference(actor.user_id)):
            raise FinanceError(f"K-{number} sudah dibatalkan")
        return (f"✅ K-{number} ({rupiah(entry['amount'])}, {entry['entry_date']:%d-%m-%Y}) pindah ke kategori "
                f"{name}. Nomornya tetap K-{number}. Saldo tidak berubah.")

    @staticmethod
    def _with_notice(actor, access, reply, body):
        role, member, owner_id = access
        replies = [Reply(actor.chat_id, reply)]
        if role != "owner":
            replies.append(Reply(owner_id, f"ℹ️ {member} ({ROLE_NAMES[role]}) keuangan: {body}"))
        return replies
