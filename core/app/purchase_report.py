"""Laporan pembelian: what was bought in a month (rencana No 8, first part).

Owner approved No 8 on 2026-12-09, modelled on the Owner's purchase Excel
(docs/business/sumber_data_pembelian.md). This first part reads only what
the bot records, the delivery notes; orders to the factory (PO), what is
still to come and the 50% down payment need PO records first and wait for
the Owner's decisions. The details below are proposed defaults in
docs/business/laporan_pembelian.md:
- `laporan pembelian` covers this month (WIB, by the day a note was saved);
  `laporan pembelian 11-2026` another month. Owner and Admins only.
- Totals per supplier (as listed in the supplier list, so spellings of one
  supplier count once) and per material, with the change from last month.
- A sheet size written the other way round (920x510 = 510x920) counts as
  the same material (Owner rule 2026-12-09).
- Lines without a price are named, not guessed, and left out of the totals.
- Cancelled delivery notes are left out.

Read only. Uses the goods-receipt transactions (same role); one transaction
per request.
"""
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import re

from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import _access
from core.app.goods_receipt_form import UNIT_LABELS, quantity_text, rupiah

COMMAND = re.compile(r"laporan pembelian(?: (0?[1-9]|1[0-2])[-/]([0-9]{4}))?", re.IGNORECASE)
DECIDERS = {"owner", "admin"}
WIB = timezone(timedelta(hours=7))
MESSAGE_BUDGET = 3800
MONTHS = ("Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober",
          "November", "Desember")
ONLY_DECIDERS = "Laporan pembelian hanya untuk Owner dan Admin."
INVALID = "Tulis: laporan pembelian (bulan ini) atau laporan pembelian 11-2026 (bulan lain)."
_SIZE = re.compile(r"(?<![0-9])([0-9]{2,5})x([0-9]{2,5})(?![0-9])")


def command_month(text, today):
    """(first day, first day of next month), 'invalid', or None for other text."""
    if type(text) is not str:
        return None
    plain = " ".join(text.split())
    if not plain.casefold().startswith("laporan pembelian"):
        return None
    match = COMMAND.fullmatch(plain)
    if match is None:
        return "invalid"
    month, year = (int(match.group(1)), int(match.group(2))) if match.group(1) else (today.month, today.year)
    if not 2000 <= year <= 2100:
        return "invalid"
    start = date(year, month, 1)
    return start, _next_month(start)


def _next_month(day):
    return (day.replace(day=1) + timedelta(days=32)).replace(day=1)


def _previous_month(day):
    return (day.replace(day=1) - timedelta(days=1)).replace(day=1)


def material_key(name, unit):
    """One key for a material whatever the order its sheet size is written in."""
    plain = " ".join(name.split()).casefold().replace("×", "x")
    plain = _SIZE.sub(lambda m: "x".join(sorted((m.group(1), m.group(2)), key=int)), plain)
    return plain, unit


def _money(value):
    return rupiah(value)


def _change(now, before):
    if not before:
        return ""
    percent = (Decimal(now) - Decimal(before)) / Decimal(before) * 100
    if abs(percent) < Decimal("0.5"):
        return " (sama dengan bulan lalu)"
    return f" ({'naik' if percent > 0 else 'turun'} {abs(percent):.0f}% dari bulan lalu {_money(before)})"


def summarize(lines):
    """Totals from purchase_lines rows: (notes, suppliers, materials, unpriced, total)."""
    notes, suppliers, materials, unpriced, total = set(), defaultdict(lambda: [set(), Decimal(0)]), {}, [], Decimal(0)
    for receipt_id, supplier, name, unit, qty, price, line_total in lines:
        notes.add(receipt_id)
        supplier_row = suppliers[supplier]
        supplier_row[0].add(receipt_id)
        key = material_key(name, unit)
        row = materials.setdefault(key, {"names": defaultdict(Decimal), "unit": unit, "qty": Decimal(0),
                                         "priced_qty": Decimal(0), "value": Decimal(0), "prices": []})
        row["names"][name] += qty
        row["qty"] += qty
        if price is None:
            unpriced.append((supplier, name, unit, qty))
            continue
        row["priced_qty"] += qty
        row["value"] += line_total
        row["prices"].append(price)
        supplier_row[1] += line_total
        total += line_total
    return notes, suppliers, materials, unpriced, total


def _material_lines(materials):
    shown = []
    for row in sorted(materials.values(), key=lambda r: (-r["value"], -r["qty"])):
        names = sorted(row["names"], key=lambda n: -row["names"][n])
        unit = row["unit"]
        text = f"- {names[0]}: {quantity_text(row['qty'], unit)}"
        if row["prices"]:
            average = (row["value"] / row["priced_qty"]).quantize(Decimal("1"))
            low, high = min(row["prices"]), max(row["prices"])
            text += f", {_money(row['value'])}, rata-rata {_money(average)}/{UNIT_LABELS[unit]}"
            if low != high:
                text += f" ({_money(low)}–{_money(high)})"
        else:
            text += ", harga belum ada"
        if len(names) > 1:
            text += f" (termasuk ditulis {', '.join(names[1:3])})"
        shown.append(text)
    return shown


def _pack(chat_id, lines):
    """Replies of at most MESSAGE_BUDGET characters, cut between lines."""
    replies, current = [], ""
    for line in lines:
        line = line if len(line) <= MESSAGE_BUDGET else line[:MESSAGE_BUDGET - 1] + "…"
        if current and len(current) + 1 + len(line) > MESSAGE_BUDGET:
            replies.append(Reply(chat_id, current))
            current = line.lstrip("\n")
        else:
            current = line if not current else current + "\n" + line
    replies.append(Reply(chat_id, current))
    return replies


class PurchaseReport:
    def __init__(self, transactions, today=None):
        self._transactions = transactions
        self._today = today or (lambda: datetime.now(WIB).date())

    def handle(self, actor, text):
        """Replies for `laporan pembelian`; None for any other text."""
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
            lines = tx.purchase_lines(start, end)
            before = tx.purchase_total(_previous_month(start), start)
        return _pack(actor.chat_id, report(start, lines, before))


def report(start, lines, before):
    """The report as text lines. Pure; no I/O."""
    label = f"{MONTHS[start.month - 1]} {start.year}"
    title = f"🧾 Laporan pembelian {label}"
    if not lines:
        tail = f" Bulan lalu {_money(before)}." if before else ""
        return [title, "Belum ada barang masuk yang tercatat." + tail]
    notes, suppliers, materials, unpriced, total = summarize(lines)
    body = [title, f"{len(notes)} surat jalan dari {len(suppliers)} supplier, total {_money(total)}"
            f"{_change(total, before)}."]
    if unpriced:
        body.append(f"⚠️ {len(unpriced)} barang tanpa harga, tidak ikut total (lihat di bawah).")
    body.append("\n🏭 Per supplier")
    for supplier, (receipts, value) in sorted(suppliers.items(), key=lambda p: (-p[1][1], p[0].casefold())):
        body.append(f"- {supplier}: {len(receipts)} surat jalan, {_money(value)}")
    body.append("\n📦 Per bahan")
    body += _material_lines(materials)
    if unpriced:
        body.append("\n⚠️ Tanpa harga (bila perlu: koreksi barang masuk, lalu catat ulang dengan harga)")
        for supplier, name, unit, qty in unpriced:
            body.append(f"- {name}: {quantity_text(qty, unit)} dari {supplier}")
    return body
