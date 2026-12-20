"""Utang: utang supplier dan pinjaman bank (rencana K6, docs/business/keuangan.md), Owner only.

Owner 2026-12-20: "Saya hutang ada 2 ke suplier sama ke bank", and the way to record them was approved
("Setuju, buat dengan cara ini"):

- A loan is recorded once with what is left of it: sisa pokok, angsuran per bulan, sisa kali, tanggal bayar.
  Each month "bayar angsuran <nama> dari <dompet>" takes the installment from the wallet. The installment
  already holds the interest, so it is split by code, an estimate: pokok = sisa pokok / sisa kali (it
  reduces the debt, not an expense), bunga = angsuran - pokok (a business expense). Another amount
  (pelunasan, tambahan) goes to pokok only.
- A supplier debt: "catat utang <supplier> <jumlah> jatuh tempo <tanggal>", paid with "bayar utang".
  It has no interest, and a payment is bahan baku as before (the goods were already counted as purchases).
- Every payment is a money record (K-n) in the wallet; a debt record is U-n. Records are add-only: a
  wrong one is cancelled with "batal utang U-n" (its money records are cancelled with it).

Numbers are worked out here by code, never by an AI, and stay on this server.
"""
import calendar
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

LOAN = "pinjaman"
SUPPLIER = "supplier"
PRINCIPAL_CATEGORY = "angsuran pokok"
INTEREST_CATEGORY = "bunga pinjaman"
SUPPLIER_CATEGORY = "bahan baku"
NOT_READY = "Utang belum dipasang di server (migrasi 0037)."
NAME_LIMIT = 60
MAX_INSTALLMENTS = 600
REMIND_DAYS = 3  # shown in Kerja hari ini from this many days before the due day

HELP_LINES = (
    "utang: daftar utang supplier dan pinjaman bank, sisanya, dan jatuh temponya",
    "catat pinjaman <nama> sisa pokok <jumlah> angsuran <jumlah> sisa <n> kali tanggal <tgl bayar>, "
    "mis. \"catat pinjaman Bank Uji sisa pokok 100jt angsuran 3,2jt sisa 36 kali tanggal 5\"",
    "bayar angsuran <nama> dari <dompet>: angsuran bulan ini (pokok dan bunga dihitung sendiri)",
    "bayar angsuran <nama> <jumlah> dari <dompet>: bayar lebih atau pelunasan (semua jadi pokok)",
    "catat utang <supplier> <jumlah> jatuh tempo <tanggal>, mis. \"catat utang Supplier Uji 25jt jatuh tempo "
    "15-01-2027\"",
    "bayar utang <supplier> <jumlah|lunas> dari <dompet>",
    "batal utang U-3: salah catat, batalkan (catatan uangnya ikut batal); batal utang <nama>: hapus utang "
    "yang belum ada pembayarannya",
)

_SPACES = re.compile(r"\s+")
_AMOUNT = r"(?:rp\.?\s*)?[0-9][0-9.,]*(?:\s*(?:rb|ribu|k|jt|juta|m|miliar)\b)?"
_DATE = r"[0-9]{1,2}[-/.][0-9]{1,2}[-/.][0-9]{4}"
_LOAN = re.compile(r"catat pinjaman\s+(?P<name>.+?)\s+sisa\s+pokok\s+(?P<principal>" + _AMOUNT + r")\s+"
                   r"angsuran\s+(?P<installment>" + _AMOUNT + r")\s+sisa\s+(?P<count>[0-9]{1,3})\s*(?:kali|x)?\s+"
                   r"(?:tanggal|tgl)\.?\s*(?P<day>[0-9]{1,2})", re.IGNORECASE)
_DEBT = re.compile(r"catat utang\s+(?P<name>.+?)\s+(?P<amount>" + _AMOUNT + r")"
                   r"(?:\s+jatuh\s+tempo\s+(?P<due>" + _DATE + r"))?", re.IGNORECASE)
_PAY = re.compile(r"bayar (?P<what>angsuran|utang)\s+(?P<name>.+?)(?:\s+(?P<amount>" + _AMOUNT + r"|lunas))?"
                  r"(?:\s+dari\s+(?P<wallet>.+))?", re.IGNORECASE)
_CANCEL_ENTRY = re.compile(r"batal utang\s+u-?(?P<number>[0-9]{1,9})", re.IGNORECASE)
_CANCEL_DEBT = re.compile(r"batal utang\s+(?P<name>.+)", re.IGNORECASE)


class DebtError(ValueError):
    """A sentence that cannot be done; the text says why."""


def command_kind(key):
    """The kind of a debt command (key: lower case, single spaces), else None."""
    if key in ("utang", "daftar utang", "hutang"):
        return "debts"
    for start, kind in (("catat pinjaman", "new_loan"), ("catat utang", "new_debt"),
                        ("bayar angsuran", "pay_loan"), ("bayar utang", "pay_debt"), ("batal utang", "cancel_debt")):
        if key == start or key.startswith(start + " "):
            return kind
    return None


def _key(text):
    return _SPACES.sub(" ", str(text)).strip().casefold()


