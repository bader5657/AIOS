"""Laporan penjualan dan piutang (rencana No 10c, docs/business/laporan_penjualan.md).

Owner decisions 2026-12-10 (No 10): a sales report, what customers still owe
(piutang), due bills in the morning recap, and profit from the estimated HPP
(No 9), which only the Owner sees. Approved as the second of three proposals
after the first real order (P-0001).

- `laporan penjualan` covers this month (WIB); `laporan penjualan 11-2026`
  another month, `laporan penjualan bulan lalu`, or two days:
  `laporan penjualan 01-06-2026 30-06-2026`. Owner and Admins only.
- Sales count by the order's day; money in by the payment's day; goods
  handed over by the note's day. Cancelled orders are left out.
- Profit = sales minus pieces × HPP per piece as it is now (the cheaper of
  made here and bought ready-made). Products without a complete HPP are
  named and left out of the profit, never guessed.
- `piutang`: what each customer still owes, bills past due first. Owner and
  Admins only.

Pure functions; Sales (core/app/sales.py) reads the data in its transaction.
"""
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
import re

from core.app.goods_receipt_form import _date, rupiah
from core.app.product_units import rounded

BUDGET = 3800
MAX_DAYS = 366
MONTHS = ("Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober",
          "November", "Desember")
ONLY_DECIDERS = "Laporan penjualan dan piutang hanya untuk Owner dan Admin."
INVALID = ("Tulis: laporan penjualan (bulan ini), laporan penjualan 11-2026, laporan penjualan bulan lalu, "
           "atau laporan penjualan 01-06-2026 30-06-2026.")
_DAY = r"[0-9]{1,2}[-/.][0-9]{1,2}[-/.][0-9]{4}"
COMMAND = re.compile(
    r"laporan penjualan(?: (?:(?P<month>0?[1-9]|1[0-2])[-/](?P<year>[0-9]{4})|(?P<last>bulan lalu)|bulan ini"
    r"|(?P<start>" + _DAY + r")(?: s/?d | sampai | - | )(?P<end>" + _DAY + r")))?", re.IGNORECASE)


def is_report(text):
    return type(text) is str and " ".join(text.split()).casefold().startswith("laporan penjualan")


def is_receivables(text):
    return type(text) is str and " ".join(text.split()).casefold() in ("piutang", "laporan piutang")


def next_month(day):
    return (day.replace(day=1) + timedelta(days=32)).replace(day=1)


def previous_month(day):
    return (day.replace(day=1) - timedelta(days=1)).replace(day=1)


def period(text, today):
    """(start, end exclusive, title, whole month?) of a report command, or None when it cannot be read."""
    match = COMMAND.fullmatch(" ".join(text.split()))
    if match is None:
        return None
    if match["start"]:
        try:
            start, last = _date(match["start"]), _date(match["end"])
        except ValueError:
            return None
        if last < start or (last - start).days >= MAX_DAYS:
            return None
        return start, last + timedelta(days=1), f"{start:%d-%m-%Y} s/d {last:%d-%m-%Y}", False
    if match["month"]:
        year = int(match["year"])
        if not 2000 <= year <= 2100:
            return None
        start = date(year, int(match["month"]), 1)
    elif match["last"]:
        start = previous_month(today)
    else:
        start = today.replace(day=1)
    title, end = f"{MONTHS[start.month - 1]} {start.year}", next_month(start)
    if start.year == today.year and start.month == today.month:
        # This month so far: a day written ahead (pesanan, nota or bayar) has not happened yet.
        title += f" (sampai {today:%d-%m-%Y})"
        end = today + timedelta(days=1)
    return start, end, title, True


def _pieces(number):
    return f"{number:,}".replace(",", ".") + " pcs"


def _profit(value):
    return f"laba {rupiah(value)}" if value >= 0 else f"rugi {rupiah(-value)}"


def _limited(lines, rows, budget):
    """Add rows while they fit in the budget, then say how many are left out."""
    size = sum(len(line) + 1 for line in lines)
    for shown, row in enumerate(rows):
        if size + len(row) + 1 > budget:
            lines.append(f"... dan {len(rows) - shown} lainnya")
            return
        lines.append(row)
        size += len(row) + 1


def due_day(summary):
    return summary["order_date"] + timedelta(days=summary["tempo_days"])


def owed(summary):
    return max(Decimal(summary["total"]) - Decimal(summary["paid"]), Decimal(0))


def receivables_total(summaries, today):
    """(owed, owed past due) over every order."""
    open_rows = [s for s in summaries if owed(s) > 0]
    return (sum((owed(s) for s in open_rows), Decimal(0)),
            sum((owed(s) for s in open_rows if today > due_day(s)), Decimal(0)))


