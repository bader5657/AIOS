"""Keuangan: impor PDF e-Statement BCA (rencana K1-b, docs/business/keuangan.md).

Owner decisions 2026-12-11:
- The January–November 2026 history of the one BCA account (business and
  personal money together: a "campuran" wallet) comes from the monthly
  e-Statement PDFs; the Owner downloads them and sends them to the bot
  without a password. From next year everything is typed in the bot.
- Business only; the BCA account stays one mixed wallet for now. Every
  line of the statement is recorded as it is, personal ones too (training
  data; business and personal are split later). Nothing is left out.
- Mixed wallets are the Owner's alone, so only the Owner imports.
- Finance stays on this server: the PDF is read in memory, never stored as a
  file, never sent to an AI. Only the last four digits of the account
  number are kept.

Flow: `impor bca` (or a PDF captioned so) opens 30 minutes in which the
Owner's PDFs are read; each one gets a preview with its own check (the
statement must add up) and the Simpan / Batal buttons. Simpan adds one
import (one month of one wallet) and its entries, numbered K-<n> like typed
ones. A wrong month is undone whole with `batal impor 01-2026`, then sent
again. Nothing is saved without Simpan; a preview lives in memory only.
"""
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
import re
import secrets
import time

from core.app.bca_statement import StatementError, parse_statement
from core.app.business_members import DENIED, Reply, _private
from core.app.finance import MONTHS, WIB, Wallet, _category, _key, _wallet, rupiah
from core.app.goods_receipt import _access, operator_reference

NOT_READY = "Impor e-Statement belum dipasang di server (migrasi 0028 dan 0029)."
OWNER_ONLY = "Hanya Owner yang bisa mengimpor e-Statement bank (dompet campuran milik Owner)."
WINDOW_SECONDS = 30 * 60
PREVIEW_SECONDS = 60 * 60
MAX_PREVIEWS = 30
DEFAULT_WALLET = "BCA"
NOTE_LIMIT = 200
OTHER = "lain-lain"
BANK_FEES = "biaya bank"
# Help (Owner 2026-12-17): the import steps stay one message; the follow-up
# commands come as a second message, one line per command.
HOW = ("Impor e-Statement bank:\n"
       "1. Unduh e-Statement per bulan dari internet banking, tanpa kata sandi.\n"
       "2. Ketik impor bank, lalu kirim PDF-nya di sini (boleh beberapa sekaligus) dalam 30 menit. "
       "Mulai dari bulan paling awal (Januari).\n"
       "3. Periksa pratinjau tiap bulan, lalu tekan Simpan.\n"
       "- Bila belum ada dompet campuran, Simpan pertama membuat dompet " + DEFAULT_WALLET + " (campuran) "
       "dengan saldo awal "
       "dari e-Statement.\n"
       "- Mutasi dari Excel/CSV (kolom Tanggal, Keterangan, Debet/Kredit, Saldo; satu bulan per berkas): kirim "
       "dengan keterangan impor bank.\n"
       "- Dompet lain: impor bank ke <dompet>.")
NEXT_COMMANDS = (
    "daftar impor: bulan yang sudah diimpor",
    "batal impor 01-2026: batalkan satu bulan, lalu kirim ulang PDF-nya",
    "batal impor 01-2026 <dompet>: bila bulan itu diimpor ke beberapa dompet",
)
NEXT_HOW = "Perintah lanjutan impor:\n" + "\n".join("- " + line for line in NEXT_COMMANDS)

_START = re.compile(r"impor (?:bca|bank)(?:\s+ke\s+(?P<wallet>.+))?", re.IGNORECASE)
_CANCEL = re.compile(r"batal impor\s+(?P<month>[0-9]{1,2})[-/.](?P<year>20[0-9]{2})(?:\s+(?P<wallet>.+))?",
                     re.IGNORECASE)
_CALLBACK = re.compile(r"fimp:(?P<token>[0-9a-f]{12}):(?P<action>s|b)")
# Bank wording first, then the business lists, then the categories' own names.
_BANK_RULES = (
    (re.compile(r"\bPAJAK\b|\bBIAYA\b|\bBY\.?\s*ADM|\bADM\b|\bMATERAI\b"), "OUT", ("usaha", BANK_FEES)),
    (re.compile(r"\bPLN\b|\bLISTRIK\b"), "OUT", ("usaha", "listrik")),
    (re.compile(r"\bPDAM\b"), "OUT", ("usaha", "air")),
)
_COMPANY = re.compile(r"\b(?:pt|cv|ud|tb|toko)\b\.?", re.IGNORECASE)