def _round(value):
    return Decimal(value).quantize(Decimal(1), rounding=ROUND_HALF_UP)


def _day_text(day):
    return f"{day:%d-%m-%Y}"


@dataclass
class State:
    """One debt as it stands from its records."""
    debt: dict
    remaining: Decimal = Decimal(0)
    paid: Decimal = Decimal(0)
    interest: Decimal = Decimal(0)
    regular_paid: int = 0
    last_regular: date = None
    due_date: date = None  # a supplier debt's latest due day
    entries: list = field(default_factory=list)

    @property
    def name(self):
        return self.debt["name"]

    @property
    def loan(self):
        return self.debt["kind"] == LOAN

    @property
    def left(self):
        """Installments still to pay (a loan), never below 0."""
        return max(0, self.debt["installments"] - self.regular_paid) if self.loan else None

    @property
    def settled(self):
        return self.remaining <= 0


def states(debts, entries):
    """[State] of the live debts from their live entries."""
    found = {debt["debt_id"]: State(debt, remaining=Decimal(debt["principal"]), due_date=debt.get("due_date"))
             for debt in debts}
    for entry in entries:
        state = found.get(entry["debt_id"])
        if state is None:
            continue
        state.entries.append(entry)
        if entry["kind"] == "tambah":
            state.remaining += Decimal(entry["principal_part"])
            if entry.get("due_date"):
                state.due_date = entry["due_date"]
            continue
        state.remaining -= Decimal(entry["principal_part"])
        state.paid += Decimal(entry["amount"])
        state.interest += Decimal(entry["interest_part"])
        if entry["regular"]:
            state.regular_paid += 1
            if state.last_regular is None or entry["entry_date"] > state.last_regular:
                state.last_regular = entry["entry_date"]
    return list(found.values())


def find(found, name):
    """The live debt a name means: exact, else the only one it starts, else None."""
    key = _key(name)
    if not key:
        return None
    for state in found:
        if _key(state.name) == key:
            return state
    starts = [state for state in found if _key(state.name).startswith(key)]
    if len(starts) == 1:
        return starts[0]
    words = [state for state in found if all(word in _key(state.name).split() for word in key.split())]
    return words[0] if len(words) == 1 else None


def split(state):
    """(pokok, bunga, warnings) of this month's installment of a loan: pokok = sisa pokok / sisa kali,
    bunga = angsuran - pokok, an estimate. The last installments take what is left of the principal."""
    installment = Decimal(state.debt["installment"])
    remaining = state.remaining
    if remaining <= 0:
        raise DebtError(f"pinjaman {state.name} sudah lunas")
    warnings = []
    left = state.left
    if left <= 1:
        principal = min(remaining, installment)
        if remaining > installment:
            warnings.append(f"Ini angsuran terakhir menurut catatan, tetapi sisa pokok masih {_money(remaining)}. "
                            "Cocokkan sisa pokok dan sisa kali dengan bank.")
    else:
        principal = min(remaining, installment, _round(remaining / left))
    return principal, installment - principal, warnings


def _money(value):
    from core.app.finance import rupiah  # here: finance imports this module
    return rupiah(value)


def due_in_month(state, today):
    """The loan's due day in today's month, or None when its first due day is later (it was recorded after
    the due day of this month)."""
    last = calendar.monthrange(today.year, today.month)[1]
    due = date(today.year, today.month, min(state.debt["due_day"], last))
    started = state.debt.get("started_on")
    if started is not None and due < started:
        return None
    return due


def paid_this_month(state, today):
    return any(entry["kind"] == "bayar" and entry["regular"] and (entry["entry_date"].year, entry["entry_date"].month)
               == (today.year, today.month) for entry in state.entries)


def reminders(found, today):
    """Pengarah (Kerja hari ini): [(text, days late)] for loans due within REMIND_DAYS and not paid this
    month, and supplier debts due within REMIND_DAYS, the latest first."""
    rows = []
    for state in found:
        if state.settled:
            continue
        if state.loan:
            due = due_in_month(state, today)
            if due is None or paid_this_month(state, today) or today < due - timedelta(days=REMIND_DAYS):
                continue
            late = (today - due).days
            when = f"lewat {late} hari" if late > 0 else ("hari ini" if late == 0 else f"tanggal {due:%d-%m}")
            rows.append((f"💳 Bayar angsuran {state.name}: {_money(state.debt['installment'])}, jatuh tempo {when} "
                         f"(ketik: bayar angsuran {state.name} dari <dompet>).", late))
        elif state.due_date is not None and today >= state.due_date - timedelta(days=REMIND_DAYS):
            late = (today - state.due_date).days
            when = f"lewat {late} hari" if late > 0 else ("hari ini" if late == 0
                                                         else _day_text(state.due_date))
            rows.append((f"💳 Bayar utang {state.name}: sisa {_money(state.remaining)}, jatuh tempo {when}.", late))
    rows.sort(key=lambda row: -row[1])
    return rows


