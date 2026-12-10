"""HPP perkiraan (rencana No 9, docs/business/hpp.md).

Owner decisions 2026-12-10:
- Materials at their last price: a sheet at its newest PO price (else its
  last delivery-note price), anything else at its last delivery-note price.
- Work: a daily wage divided by the pieces made in a day (the pond operator:
  Rp135.000 a day he comes in); monthly costs (electricity Rp1.000.000)
  divided by the working days (20) and by the same pieces a day.
- A product bought ready-made has a buy price; the bot compares it with
  making it.
- Only the Owner sees the costs, the HPP and the profit.
These are estimates until production is recorded (No 10).

`biaya` lists the costs; `biaya Pond: 135.000 per hari`,
`biaya Listrik: 1.000.000 per bulan` (20 working days unless
`... per bulan 26 hari`) set one, `biaya Pond: 0` removes it.
"""
from decimal import ROUND_HALF_UP, Decimal
import re

from core.app.goods_receipt_form import _price, quantity_text, rupiah
from core.app.order_receipts import sheet_key

DEFAULT_DAYS = 20
NAME_LIMIT = 40
COMMAND = re.compile(r"biaya\b", re.IGNORECASE)
_SETTING = re.compile(r"(?P<amount>[^ ]+)(?: per (?P<period>hari|bulan)(?: (?P<days>[0-9]{1,2}) hari)?)?",
                      re.IGNORECASE)
HOW = ("Atur biaya: biaya <nama>: <jumlah> per hari, mis. \"biaya Pond: 135.000 per hari\" (upah per hari "
       "masuk), atau per bulan, mis. \"biaya Listrik: 1.000.000 per bulan\" (dibagi 20 hari kerja; "
       "tulis \"per bulan 26 hari\" untuk jumlah hari lain).\n"
       "Hapus biaya: biaya <nama>: 0\n"
       "Di form produk, tulis pekerjaan harian di bagian Kerja, mis. \"Pond; 2.000 per hari\" "
       "(berapa pcs selesai sehari). Biaya per bulan dibagi otomatis.")
INVALID = ("Perintah biaya tidak bisa dibaca. Tulis: biaya <nama>: <jumlah> per hari, atau per bulan, "
           "mis. \"biaya Pond: 135.000 per hari\". 0 untuk menghapus.")


def _key(name):
    return " ".join(str(name).split()).casefold()


def command_kind(text):
    """'costs', 'cost', 'hpp' or None."""
    if type(text) is not str:
        return None
    plain = " ".join(text.split())
    if plain.casefold() == "biaya":
        return "costs"
    if plain.casefold() == "hpp":
        return "hpp"
    if COMMAND.match(plain) and ":" in plain:
        return "cost"
    return None


def parse_cost(text):
    """(name, amount, per_month, days) from `biaya <nama>: <jumlah> per hari|bulan [N hari]`; amount 0 removes."""
    plain = " ".join(text.split())
    name, _, value = plain[len("biaya"):].rpartition(":")
    name, value = name.strip(), value.strip()
    match = _SETTING.fullmatch(value)
    if not name or len(name) > NAME_LIMIT or match is None:
        raise ValueError("unreadable")
    if re.fullmatch(r"0+", match["amount"]):
        return name, Decimal(0), None, None
    amount = _price(match["amount"])
    if amount <= 0 or match["period"] is None:
        raise ValueError("amount and period required")
    per_month = match["period"].casefold() == "bulan"
    if not per_month and match["days"]:
        raise ValueError("days only for a month")
    days = (int(match["days"]) if match["days"] else DEFAULT_DAYS) if per_month else None
    if days is not None and not 1 <= days <= 31:
        raise ValueError("days")
    return name, amount, per_month, days


def rate_text(rate):
    _, name, amount, per_month, days = rate
    if per_month:
        return f"- {name}: {rupiah(amount)} per bulan ({days} hari kerja)"
    return f"- {name}: {rupiah(amount)} per hari"