def command_kind(text):
    """help, start, list or cancel for an import command; None for other text."""
    if type(text) is not str or "\n" in text.strip():
        return None
    key = _key(text)
    if key in ("impor", "impor e-statement", "cara impor"):
        return "help"
    if key == "daftar impor":
        return "list"
    if key.startswith("batal impor"):
        return "cancel"
    if _START.fullmatch(key):
        return "start"
    return None


def is_callback(data):
    return type(data) is str and _CALLBACK.fullmatch(data) is not None


def _rupiah_cents(cents):
    """Whole rupiah, half up (the bank prints cents; records are whole rupiah)."""
    return (cents + 50) // 100 if cents >= 0 else -((-cents + 50) // 100)


def _words(text):
    return f" {_key(re.sub(r'[^0-9A-Za-z]+', ' ', text))} "


def _name_in(name, words):
    """A supplier or customer name (without PT/CV), as whole words, at least four letters."""
    key = _key(re.sub(r"[^0-9A-Za-z]+", " ", _COMPANY.sub(" ", name)))
    return len(key.replace(" ", "")) >= 4 and f" {key} " in words


@dataclass
class _Preview:
    user_id: int
    created: float
    wallet_id: int  # None: create the default wallet on Simpan
    statement: object
    entries: tuple  # (kind, rupiah, day, category_id, note)