def build_report(title, lines, payments, handed, summaries, today, costs=None, before=None):
    """The report text.

    lines: sales_report_lines rows; payments: (method, total, count); handed: (notes, pieces);
    summaries: sales_summaries rows (for piutang now); costs: {product_id: HPP per piece} for the
    Owner, None for an Admin; before: the sales total of the month before, for a whole month.
    """
    orders = {}
    customers = defaultdict(lambda: {"orders": set(), "amount": Decimal(0)})
    products = defaultdict(lambda: {"pieces": 0, "amount": Decimal(0), "profit": Decimal(0), "known": True})
    for line in lines:
        orders[line["number"]] = line["direct"]
        customer = customers[(line["customer_id"], line["customer"], line["city"])]
        customer["orders"].add(line["number"])
        customer["amount"] += Decimal(line["amount"])
        product = products[(line["product_id"], line["product"])]
        product["pieces"] += line["pieces"]
        product["amount"] += Decimal(line["amount"])
        if costs is not None:
            cost = costs.get(line["product_id"])
            if cost is None:
                product["known"] = False
            else:
                product["profit"] += Decimal(line["amount"]) - rounded(Decimal(cost) * line["pieces"])
    total = sum((Decimal(line["amount"]) for line in lines), Decimal(0))
    direct = sum((Decimal(line["amount"]) for line in lines if line["direct"]), Decimal(0))
    text = [f"📊 Laporan penjualan {title}"]
    if not lines:
        text.append("Belum ada penjualan.")
    else:
        count = len(orders)
        direct_count = sum(1 for d in orders.values() if d)
        head = f"Penjualan: {rupiah(total)} dari {count} pesanan"
        if direct_count:
            head += f" ({direct_count} jual langsung {rupiah(direct)})"
        text.append(head)
    if before is not None:
        if before:
            change = (total - Decimal(before)) * 100 / Decimal(before)
            text.append(f"Bulan sebelumnya: {rupiah(before)} ("
                        + ("sama" if abs(change) < Decimal("0.5") else
                           f"{'naik' if change > 0 else 'turun'} {abs(change):.0f}%") + ")")
        else:
            text.append("Bulan sebelumnya: belum ada penjualan.")
    paid = sum((Decimal(row[1]) for row in payments), Decimal(0))
    text.append(f"Uang masuk: {rupiah(paid)}" + (" (" + ", ".join(f"{method} {rupiah(amount)}"
                                                                  for method, amount, _ in payments) + ")"
                                                   if payments else ""))
    notes, handed_pieces = handed
    text.append(f"Barang diserahkan: {_pieces(handed_pieces)} ({notes} nota)")
    if costs is not None and lines:
        known = [p for p in products.values() if p["known"]]
        unknown = sorted(name for (_, name), p in products.items() if not p["known"])
        if known:
            profit = sum((p["profit"] for p in known), Decimal(0))
            base = sum((p["amount"] for p in known), Decimal(0))
            share = f" ({abs(profit) * 100 / base:.0f}% dari penjualannya)" if base else ""
            text.append(f"{'Laba' if profit >= 0 else 'Rugi'} perkiraan: {rupiah(abs(profit))}{share}, "
                        "dari HPP perkiraan sekarang")
        if unknown:
            text.append("⚠️ Belum masuk hitungan laba (HPP belum lengkap): " + ", ".join(unknown) + ".")
    owing, late = receivables_total(summaries, today)
    text.append(f"💳 Piutang sekarang: {rupiah(owing)}" + (f", lewat jatuh tempo {rupiah(late)}" if late else "")
                + (". Rincian: piutang" if owing else ""))
    if lines:
        text.append("\nPer pelanggan:")
        rows = [f"- {name} ({city}): {rupiah(c['amount'])} · {len(c['orders'])} pesanan"
                for (_, name, city), c in sorted(customers.items(), key=lambda item: -item[1]["amount"])]
        _limited(text, rows, BUDGET - 600)
        text.append("\nPer produk:")
        rows = []
        for (_, name), p in sorted(products.items(), key=lambda item: -item[1]["amount"]):
            row = f"- {name}: {_pieces(p['pieces'])} · {rupiah(p['amount'])}"
            if costs is not None:
                row += f" · {_profit(p['profit'])}" if p["known"] else " · HPP belum lengkap"
            rows.append(row)
        _limited(text, rows, BUDGET)
    return "\n".join(text)


def build_receivables(summaries, today):
    """What each customer still owes: past due first, then the largest."""
    open_rows = [s for s in summaries if owed(s) > 0]
    if not open_rows:
        return "✅ Tidak ada piutang: semua pesanan sudah lunas."
    customers = defaultdict(list)
    for summary in open_rows:
        customers[(summary["customer_id"], summary["customer"], summary["city"])].append(summary)
    owing, late = receivables_total(summaries, today)
    text = [f"💳 Piutang {rupiah(owing)} dari {len(customers)} pelanggan"
            + (f", lewat jatuh tempo {rupiah(late)}" if late else "")]

    def order_text(summary):
        due = due_day(summary)
        days = (today - due).days
        when = (f"⚠️ lewat {days} hari" if days > 0 else "jatuh tempo hari ini" if days == 0 else
                f"jatuh tempo {due:%d-%m-%Y}")
        return f"P-{summary['number']:04d} {rupiah(owed(summary))} ({when})"

    def weight(item):
        rows = item[1]
        return (-sum((owed(s) for s in rows if today > due_day(s)), Decimal(0)),
                -sum((owed(s) for s in rows), Decimal(0)))

    rows = []
    for (_, name, city), orders in sorted(customers.items(), key=weight):
        orders = sorted(orders, key=due_day)
        shown = ", ".join(order_text(s) for s in orders[:4]) + (f", dan {len(orders) - 4} lainnya"
                                                                 if len(orders) > 4 else "")
        rows.append(f"- {name} ({city}): {rupiah(sum((owed(s) for s in orders), Decimal(0)))} · {shown}")
    _limited(text, rows, BUDGET)
    text.append("Rincian: pesanan P-7. Catat bayar: bayar P-7 <jumlah>.")
    return "\n".join(text)
