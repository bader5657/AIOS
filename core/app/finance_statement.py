"""Impor rekening koran BCA (rencana K1-b, docs/business/keuangan.md).

Pure: no database, no PDF library, no Telegram. The adapter turns the PDF into
text lines; this module reads the lines, checks them, and only then lets them
be saved.

Rules (Owner decisions 2026-12-11):
- Every mutation is kept as it is (business and personal money are split later).
- Nothing is saved unless the statement adds up: saldo awal + masuk - keluar =
  saldo akhir, and every balance that is printed matches the running balance.
  If not, the first line that does not match is shown and nothing is saved.
- Account numbers, customer numbers and reference numbers are masked before
  anything is kept or shown.
"""
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
import re

MAX_LINES = 5000
NOTE_LIMIT = 200
_MONEY = re.compile(r"(?<![\d.,])(?:\d{1,3}(?:,\d{3})+|\d{1,3})\.\d{2}(?!\d)")
_DATE_START = re.compile(r"^(\d{2})/(\d{2})(?:\s+(.*))?$")
_DB = re.compile(r"^\s*DB\b")
_CR_DB = re.compile(r"\b(CR|DB)\b")
_LONG_NUMBER = re.compile(r"\d{6,}")


class StatementError(Exception):
    """A statement that cannot be saved. `line` is the first line that does not fit (masked)."""

    def __init__(self, message, line=None):
        super().__init__(message)
        self.line = line


@dataclass
class Row:
    day: date
    kind: str  # "IN" (masuk) or "OUT" (keluar)
    amount: int
    note: str
    balance: int | None
    line: str  # the first line of the mutation, masked


@dataclass
class Statement:
    opening: int
    closing: int
    rows: list = field(default_factory=list)
    total_in: int = 0
    total_out: int = 0
    period_start: date | None = None
    period_end: date | None = None


def mask(text):
    """Digit runs of six or more (account, customer or reference numbers) become ***."""
    return _LONG_NUMBER.sub("***", text)


def _rupiah(raw):
    try:
        value = Decimal(raw.replace(",", ""))
    except (InvalidOperation, AttributeError):
        raise StatementError("angka tidak terbaca")
    if value != value.to_integral_value():
        raise StatementError("ada sen yang tidak nol; rekening ini belum didukung")
    return int(value)


def _clean(text):
    return " ".join(text.split())[:NOTE_LIMIT]


def parse(lines, year):
    """Rows and balances from the text lines of a statement, for the given year.

    Raises StatementError when a line cannot be read as a mutation or a balance.
    Lines without a date are the description of the mutation above them.
    """
    if type(year) is not int or not 2000 <= year <= 2100:
        raise StatementError("tahun tidak valid")
    lines = [line for line in lines if line and line.strip()]
    if len(lines) > MAX_LINES:
        raise StatementError("rekening terlalu panjang untuk satu impor")
    opening = closing = None
    rows = []
    for raw in lines:
        line = _clean(raw)
        upper = line.upper()
        match = _DATE_START.match(line)
        if match is None:
            if "SALDO AKHIR" in upper:
                closing = _balance_line(line)
            elif rows:
                rows[-1].note = _clean(f"{rows[-1].note} {mask(line)}")
            continue
        rest = match.group(3) or ""
        upper_rest = rest.upper()
        if upper_rest.startswith("SALDO AWAL"):
            opening = _balance_line(rest)
            continue
        if upper_rest.startswith("SALDO AKHIR"):
            closing = _balance_line(rest)
            continue
        rows.append(_mutation(match, rest, year, line))
    if opening is None:
        raise StatementError("saldo awal tidak terbaca")
    if not rows:
        raise StatementError("tidak ada mutasi yang terbaca")
    return opening, closing, rows


def _balance_line(text):
    amounts = _MONEY.findall(text)
    if not amounts:
        raise StatementError("saldo tidak terbaca", mask(text))
    return _rupiah(amounts[-1])


def _mutation(match, rest, year, line):
    dd, mm, _ = match.groups()
    try:
        day = date(year, int(mm), int(dd))
    except ValueError:
        raise StatementError("tanggal tidak valid", mask(line))
    amounts = list(_MONEY.finditer(rest))
    if not amounts:
        raise StatementError("jumlah mutasi tidak terbaca di baris ini", mask(line))
    first = amounts[0]
    amount = _rupiah(first.group())
    if amount <= 0:
        raise StatementError("jumlah mutasi tidak boleh nol", mask(line))
    tail = rest[first.end():]
    before = rest[:first.start()]
    if _DB.match(tail):
        kind = "OUT"
    else:
        marker = _CR_DB.search(before)
        if marker is None or marker.group(1) != "CR":
            raise StatementError("masuk atau keluar tidak jelas di baris ini", mask(line))
        kind = "IN"
    balance = _rupiah(amounts[1].group()) if len(amounts) > 1 else None
    note = _clean(mask(_MONEY.sub(" ", _DB.sub(" ", rest))))
    return Row(day, kind, amount, note, balance, mask(line))


def check(opening, closing, rows):
    """Adds up the statement. Raises StatementError with the first line that does not match."""
    running = opening
    for row in rows:
        running += row.amount if row.kind == "IN" else -row.amount
        if row.balance is not None and row.balance != running:
            raise StatementError(
                f"saldo tidak cocok di baris ini (selisih Rp{abs(row.balance - running):,})".replace(",", "."),
                row.line)
    if closing is None:
        printed = [row.balance for row in rows if row.balance is not None]
        if not printed:
            raise StatementError("saldo akhir tidak terbaca")
        closing = printed[-1]
    if running != closing:
        raise StatementError(
            f"saldo akhir tidak cocok (selisih Rp{abs(closing - running):,})".replace(",", "."))
    return closing


def build(lines, year):
    """A checked Statement from text lines, or StatementError."""
    opening, closing, rows = parse(lines, year)
    closing = check(opening, closing, rows)
    statement = Statement(opening=opening, closing=closing, rows=rows)
    statement.total_in = sum(row.amount for row in rows if row.kind == "IN")
    statement.total_out = sum(row.amount for row in rows if row.kind == "OUT")
    statement.period_start = min(row.day for row in rows)
    statement.period_end = max(row.day for row in rows)
    return statement