class FinanceImport:
    def __init__(self, transactions, pdf_lines, today=None, clock=time.monotonic):
        """pdf_lines: bytes -> text lines (core.adapters.pdf_text), raising StatementError."""
        self._transactions = transactions
        self._pdf_lines = pdf_lines
        self._today = today or (lambda: datetime.now(WIB).date())
        self._clock = clock
        self._windows = {}  # user_id: (opened at, wallet name or None)
        self._previews = {}

    # Telegram text commands.

    def handle(self, actor, text):
        kind = command_kind(text)
        if kind is None:
            return None
        if not _private(actor):
            chat = getattr(actor, "chat_id", None)
            return [Reply(chat, DENIED)] if type(chat) is int else []
        with self._transactions() as tx:
            refusal = self._refusal(tx, actor)
            if refusal:
                return [Reply(actor.chat_id, refusal)]
            if kind == "help":
                return [Reply(actor.chat_id, HOW), Reply(actor.chat_id, NEXT_HOW)]
            if kind == "list":
                return [Reply(actor.chat_id, self._list(tx))]
            if kind == "cancel":
                return [Reply(actor.chat_id, self._cancel(tx, actor, text))]
            named = _START.fullmatch(_key(text))["wallet"]
            if named:
                wallet = _wallet([Wallet(*row) for row in tx.finance_wallets()], named)
                if wallet is None:
                    return [Reply(actor.chat_id, f"Dompet \"{named.strip()}\" tidak ada. Ketik dompet untuk daftarnya.")]
                named = wallet.name
            self._windows[actor.user_id] = (self._clock(), named)
            return [Reply(actor.chat_id, "Silakan kirim PDF e-Statement bank (tanpa kata sandi) di sini dalam "
                                         "30 menit; boleh beberapa sekaligus. Mulai dari bulan paling awal."
                                         + (f"\nDicatat ke dompet {named}." if named else ""))]

    def opens(self, actor, caption):
        """A PDF caption that starts an import (impor bca …): open the window as the command would."""
        return command_kind(caption) == "start"

    def waiting(self, user_id):
        """Whether this person's PDFs without a caption are e-Statements now."""
        opened = self._windows.get(user_id)
        return opened is not None and self._clock() - opened[0] < WINDOW_SECONDS

    def authorized(self, actor):
        """Checked before any download: None when allowed, else the reply text."""
        if not _private(actor):
            return DENIED
        with self._transactions() as tx:
            return self._refusal(tx, actor)

    @staticmethod
    def _refusal(tx, actor):
        access = _access(tx, actor.user_id)
        if access is None or access[0] not in ("owner", "admin"):
            return DENIED
        if access[0] != "owner":
            return OWNER_ONLY
        if not tx.finance_ready() or not tx.finance_import_ready():
            return NOT_READY
        return None

    # A PDF.

    def preview(self, actor, data, caption=None, statement=None):
        """The preview reply for one PDF (bytes), or for a `statement` already read from an Excel or CSV
        mutation (sheet_import, DK3), with Simpan / Batal; nothing is saved."""
        if not _private(actor):
            return [Reply(actor.chat_id, DENIED)] if type(getattr(actor, "chat_id", None)) is int else []
        if command_kind(caption) == "start":
            # A caption opens the window for the rest of an album; a wrong wallet name stops here.
            (opened,) = self.handle(actor, caption)
            if not opened.text.startswith("Silakan"):
                return [opened]
        try:
            if statement is None:
                statement = parse_statement(self._pdf_lines(bytes(data)))
        except StatementError as error:
            return [Reply(actor.chat_id, f"❌ PDF tidak diimpor: {error}.\nKirim e-Statement bank per bulan, "
                                         "tanpa kata sandi. Tidak ada yang dicatat.")]
        name = MONTHS[statement.month - 1] + f" {statement.year}"
        with self._transactions() as tx:
            refusal = self._refusal(tx, actor)
            if refusal:
                return [Reply(actor.chat_id, refusal)]
            wallets = [Wallet(*row) for row in tx.finance_wallets()]
            opened = self._windows.get(actor.user_id)
            wallet, problem = self._target(wallets, opened[1] if opened else None)
            if problem:
                return [Reply(actor.chat_id, f"❌ {name} belum diimpor: {problem}")]
            if wallet is None and statement.month != 1:
                # The new wallet opens on the first statement's month; earlier months could never follow.
                return [Reply(actor.chat_id, f"❌ {name} belum diimpor: kirim Januari {statement.year} dulu. Simpan "
                                             f"pertama membuat dompet {DEFAULT_WALLET} dengan saldo awal Januari, dan "
                                             "bulan sebelum dompet dibuka tidak bisa diimpor lagi.")]
            if wallet is not None:
                if any(row[0] == wallet.wallet_id and row[1] == statement.start for row in tx.finance_imports()):
                    return [Reply(actor.chat_id, f"ℹ️ {name} sudah diimpor ke dompet {wallet.name}. "
                                                 f"Untuk mengulang: batal impor {statement.start:%m-%Y}, "
                                                 "lalu kirim lagi PDF-nya.")]
                if statement.rows and min(row.day for row in statement.rows) < wallet.opened_on:
                    return [Reply(actor.chat_id,
                                  f"❌ {name} belum diimpor: dompet {wallet.name} dibuka "
                                  f"{wallet.opened_on:%d-%m-%Y}, jadi transaksi sebelum itu sudah termasuk "
                                  "saldo awalnya dan akan tercatat dua kali.")]
            entries, notes, warnings = self._entries(tx, wallet, statement)
            text = self._preview_text(tx, wallet, statement, entries, notes, warnings)
        self._forget_old()
        if len(self._previews) >= MAX_PREVIEWS:
            return [Reply(actor.chat_id, "Terlalu banyak pratinjau yang belum disimpan; tekan Simpan atau Batal "
                                         "dulu.")]
        token = secrets.token_hex(6)
        self._previews[token] = _Preview(actor.user_id, self._clock(), wallet.wallet_id if wallet else None,
                                         statement, tuple(entries))
        return [Reply(actor.chat_id, text, ((("Simpan", f"fimp:{token}:s"), ("Batal", f"fimp:{token}:b")),))]

    @staticmethod
    def _target(wallets, named):
        """(wallet, None), (None, None) to create the default one, or (None, problem)."""
        if named:
            wallet = next((w for w in wallets if _key(w.name) == _key(named)), None)
            return (wallet, None) if wallet else (None, f"dompet {named} tidak ada lagi.")
        mixed = [w for w in wallets if w.kind == "campuran"]
        if len(mixed) == 1:
            return mixed[0], None
        if not mixed:
            if any(_key(w.name) == _key(DEFAULT_WALLET) for w in wallets):
                return None, (f"dompet {DEFAULT_WALLET} bukan dompet campuran. Ketik impor bank ke <dompet campuran>, "
                              "lalu kirim lagi PDF-nya.")
            return None, None
        return None, ("ada beberapa dompet campuran; ketik impor bank ke <dompet>, lalu kirim lagi PDF-nya.")

    def _entries(self, tx, wallet, statement):
        """(entries, lines to look at, warnings) for a statement into a wallet (None: a new one)."""
        categories = tx.finance_categories()
        by_name = {(side, name.casefold()): category_id for category_id, name, side in categories}
        suppliers = [name for _, name in tx.suppliers()]
        customers = [row[1] for row in tx.customers()]
        start = statement.start
        end = date(start.year + (start.month == 12), start.month % 12 + 1, 1)
        payments = []
        if wallet is not None and wallet.sales_method:
            payments = [(day, Decimal(amount)) for day, amount, method in tx.finance_sales_payments(start, end)
                        if method == wallet.sales_method]
        # Owner 2026-12-11: every line is recorded as it is; nothing is left out.
        entries, notes, warnings = [], [], []
        for row in statement.rows:
            amount = _rupiah_cents(row.cents)
            if amount <= 0:
                amount = 1  # records are whole rupiah, more than 0
                notes.append(f"{row.day:%d-%m} {row.text[:40]}: kurang dari Rp1, dicatat Rp1")
            if row.kind == "IN" and (row.day, Decimal(amount)) in payments:
                payments.remove((row.day, Decimal(amount)))
                notes.append(f"{row.day:%d-%m} masuk {rupiah(amount)}: sama dengan pembayaran pesanan yang sudah "
                             "masuk dompet ini; bila sama, batalkan salah satu sesudah Simpan (batal uang K-<nomor>)")
            category_id = self._category(row, by_name, categories, suppliers, customers)
            note = row.text[:NOTE_LIMIT].strip() or None
            entries.append((row.kind, Decimal(amount), row.day, category_id, note))
        if wallet is not None:
            typed = tx.finance_typed_count(wallet.wallet_id, start, end)
            if typed:
                warnings.append(f"Sudah ada {typed} catatan ketikan di dompet {wallet.name} pada bulan ini; "
                                "pastikan tidak tercatat dua kali (batal uang K-<nomor>).")
            tails = {row[2] for row in tx.finance_imports() if row[0] == wallet.wallet_id and row[2]}
            if statement.account_tail and tails and statement.account_tail not in tails:
                warnings.append(f"Nomor rekening berbeda dari impor sebelumnya ke dompet {wallet.name}.")
            before = Decimal(tx.finance_balance_before(wallet.wallet_id, start))
            expected = Decimal(_rupiah_cents(statement.opening))
            if abs(before - expected) > 1:
                warnings.append(f"Saldo {wallet.name} menurut bot sebelum {start:%d-%m-%Y}: {rupiah(before)}; "
                                f"menurut e-Statement: {rupiah(expected)} (selisih {rupiah(expected - before)}). "
                                "Mungkin ada bulan sebelumnya yang belum diimpor.")
        return entries, notes, warnings

    @staticmethod
    def _category(row, by_name, categories, suppliers, customers):
        upper = row.text.upper()
        for pattern, kind, (side, name) in _BANK_RULES:
            if row.kind == kind and pattern.search(upper) and (side, name) in by_name:
                return by_name[(side, name)]
        words = _words(row.text)
        if row.kind == "OUT" and ("usaha", "bahan baku") in by_name and any(_name_in(n, words) for n in suppliers):
            return by_name[("usaha", "bahan baku")]
        if row.kind == "IN" and ("usaha", "penjualan") in by_name and any(_name_in(n, words) for n in customers):
            return by_name[("usaha", "penjualan")]
        found = _category(categories, row.text, ("usaha",))
        if found is not None:
            return found[0]
        return by_name[("usaha", OTHER)]

    @staticmethod
    def _preview_text(tx, wallet, statement, entries, notes, warnings):
        names = {category_id: (name, side) for category_id, name, side in tx.finance_categories()}
        name = MONTHS[statement.month - 1] + f" {statement.year}"
        credit = [e for e in statement.rows if e.kind == "IN"]
        lines = [f"📄 e-Statement bank {name}"
                 + (f" · rek. …{statement.account_tail}" if statement.account_tail else ""),
                 f"Saldo awal {rupiah(_rupiah_cents(statement.opening))} · masuk "
                 f"{rupiah(_rupiah_cents(statement.credit))} ({len(credit)}) · keluar "
                 f"{rupiah(_rupiah_cents(statement.debit))} ({len(statement.rows) - len(credit)}) · saldo akhir "
                 f"{rupiah(_rupiah_cents(statement.closing))}",
                 "✅ Hitungan e-Statement cocok (saldo awal + masuk − keluar = saldo akhir).",
                 ""]
        if wallet is None:
            lines.append(f"Simpan membuat dompet {DEFAULT_WALLET} (campuran, hanya Owner) dengan saldo awal "
                         f"{rupiah(_rupiah_cents(statement.opening))} per {statement.start:%d-%m-%Y}, lalu mencatat "
                         f"{len(entries)} transaksi.")
        else:
            lines.append(f"Dicatat ke dompet {wallet.name} ({wallet.kind}): {len(entries)} transaksi.")
        sums = {}
        for kind, amount, _, category_id, _ in entries:
            key = names[category_id] + (kind,)
            count, total = sums.get(key, (0, Decimal(0)))
            sums[key] = (count + 1, total + amount)
        rows = sorted(sums.items())
        if rows:
            lines.append("Per kategori:")
            lines.extend(f"- {key[0]}: {'masuk' if key[2] == 'IN' else 'keluar'} {rupiah(value[1])} ({value[0]})"
                         for key, value in rows)
        other = sums.get((OTHER, "usaha", "IN"), (0,))[0] + sums.get((OTHER, "usaha", "OUT"), (0,))[0]
        if other:
            warnings = [f"{other} transaksi belum dikenali kategorinya: dicatat usaha lain-lain."] + warnings
        if notes:
            lines.append(f"Perlu dilihat ({len(notes)}):")
            lines.extend(f"- {line}" for line in notes[:10])
            if len(notes) > 10:
                lines.append(f"- … dan {len(notes) - 10} lagi")
        lines.extend(f"⚠️ {warning}" for warning in warnings)
        lines.append("Tekan Simpan untuk mencatat, atau Batal bila tidak jadi.")
        return "\n".join(lines)

    def _forget_old(self):
        now = self._clock()
        for token in [t for t, p in self._previews.items() if now - p.created > PREVIEW_SECONDS]:
            del self._previews[token]

    # Buttons.

    def press(self, actor, data):
        match = _CALLBACK.fullmatch(data) if type(data) is str else None
        if match is None or not _private(actor):
            return [Reply(actor.chat_id, DENIED)] if type(getattr(actor, "chat_id", None)) is int else []
        self._forget_old()
        preview = self._previews.get(match["token"])
        if preview is None or preview.user_id != actor.user_id:
            return [Reply(actor.chat_id, "Pratinjau ini sudah tidak berlaku (lewat 1 jam, bot dimulai ulang, atau "
                                         "sudah ditekan). Kirim lagi PDF-nya.")]
        del self._previews[match["token"]]
        try:
            return self._press(actor, match["action"], preview)
        except Exception:
            self._previews[match["token"]] = preview  # nothing was saved: the buttons still work
            raise

    def _press(self, actor, action, preview):
        statement = preview.statement
        name = MONTHS[statement.month - 1] + f" {statement.year}"
        if action == "b":
            return [Reply(actor.chat_id, f"Impor {name} dibatalkan. Tidak ada yang dicatat.")]
        with self._transactions() as tx:
            refusal = self._refusal(tx, actor)
            if refusal:
                return [Reply(actor.chat_id, refusal)]
            wallets = [Wallet(*row) for row in tx.finance_wallets()]
            reference = operator_reference(actor.user_id)
            if preview.wallet_id is None:
                if any(_key(w.name) == _key(DEFAULT_WALLET) for w in wallets):
                    return [Reply(actor.chat_id, f"Dompet {DEFAULT_WALLET} sudah dibuat sejak pratinjau ini; kirim "
                                                 "lagi PDF-nya.")]
                opening = Decimal(_rupiah_cents(statement.opening))
                wallet_id = tx.add_finance_wallet(DEFAULT_WALLET, "campuran", opening, statement.start, reference)
                wallet = Wallet(wallet_id, DEFAULT_WALLET, "campuran", opening, statement.start)
                created = (f"Dompet {DEFAULT_WALLET} (campuran) dibuat, saldo awal {rupiah(opening)} per "
                           f"{statement.start:%d-%m-%Y}.\n")
            else:
                wallet = next((w for w in wallets if w.wallet_id == preview.wallet_id), None)
                if wallet is None:
                    return [Reply(actor.chat_id, "Dompetnya tidak ada lagi; kirim lagi PDF-nya.")]
                created = ""
            if any(row[0] == wallet.wallet_id and row[1] == statement.start for row in tx.finance_imports()):
                return [Reply(actor.chat_id, f"{name} sudah diimpor ke dompet {wallet.name}; tidak dicatat dua kali.")]
            import_id = tx.add_finance_import(
                wallet.wallet_id, statement.start, statement.account_tail,
                Decimal(statement.opening) / 100, Decimal(statement.closing) / 100,
                Decimal(statement.credit) / 100, Decimal(statement.debit) / 100, len(preview.entries), reference)
            numbers = tx.add_finance_import_entries(import_id, wallet.wallet_id, preview.entries, reference)
            balance = Decimal(tx.finance_balances().get(wallet.wallet_id, 0))
            before_next = Decimal(tx.finance_balance_before(
                wallet.wallet_id, date(statement.year + (statement.month == 12), statement.month % 12 + 1, 1)))
        closing = Decimal(_rupiah_cents(statement.closing))
        text = (f"✅ {name} diimpor ke dompet {wallet.name}: {len(numbers)} catatan"
                + (f" (K-{min(numbers)} sampai K-{max(numbers)})" if numbers else "") + ".\n" + created
                + f"Saldo {wallet.name} akhir {name} menurut bot: {rupiah(before_next)}; menurut e-Statement: "
                  f"{rupiah(closing)}."
                + ("" if abs(before_next - closing) <= len(statement.rows) else
                   "\n⚠️ Berbeda cukup besar: periksa bulan sebelumnya atau catatan ketikan di bulan ini. "
                   f"Bila tidak ketemu, batal impor {statement.start:%m-%Y} lalu cek ulang.")
                + f"\nSaldo {wallet.name} sekarang: {rupiah(balance)}.")
        return [Reply(actor.chat_id, text)]

    # Owner commands.

    def _list(self, tx):
        names = {row[0]: row[1] for row in tx.finance_wallets(include_closed=True)}
        rows = tx.finance_imports()
        if not rows:
            return "Belum ada e-Statement yang diimpor.\n\n" + HOW
        lines = ["E-Statement yang sudah diimpor:"]
        for wallet_id, period, tail, count, closing in rows:
            lines.append(f"- {names.get(wallet_id, '?')} · {MONTHS[period.month - 1]} {period.year} · {count} "
                         f"catatan · saldo akhir {rupiah(_rupiah_cents(int(Decimal(closing) * 100)))}")
        year = self._today().year
        done = {(row[0], row[1]) for row in rows}
        for wallet_id in sorted({row[0] for row in rows}):
            missing = [MONTHS[m - 1] for m in range(1, 12)
                       if (wallet_id, date(year, m, 1)) not in done and date(year, m, 1) < self._today().replace(day=1)]
            if missing and any(row[1].year == year for row in rows if row[0] == wallet_id):
                lines.append(f"Belum ({names.get(wallet_id, '?')} {year}): " + ", ".join(missing))
        lines.append("Batalkan satu bulan: batal impor 01-2026.")
        return "\n".join(lines)

    def _cancel(self, tx, actor, text):
        match = _CANCEL.fullmatch(_key(text))
        if not match or not 1 <= int(match["month"]) <= 12:
            return "Tulis batal impor 01-2026 (bulan-tahun). Daftarnya: daftar impor."
        period = date(int(match["year"]), int(match["month"]), 1)
        found = [row for row in tx.finance_imports() if row[1] == period]
        name = f"{MONTHS[period.month - 1]} {period.year}"
        if match["wallet"]:
            wallet = _wallet([Wallet(*row) for row in tx.finance_wallets()], match["wallet"])
            found = [row for row in found if wallet is not None and row[0] == wallet.wallet_id]
        if not found:
            return f"{name} belum pernah diimpor" + (" ke dompet itu" if match["wallet"] else "") + \
                ". Daftarnya: daftar impor."
        if len(found) > 1:
            return f"{name} diimpor ke beberapa dompet; tulis dompetnya: batal impor {period:%m-%Y} <dompet>."
        wallet_id = found[0][0]
        count = tx.cancel_finance_import(wallet_id, period, operator_reference(actor.user_id))
        balance = Decimal(tx.finance_balances().get(wallet_id, 0))
        wallet = next((row[1] for row in tx.finance_wallets(include_closed=True) if row[0] == wallet_id), "?")
        return (f"✅ Impor {name} dibatalkan: {count} catatan dibatalkan. Saldo {wallet} sekarang {rupiah(balance)}.\n"
                "Kirim lagi PDF-nya bila perlu (ketik impor bank dulu).")

