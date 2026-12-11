"""Membaca PDF e-Statement BCA (rencana K1-b, docs/business/keuangan.md).

Owner decisions 2026-12-11: the January–November 2026 history of the one
BCA account (used for business and personal money, a "campuran" wallet)
comes from the monthly e-Statement PDFs, sent to the bot without a
password. Finance stays on this server: the PDF is read here, in memory,
never stored as a file and never sent to any AI.

A statement is only accepted when its own figures add up: every row with a
printed balance follows from the one before, and the opening balance, the
credit and debit totals (and their counts) and the closing balance in the
summary agree with the rows read. Anything else is refused with the reason,
so a misread PDF never becomes money records.

The PDF's text is read by `core.adapters.pdf_text`; this module only
reads the lines. Amounts are kept in cents here (the bank prints two decimals); the finance
records are whole rupiah, rounded by the caller.
"""
from dataclasses import dataclass, field
from datetime import date
import re

MAX_BYTES = 5 * 1024 * 1024
MAX_PAGES = 60
MAX_ROWS = 3000
MONTHS = {"JANUARI": 1, "FEBRUARI": 2, "MARET": 3, "APRIL": 4, "MEI": 5, "JUNI": 6, "JULI": 7,
          "AGUSTUS": 8, "SEPTEMBER": 9, "OKTOBER": 10, "NOVEMBER": 11, "DESEMBER": 12}

_MONEY = r"\d{1,3}(?:,\d{3})*\.\d{2}"
_PERIOD = re.compile(r"PERIODE\s*:?\s*(?P<month>[A-Z]+)\s+(?P<year>20\d{2})\b")
_ACCOUNT = re.compile(r"NO\.?\s*REKENING\s*:?\s*(?P<number>[0-9][0-9 -]{5,20}[0-9])")
_CURRENCY = re.compile(r"MATA\s+UANG\s*:?\s*(?P<code>[A-Z]{3})\b")
_ROW = re.compile(r"(?P<day>\d{2})/(?P<month>\d{2})\s+(?P<text>.*?)\s*"
                  r"(?P<amount>" + _MONEY + r")(?:\s*(?P<side>DB|CR))?"
                  r"(?:\s+(?P<balance>-?" + _MONEY + r"))?$")
_OPENING_ROW = re.compile(r"(?P<day>\d{2})/(?P<month>\d{2})\s+SALDO\s+AWAL\s+(?P<amount>-?" + _MONEY + r")$")
_SUMMARY = re.compile(r"(?P<label>SALDO\s+AWAL|MUTASI\s+CR|MUTASI\s+DB|SALDO\s+AKHIR)\s*:\s*"
                      r"(?P<amount>-?" + _MONEY + r")(?:\s+(?P<count>\d{1,5}))?")
_HEADER = re.compile(r"TANGGAL\s+KETERANGAN\b")
_PAGE_BREAK = re.compile(r"BERSAMBUNG\s+KE\s+HALAMAN|^HALAMAN\s*:", re.IGNORECASE)
# The bank's "Poket Rupiah Menabung" part of the same account: its own opening and running balance.
_POCKET = re.compile(r"POKET\s+RUPIAH\s+MENABUNG")
POCKET_TAG = "[Poket] "  # put in front of the note of every pocket row, so they can be told apart later


class StatementError(ValueError):
    """The file is not a readable BCA e-Statement; the text says why, in plain words."""


@dataclass(frozen=True)
class Row:
    day: date
    kind: str  # IN or OUT
    cents: int
    text: str
    balance: int = None  # cents, when printed on the row
    pocket: bool = False  # True for a row of the Poket Rupiah Menabung part


@dataclass(frozen=True)
class Statement:
    year: int
    month: int
    account_tail: str  # last four digits only
    opening: int  # cents
    closing: int
    credit: int
    debit: int
    rows: tuple = field(default=())

    @property
    def start(self):
        return date(self.year, self.month, 1)


def _cents(text):
    negative = text.startswith("-")
    whole, decimals = text.lstrip("-").replace(",", "").split(".")
    value = int(whole) * 100 + int(decimals)
    return -value if negative else value


