"""Ekspor Excel: goods received and stock as an .xlsx file (rencana F4).

Owner approved F4 on 2026-12-09; the details below are the proposed defaults
in docs/business/ekspor_excel.md, open to the Owner's changes:
- `ekspor` sends this month's (WIB) goods received, one row per delivery-note
  line, and today's stock; `ekspor 11-2026` sends another month.
- Purchase prices are in it, so only the Owner and Admins may ask.
- Cancelled notes stay in the file, marked "dibatalkan", so the file matches
  the paper; their lines are left out of the totals.

Rencana 8f (Owner approved 2026-12-10): `ekspor` sends one workbook with
formulas, like the Owner's own purchase workbook: Rekap, PO, EF, SF, Dokumen
DP, Barang masuk, Stok, Riwayat PO and Rekap bulan
(core/app/purchase_workbook.py). One sheet on its own: `ekspor stok`,
`ekspor barang masuk [bulan]`, `ekspor po [bulan]`, `ekspor harga`.

Read only. Uses the goods-receipt transactions (same role); one transaction
per request.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import re

from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import _access
from core.app.goods_receipt_form import UNIT_LABELS
from core.app import purchase_workbook as sheets
from core.app.xlsx import workbook

COMMAND = re.compile(r"ekspor(?: (stok|barang masuk|po|harga))?(?: (0?[1-9]|1[0-2])[-/]([0-9]{4}))?",
                     re.IGNORECASE)
PARTS = {"stok": "stock", "barang masuk": "receipts", "po": "orders", "harga": "prices"}
DECIDERS = {"owner", "admin"}
WIB = timezone(timedelta(hours=7))
MAX_LINES = 20000
MONTHS = ("Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober",
          "November", "Desember")
ONLY_DECIDERS = "Ekspor hanya untuk Owner dan Admin, karena berisi harga beli."
INVALID = ("Tulis: ekspor (semua lembar bulan ini), ekspor 11-2026 (bulan lain), atau satu lembar: "
           "ekspor stok, ekspor barang masuk, ekspor po, ekspor harga.")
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


def command(text, today):
    """(part, first day, first day of next month) for an export command, 'invalid', or None.

    part: 'all', 'stock', 'receipts', 'orders' or 'prices'.
    """
    if type(text) is not str:
        return None
    plain = " ".join(text.split())
    if not plain.casefold().startswith("ekspor") or (len(plain) > 6 and plain[6] != " "):
        return None
    match = COMMAND.fullmatch(plain)
    if match is None:
        return "invalid"
    part = PARTS[match.group(1).casefold()] if match.group(1) else "all"
    if match.group(2) and part in ("stock", "prices"):
        return "invalid"  # stock and prices are always as of now
    month, year = (int(match.group(2)), int(match.group(3))) if match.group(2) else (today.month, today.year)
    if not 2000 <= year <= 2100:
        return "invalid"
    start = date(year, month, 1)
    return part, start, (start + timedelta(days=32)).replace(day=1)


def command_month(text, today):
    """None unless the text is an export command (used to route messages)."""
    return command(text, today)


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
        month = command(text, self._today())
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
            part, start, end = month
            data = self._read(tx, part, start, end)
        if data is None:
            return [Reply(actor.chat_id, f"Terlalu banyak baris (lebih dari {MAX_LINES:,}) untuk satu file."
                                         .replace(",", "."))]
        return [self._document(actor.chat_id, part, start, data)]

    @staticmethod
    def _read(tx, part, start, end):
        """What the asked sheets need, read in one transaction; None when too many rows."""
        data = {}
        if part in ("all", "receipts"):
            data["receipts"] = tx.export_lines(start, end, MAX_LINES + 1)
        if part in ("all", "stock"):
            data["stock"] = tx.stock()
        orders = tx.orders_ready()  # PO sheets only once migration 0018 is applied
        if part == "orders" or (part == "all" and orders):
            data["orders"] = tx.export_orders(start, end, MAX_LINES + 1) if orders else []
        if part == "all" and orders:
            data["history"] = tx.export_orders(None, None, MAX_LINES + 1)
        if part == "prices":
            data["prices"] = (tx.last_prices(), tx.order_prices() if orders else [])
        if any(len(data.get(key, ())) > MAX_LINES for key in ("receipts", "orders", "history")):
            return None
        return data

    def _document(self, chat_id, part, start, data):
        label = f"{MONTHS[start.month - 1]} {start.year}"
        month = f"{start.year}-{start.month:02d}"
        today = self._today()
        built, caption = [], []
        if "receipts" in data:
            rows, total, notes = _receipt_rows(data["receipts"])
            built.append(("Barang masuk", RECEIPT_HEADER, rows, RECEIPT_WIDTHS))
            caption.append(f"Barang masuk {label}: {notes} surat jalan, Rp{_amount(total)} (tanpa yang dibatalkan)."
                           if rows else f"Belum ada barang masuk di {label}.")
        if "orders" in data:
            lines = data["orders"]
            live = [line for line in lines if not line["cancelled"]]
            value = sum((line["quantity"] * line["unit_price"] for line in live if line["unit_price"] is not None), 0)
            caption.insert(0, f"PO {label}: {len({line['order_id'] for line in live})} PO, Rp{_amount(value)}."
                           if live else f"Belum ada PO di {label}.")
            po = ("PO", sheets.ORDER_HEADER, sheets.order_rows(lines), sheets.ORDER_WIDTHS)
            if part == "orders":
                built.append(po)
            else:
                built[:0] = [
                    ("Rekap", sheets.REKAP_HEADER, sheets.rekap_rows(lines), sheets.REKAP_WIDTHS), po,
                    ("EF", sheets.ORDER_HEADER, sheets.order_rows([x for x in lines if x["category"] == "EF"]),
                     sheets.ORDER_WIDTHS),
                    ("SF", sheets.ORDER_HEADER, sheets.order_rows([x for x in lines if x["category"] == "SF"]),
                     sheets.ORDER_WIDTHS),
                    ("Dokumen DP", sheets.DOCUMENT_HEADER, sheets.document_rows(lines), sheets.DOCUMENT_WIDTHS)]
        if "stock" in data:
            built.append(("Stok", STOCK_HEADER,
                          [[name, qty, UNIT_LABELS.get(unit, unit)] for name, qty, unit in data["stock"]],
                          STOCK_WIDTHS))
            caption.append(f"Stok saat ini: {len(data['stock'])} bahan.")
        if "history" in data:
            built += [("Riwayat PO", sheets.ORDER_HEADER, sheets.order_rows(data["history"]), sheets.ORDER_WIDTHS),
                      ("Rekap bulan", sheets.MONTH_HEADER, sheets.month_rows(data["history"]), sheets.MONTH_WIDTHS)]
        if "prices" in data:
            rows = sheets.price_rows(*data["prices"], UNIT_LABELS)
            built.append(("Harga", sheets.PRICE_HEADER, rows, sheets.PRICE_WIDTHS))
            caption.append(f"Harga terakhir: {len(rows)} baris (surat jalan dan PO).")
        names = {"all": f"aios-rekap-{month}", "receipts": f"aios-barang-masuk-{month}", "orders": f"aios-po-{month}",
                 "stock": f"aios-stok-{today.isoformat()}", "prices": f"aios-harga-{today.isoformat()}"}
        if part == "all" and "orders" in data:
            caption.append("Angka yang berumus ikut berubah bila Anda mengubah angka di Excel.")
        return Document(chat_id, names[part] + ".xlsx", workbook(built), " ".join(caption))


def _amount(value):
    return f"{int(value):,}".replace(",", ".")
