"""Ekspor Excel: goods received and stock as an .xlsx file (rencana F4).

Owner approved F4 on 2026-12-09; the details below are the proposed defaults
in docs/business/ekspor_excel.md, open to the Owner's changes:
- `ekspor` sends this month's (WIB) goods received, one row per delivery-note
  line, and today's stock; `ekspor 11-2026` sends another month.
- Purchase prices are in it, so only the Owner and Admins may ask.
- Cancelled notes stay in the file, marked "dibatalkan", so the file matches
  the paper; their lines are left out of the totals.

Read only. Uses the goods-receipt transactions (same role); one transaction
per request.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import re

from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import _access
from core.app.goods_receipt_form import UNIT_LABELS
from core.app.xlsx import workbook

COMMAND = re.compile(r"ekspor(?: (0?[1-9]|1[0-2])[-/]([0-9]{4}))?", re.IGNORECASE)
DECIDERS = {"owner", "admin"}
WIB = timezone(timedelta(hours=7))
MAX_LINES = 20000
MONTHS = ("Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober",
          "November", "Desember")
ONLY_DECIDERS = "Ekspor hanya untuk Owner dan Admin, karena berisi harga beli."
INVALID = "Tulis: ekspor (bulan ini) atau ekspor 11-2026 (bulan lain)."
RECEIPT_HEADER = ("Tanggal SJ", "Dicatat", "Jam", "Supplier", "No. Surat Jalan", "Bahan", "Jumlah", "Satuan",
                  "Coli", "Isi per coli", "Harga satuan", "Total", "Status")
RECEIPT_WIDTHS = (12, 12, 7, 28, 18, 30, 12, 8, 7, 11, 13, 15, 12)
STOCK_HEADER = ("Bahan", "Stok", "Satuan")
STOCK_WIDTHS = (34, 14, 8)


@dataclass(frozen=True)
class Document:
    """A file to send: name, bytes and a caption."""
    chat_id: int
    filename: str
    data: bytes
    caption: str


def command_month(text, today):
    """(first day, first day of next month) for an export command, 'invalid', or None."""
    if type(text) is not str:
        return None
    plain = " ".join(text.split())
    if not plain.casefold().startswith("ekspor") or (len(plain) > 6 and plain[6] != " "):
        return None
    match = COMMAND.fullmatch(plain)
    if match is None:
        return "invalid"
    month, year = (int(match.group(1)), int(match.group(2))) if match.group(1) else (today.month, today.year)
    if not 2000 <= year <= 2100:
        return "invalid"
    start = date(year, month, 1)
    return start, (start + timedelta(days=32)).replace(day=1)


def _receipt_rows(lines):
    rows, total, notes = [], 0, set()
    for receipt_id, document_date, saved, supplier, number, name, qty, unit, colly, per, price, line_total, cancelled in lines:
        local = saved.astimezone(WIB)
        rows.append([document_date, local.date(), local.strftime("%H:%M"), supplier, number, name, qty,
                     UNIT_LABELS.get(unit, unit), colly or None, per, price, line_total,
                     "dibatalkan" if cancelled else None])
        if not cancelled:
            notes.add(receipt_id)
            total += line_total or 0
    return rows, total, len(notes)


class GoodsExport:
    def __init__(self, transactions, today=None):
        self._transactions = transactions
        self._today = today or (lambda: datetime.now(WIB).date())

    def handle(self, actor, text):
        """Replies (Reply or Document) for `ekspor`; None for any other text."""
        month = command_month(text, self._today())
        if month is None:
            return None
        if not _private(actor):
            chat = getattr(actor, "chat_id", None)
            return [Reply(chat, DENIED)] if type(chat) is int else []
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None:
                return [Reply(actor.chat_id, DENIED)]
            if access[0] not in DECIDERS:
                return [Reply(actor.chat_id, ONLY_DECIDERS)]
            if month == "invalid":
                return [Reply(actor.chat_id, INVALID)]
            start, end = month
            lines = tx.export_lines(start, end, MAX_LINES + 1)
            stock = tx.stock()
        if len(lines) > MAX_LINES:
            return [Reply(actor.chat_id, f"Terlalu banyak baris (lebih dari {MAX_LINES:,}) untuk satu file."
                                         .replace(",", "."))]
        rows, total, notes = _receipt_rows(lines)
        label = f"{MONTHS[start.month - 1]} {start.year}"
        data = workbook((
            ("Barang masuk", RECEIPT_HEADER, rows, RECEIPT_WIDTHS),
            ("Stok", STOCK_HEADER, [[name, qty, UNIT_LABELS.get(unit, unit)] for name, qty, unit in stock],
             STOCK_WIDTHS),
        ))
        amount = f"{int(total):,}".replace(",", ".")
        caption = (f"Barang masuk {label}: {notes} surat jalan, total Rp{amount} "
                   "(tanpa yang dibatalkan). Lembar Stok: stok saat ini.")
        if not rows:
            caption = f"Belum ada barang masuk di {label}. Lembar Stok: stok saat ini."
        return [Document(actor.chat_id, f"aios-barang-masuk-{start.year}-{start.month:02d}.xlsx", data, caption)]