def parse_statement(lines):
    """The Statement in these text lines, checked against its own summary; StatementError otherwise."""
    lines = [" ".join(str(line).split()) for line in lines]
    text = "\n".join(lines).upper()
    period = _PERIOD.search(text)
    if "BCA" not in text and "REKENING TAHAPAN" not in text and "REKENING GIRO" not in text:
        raise StatementError("ini bukan e-Statement BCA")
    if period is None or period["month"] not in MONTHS:
        raise StatementError("periode (bulan dan tahun) e-Statement tidak terbaca")
    currency = _CURRENCY.search(text)
    if currency is not None and currency["code"] != "IDR":
        raise StatementError("hanya rekening rupiah (IDR) yang bisa diimpor")
    year, month = int(period["year"]), MONTHS[period["month"]]
    account = _ACCOUNT.search(text)
    tail = re.sub(r"\D", "", account["number"])[-4:] if account else ""

    summary, openings, rows, current = {}, {}, [], None
    section = "UTAMA"  # the account itself; "POKET" after the Poket Rupiah Menabung heading
    in_table = False
    for raw in lines:
        line = raw.upper()
        found = _SUMMARY.search(line)
        if found and (":" in line) and not _ROW.match(line):
            label = " ".join(found["label"].split())
            summary.setdefault(label, (_cents(found["amount"]), found["count"]))
            in_table, current = False, None
            continue
        if _POCKET.search(line):
            section, in_table, current = "POKET", True, None
            continue
        if _HEADER.search(line):
            in_table, current = True, None
            continue
        if _PAGE_BREAK.search(line):
            in_table, current = False, None
            continue
        if not in_table or not line:
            continue
        match = _OPENING_ROW.match(line)
        if match:
            # First opening row of each part only: the printed opening of the account, and of the pocket.
            openings.setdefault(section, _cents(match["amount"]))
            current = None
            continue
        match = _ROW.match(line)
        if match:
            day_month = int(match["month"])
            if day_month != month:
                raise StatementError(f"tanggal {match['day']}/{match['month']} bukan bulan periode e-Statement")
            try:
                day = date(year, month, int(match["day"]))
            except ValueError:
                raise StatementError(f"tanggal {match['day']}/{match['month']} tidak ada") from None
            current = {"day": day, "kind": "OUT" if match["side"] == "DB" else "IN",
                       "cents": _cents(match["amount"]), "text": [(raw if len(raw) == len(line) else line)[match.start("text"):match.end("text")]],
                       "balance": _cents(match["balance"]) if match["balance"] else None,
                       "pocket": section == "POKET"}
            rows.append(current)
            if len(rows) > MAX_ROWS:
                raise StatementError(f"lebih dari {MAX_ROWS} transaksi dalam satu e-Statement")
            continue
        if current is not None and len(" ".join(current["text"])) < 400:
            current["text"].append(raw.strip())

    for label in ("SALDO AWAL", "MUTASI CR", "MUTASI DB", "SALDO AKHIR"):
        if label not in summary:
            raise StatementError(f"ringkasan \"{label}\" di akhir e-Statement tidak terbaca")
    opening, closing = summary["SALDO AWAL"][0], summary["SALDO AKHIR"][0]
    if openings.get("UTAMA") is not None and openings["UTAMA"] != opening:
        raise StatementError("saldo awal di tabel dan di ringkasan berbeda")
    if any(row["pocket"] for row in rows) and "POKET" not in openings:
        raise StatementError("saldo awal Poket Rupiah Menabung tidak terbaca")
    credit = sum(row["cents"] for row in rows if row["kind"] == "IN")
    debit = sum(row["cents"] for row in rows if row["kind"] == "OUT")
    for label, total, kind in (("MUTASI CR", credit, "IN"), ("MUTASI DB", debit, "OUT")):
        expected, count = summary[label]
        if total != expected:
            raise StatementError(f"jumlah {label} hasil baca ({_show(total)}) tidak sama dengan ringkasan "
                                 f"({_show(expected)}, selisih {_show(expected - total)})"
                                 + _hint(rows, kind, abs(expected - total)))
        if count is not None and int(count) != sum(1 for row in rows if row["kind"] == kind):
            raise StatementError(f"banyaknya transaksi {label} hasil baca tidak sama dengan ringkasan")
    if opening + credit - debit != closing:
        raise StatementError(f"saldo awal + mutasi masuk - mutasi keluar = {_show(opening + credit - debit)}, "
                             f"padahal saldo akhir {_show(closing)} (selisih {_show(closing - opening - credit + debit)})")
    # Each part keeps its own running balance: the pocket prints its own balance on its rows.
    running = {"UTAMA": openings.get("UTAMA", opening), "POKET": openings.get("POKET", 0)}
    for row in rows:
        part = "POKET" if row["pocket"] else "UTAMA"
        running[part] += row["cents"] if row["kind"] == "IN" else -row["cents"]
        if row["balance"] is not None and row["balance"] != running[part]:
            where = " Poket Rupiah Menabung" if row["pocket"] else ""
            raise StatementError(f"saldo{where} pada transaksi tanggal {row['day']:%d-%m} "
                                 f"({' '.join(row['text'])[:40]}) tertulis {_show(row['balance'])}, "
                                 f"hitungan {_show(running[part])} "
                                 f"(selisih {_show(row['balance'] - running[part])}); "
                                 "ini baris pertama yang tidak cocok")
    return Statement(year, month, tail, opening, closing, credit, debit,
                     tuple(Row(row["day"], row["kind"], row["cents"],
                               (POCKET_TAG if row["pocket"] else "") + " ".join(" ".join(row["text"]).split()),
                               row["balance"], row["pocket"]) for row in rows))


def _hint(rows, kind, difference):
    """Rows whose amount equals the difference, so a double count can be spotted. Digits are masked."""
    same = [row for row in rows if row["kind"] == kind and row["cents"] == difference]
    if not same:
        return ""
    shown = "; ".join(f"{row['day']:%d-%m} {'Poket' if row['pocket'] else 'utama'}: "
                      f"{re.sub(r'\\d', '#', ' '.join(' '.join(row['text']).split()))[:40]}" for row in same[:3])
    return f". Baris dengan nilai sama dengan selisih: {shown}"


def _show(cents):
    whole, rest = divmod(abs(cents), 100)
    return ("-" if cents < 0 else "") + "Rp" + f"{whole:,}".replace(",", ".") + (f",{rest:02d}" if rest else "")