def prices(receipt_prices, order_prices):
    """A lookup (name, unit) -> (price, where) for the last price of a material.

    receipt_prices: (name, unit, price, day, supplier); order_prices: (material name,
    supplier, price, day), newest first.
    """
    by_name = {(_key(name), unit): (price, f"surat jalan {day:%d-%m-%Y}")
               for name, unit, price, day, _ in receipt_prices}
    by_sheet = {}
    for name, _, price, day in order_prices:
        key = sheet_key(name)
        if key is not None and key not in by_sheet:
            by_sheet[key] = (price, f"PO {day:%d-%m-%Y}")

    def lookup(name, unit):
        if unit == "sheet" and sheet_key(name) in by_sheet:
            return by_sheet[sheet_key(name)]
        return by_name.get((_key(name), unit))
    return lookup


def _count(number):
    return f"{number:,}".replace(",", ".")


def profit_text(profit):
    """`Laba Rp1.000`, or `Rugi Rp387` when the cost is above the sale price."""
    return f"Laba: {money(profit)}" if profit >= 0 else f"Rugi: {money(-profit)}"


def _rounded(value):
    """Each row is rounded to whole rupiah so the shown rows add up to the total."""
    return value.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def money(value):
    return rupiah(Decimal(value).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def hpp(lines, work, rates, lookup):
    """The estimated cost of one piece made here.

    lines: (product_id, line_number, material, unit, out_count, qty_per_piece);
    work: (product_id, line_number, rate name, rate_id, pieces_per_day);
    rates: (rate_id, name, amount, per_month, days). Returns
    {'rows': [text], 'total': Decimal, 'missing': [material], 'work': bool}.
    """
    rows, total, missing = [], Decimal(0), []
    for _, _, name, unit, out_count, qty in lines:
        amount = Decimal(1) / out_count if out_count is not None else Decimal(qty)
        found = lookup(name, unit)
        shown = quantity_text(amount.quantize(Decimal("0.0001")).normalize(), unit)
        if found is None:
            missing.append(name)
            rows.append(f"- {name}: {shown} × harga belum ada")
            continue
        price, where = found
        cost = _rounded(amount * Decimal(price))
        total += cost
        rows.append(f"- {name}: {shown} × {rupiah(price)} ({where}) = {money(cost)}")
    by_id = {rate[0]: rate for rate in rates}
    daily = [row for row in work if row[3] in by_id]
    for _, _, name, rate_id, pieces in daily:
        cost = _rounded(Decimal(by_id[rate_id][2]) / pieces)
        total += cost
        rows.append(f"- {name}: {rupiah(by_id[rate_id][2])} ÷ {_count(pieces)} pcs = {money(cost)}")
    if daily:
        pieces = min(row[4] for row in daily)
        for _, name, amount, per_month, days in rates:
            if per_month:
                cost = _rounded(Decimal(amount) / days / pieces)
                total += cost
                rows.append(f"- {name}: {rupiah(amount)} ÷ {days} hari ÷ {_count(pieces)} pcs = {money(cost)}")
    return {"rows": rows, "total": total, "missing": missing, "work": bool(daily)}


def summary(cost, sale_price, buy_price, made):
    """The HPP lines under a product for the Owner. made: whether it has materials or work."""
    text = []
    if made:
        text.append("HPP per pcs (perkiraan):")
        text += cost["rows"]
        total = money(cost["total"])
        text.append(("Total HPP sementara: " if cost["missing"] else "Total HPP: ") + total)
        if cost["missing"]:
            text.append("⚠️ Harga belum ada untuk: " + ", ".join(cost["missing"]) + ".")
        if not cost["work"]:
            text.append("⚠️ Upah dan listrik belum dihitung: isi bagian Kerja (mis. \"Pond; 2.000 per hari\").")
    if made and cost["missing"]:
        text.append("Laba dan perbandingan beli jadi muncul setelah semua harga bahan ada.")
        return text
    base = cost["total"] if made else buy_price
    if made and buy_price is not None:
        difference = Decimal(buy_price) - cost["total"]
        if difference >= 0:
            text.append(f"Beli jadi {rupiah(buy_price)}: bikin sendiri lebih murah {money(difference)} per pcs.")
        else:
            text.append(f"Beli jadi {rupiah(buy_price)}: beli lebih murah {money(-difference)} per pcs.")
            base = Decimal(buy_price)
    if not made and buy_price is not None:
        text.append(f"HPP per pcs: {rupiah(buy_price)} (beli jadi).")
    if sale_price is not None and base is not None:
        profit = Decimal(sale_price) - Decimal(base)
        share = (profit * 100 / Decimal(sale_price)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        text.append(profit_text(profit) + f" per pcs ({abs(share)}% dari harga jual).")
    return text