def describe(state, today):
    """One line about a debt for the list."""
    if state.loan:
        if state.settled:
            return f"🏦 {state.name} (pinjaman): lunas."
        due = due_in_month(state, today)
        month = ("sudah dibayar bulan ini" if paid_this_month(state, today)
                 else f"bulan ini jatuh tempo {due:%d-%m-%Y}" if due else "mulai bulan depan")
        return (f"🏦 {state.name} (pinjaman): sisa pokok {_money(state.remaining)}, angsuran "
                f"{_money(state.debt['installment'])} tiap tanggal {state.debt['due_day']}, sisa {state.left} kali; "
                f"{month}. Bunga terbayar (perkiraan): {_money(state.interest)}.")
    if state.settled:
        return f"🏢 {state.name} (supplier): lunas."
    due = f", jatuh tempo {_day_text(state.due_date)}" if state.due_date else ""
    late = (today - state.due_date).days if state.due_date else 0
    return (f"🏢 {state.name} (supplier): sisa {_money(state.remaining)}{due}"
            + (f" (lewat {late} hari)" if late > 0 else "") + ".")


def list_text(found, today):
    open_ = [state for state in found if not state.settled]
    lines = ["💳 Utang usaha"]
    if not found:
        lines.append("Belum ada utang yang dicatat.")
    lines += [describe(state, today) for state in open_]
    settled = [state.name for state in found if state.settled]
    if open_:
        total = sum((state.remaining for state in open_), Decimal(0))
        lines.append(f"Jumlah utang: {_money(total)} (masuk ke neraca).")
    if settled:
        lines.append("Sudah lunas: " + ", ".join(settled) + ".")
    lines.append("Bunga pinjaman adalah perkiraan: angsuran dikurangi pokok (sisa pokok dibagi sisa kali). "
                 "Ketik keuangan untuk caranya.")
    return "\n".join(lines)


def parse_loan(text):
    """(name, principal, installment, count, due day) of a catat pinjaman sentence."""
    from core.app.finance import FinanceError, parse_amount
    match = _LOAN.fullmatch(_SPACES.sub(" ", text.strip()))
    if not match:
        raise DebtError("tulis catat pinjaman Bank Uji sisa pokok 100jt angsuran 3,2jt sisa 36 kali tanggal 5")
    try:
        principal, installment = parse_amount(match["principal"]), parse_amount(match["installment"])
    except FinanceError as error:
        raise DebtError(str(error)) from None
    count, day = int(match["count"]), int(match["day"])
    if not 1 <= count <= MAX_INSTALLMENTS:
        raise DebtError(f"sisa kali harus 1 sampai {MAX_INSTALLMENTS}")
    if not 1 <= day <= 31:
        raise DebtError("tanggal bayar harus 1 sampai 31")
    name = match["name"].strip()
    if len(name) > NAME_LIMIT:
        raise DebtError(f"nama paling panjang {NAME_LIMIT} huruf")
    return name, principal, installment, count, day


def parse_debt(text):
    """(name, amount, due date or None) of a catat utang sentence."""
    from core.app.finance import FinanceError, parse_amount
    match = _DEBT.fullmatch(_SPACES.sub(" ", text.strip()))
    if not match:
        raise DebtError("tulis catat utang Supplier Uji 25jt jatuh tempo 15-01-2027")
    try:
        amount = parse_amount(match["amount"])
    except FinanceError as error:
        raise DebtError(str(error)) from None
    due = None
    if match["due"]:
        try:
            due = datetime.strptime(re.sub(r"[/.]", "-", match["due"]), "%d-%m-%Y").date()
        except ValueError:
            raise DebtError(f"tanggal jatuh tempo \"{match['due']}\" tidak terbaca, tulis 15-01-2027") from None
    name = match["name"].strip()
    if len(name) > NAME_LIMIT:
        raise DebtError(f"nama paling panjang {NAME_LIMIT} huruf")
    return name, amount, due


def parse_pay(text):
    """(what, name, amount or 'lunas' or None, wallet name or None) of a bayar angsuran / bayar utang sentence."""
    from core.app.finance import FinanceError, parse_amount
    match = _PAY.fullmatch(_SPACES.sub(" ", text.strip()))
    if not match:
        raise DebtError("tulis bayar angsuran Bank Uji dari Kas Toko, atau bayar utang Supplier Uji 10jt dari "
                        "Kas Toko")
    amount = match["amount"]
    if amount is not None and amount.casefold() != "lunas":
        try:
            amount = parse_amount(amount)
        except FinanceError as error:
            raise DebtError(str(error)) from None
    elif amount is not None:
        amount = "lunas"
    return match["what"].casefold(), match["name"].strip(), amount, match["wallet"]


def cancel_target(text):
    """('entry', number) or ('debt', name) of a batal utang sentence."""
    text = _SPACES.sub(" ", text.strip())
    match = _CANCEL_ENTRY.fullmatch(text)
    if match:
        return "entry", int(match["number"])
    match = _CANCEL_DEBT.fullmatch(text)
    if match:
        return "debt", match["name"].strip()
    raise DebtError("tulis batal utang U-3 (nomornya ada di balasan bayar), atau batal utang <nama>")
