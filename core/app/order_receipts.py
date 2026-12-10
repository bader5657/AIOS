"""Surat jalan dicocokkan dengan PO (rencana No 8, langkah 8d, migration 0021).

Owner decisions 2026-12-09 (docs/business/laporan_pembelian.md):
- Each sheet on a delivery note is matched to the oldest open PO line of the
  same supplier with the same category, size (either way round) and
  grammage. Cancelled (0019) and closed (0020) POs are never matched.
- Production is never exact, usually 100-200 sheets over. More than ordered
  is Lengkap ("lebih X lembar"); up to TOLERANCE sheets short is Lengkap
  ("kurang X lembar"); more short is Sebagian. A Lengkap line is no longer
  open, so the next delivery goes to the next PO.
- A sheet without a PO is still saved, with a warning.
- A delivery-note line goes to one PO line as a whole: extra sheets are
  production surplus of that PO, not the start of the next one.

8d lanjutan (Owner 2026-12-10): the person saving may pick another PO, or
none, for a sheet with the 🔁 Ganti PO button. A sheet without a price on the
note takes the price of its PO line, so the note's value, the price list and
`laporan pembelian` follow the PO; a note price that differs is a warning.

Pure functions; the goods-receipt transactions read and store the matches.
"""
from datetime import timedelta, timezone
from decimal import Decimal
import json
import re

from core.app.goods_receipt_form import quantity_text, rupiah

TOLERANCE = 200  # sheets short that still count as Lengkap (Owner 2026-12-09)
WIB = timezone(timedelta(hours=7))
NO_ORDER = "tidak ada PO untuk barang ini"
NOT_INSTALLED = "Sisa PO belum dipasang di server (migrasi 0021)."
STATUS_LIMIT = 3900

_SHEET = re.compile(
    r"(?:^|\s)(?P<category>ef|sf)\s+(?P<width>[0-9]{2,5})\s*[x×*]\s*(?P<length>[0-9]{2,5})\s+(?P<grammage>.+)")
# Delivery notes write the category out: "Sheet E Flute 720x565 K150/M125/M125".
_CATEGORY_WORDS = ((re.compile(r"(?<![a-z])e[\s-]?flute(?![a-z])"), "ef"),
                   (re.compile(r"(?<![a-z])(?:s[\s-]?flute|single[\s-]?face)(?![a-z])"), "sf"))


def sheet_key(name):
    """(category, short side, long side, grammage) of a sheet name, else None.

    'SH EF 700x565 K125/M125/M125', 'ef 565 x 700 k125 / m125/m125' and
    'Sheet E Flute 700x565 K125/M125/M125' are one sheet; 'WK 150/M125' is 'WK150/M125'.
    """
    parts = sheet_parts(name)
    if parts is None:
        return None
    category, width, length, grammage = parts
    return category.casefold(), min(width, length), max(width, length), grammage.casefold()


def sheet_parts(name):
    """(category, width, length, grammage) as written, upper case, else None."""
    plain = " ".join(str(name).split()).casefold()
    for pattern, category in _CATEGORY_WORDS:
        plain = pattern.sub(category, plain)
    match = _SHEET.search(plain)
    if match is None:
        return None
    from core.app.purchase_order import grammage_text  # here: purchase_order imports this module
    try:
        grammage = grammage_text(match["grammage"])
    except ValueError:
        return None
    return match["category"].upper(), int(match["width"]), int(match["length"]), grammage


def uniform_names(items, stock):
    """The items with every sheet named one way, so its stock stays on one line.

    stock: (name, quantity, unit) of the active materials. A sheet takes the
    name of a material already in stock with the same category, size (either
    way round) and grammage, an 'SH ...' name first, then the one with most
    stock; else 'SH EF 700x565 K125/M125/M125' in the order first written, and
    the same sheet later in the note, however written, takes that name too.
    An item whose name changes keeps what was written in 'written'.
    """
    known = {}
    for name, quantity, unit in stock:
        key = sheet_key(name) if unit == "sheet" else None
        if key is not None:
            known.setdefault(key, []).append((not name.casefold().startswith("sh "), -quantity, name))
    result = []
    for item in items:
        parts = sheet_parts(item["name"]) if item["unit"] == "sheet" else None
        if parts is None:
            result.append(item)
            continue
        category, width, length, grammage = parts
        key = sheet_key(item["name"])
        same = sorted(known.get(key, []))
        name = same[0][2] if same else f"SH {category} {width}x{length} {grammage}"
        known.setdefault(key, [(False, 0, name)])
        if name == item["name"]:
            result.append(item)
        else:
            result.append(dict(item, name=name, written=item.get("written", item["name"])))
    return result


def line_key(line):
    return line["category"].casefold(), min(line["width"], line["length"]), \
        max(line["width"], line["length"]), line["grammage"].casefold()


def status(ordered, received):
    """(Lengkap / Sebagian / Belum diterima, note) of a PO line."""
    ordered, received = Decimal(ordered), Decimal(received)
    if received <= 0:
        return "Belum diterima", ""
    if received > ordered:
        return "Lengkap", f"lebih {quantity_text(received - ordered, 'sheet')}"
    if received == ordered:
        return "Lengkap", ""
    if ordered - received <= TOLERANCE:
        return "Lengkap", f"kurang {quantity_text(ordered - received, 'sheet')}"
    return "Sebagian", ""


def is_open(line):
    return status(line["quantity"], line["received"])[0] != "Lengkap"


NONE = "none"


def line_ref(line):
    """Reference of a PO line for a button: the PO's 32 hex digits, line number."""
    return f"{line['order_id'].hex}-{line['line_number']}"


def plan(items, lines, choices=None):
    """For each delivery item, the PO line it goes to (a dict from `lines`) or None.

    lines: the supplier's PO lines that still wait for goods, oldest PO
    first, each with quantity and received so far. Items of one note count in
    turn. choices: {item index (str): line_ref or NONE} picked by the person;
    a picked line is used even when already complete (the Owner chose it);
    a pick no longer in `lines` (its PO cancelled, closed or complete) falls
    back to the oldest open one.
    """
    choices = choices or {}
    received = {(line["order_id"], line["line_number"]): Decimal(line["received"]) for line in lines}
    keyed = [(line_key(line), line) for line in lines]
    chosen = []
    for index, item in enumerate(items):
        key = sheet_key(item["name"]) if item["unit"] == "sheet" else None
        pick = choices.get(str(index))
        found = None
        if key is not None and pick != NONE:
            same = [line for other, line in keyed if other == key]
            picked = [line for line in same if line_ref(line) == pick]
            for line in picked or same:
                ident = (line["order_id"], line["line_number"])
                if picked or is_open(dict(line, received=received[ident])):
                    found = dict(line, received=received[ident])
                    received[ident] += Decimal(item["qty"])
                    break
        chosen.append(found)
    return chosen


def candidates(item, lines):
    """The PO lines a sheet could go to, oldest PO first (a complete line shows as Lengkap)."""
    key = sheet_key(item["name"]) if item["unit"] == "sheet" else None
    return [] if key is None else [line for line in lines if line_key(line) == key]


def choice_label(number, line):
    """Button text: item number, PO day, what is still to come."""
    rest = Decimal(line["quantity"]) - Decimal(line["received"])
    left = f"sisa {quantity_text(rest, 'sheet')}" if rest > 0 else status(line["quantity"], line["received"])[0]
    return f"{number}. PO {day(line)} · {left}"[:60]


def priced(items, chosen):
    """The items, a sheet without a price taking its PO line's price."""
    return [dict(item, price=str(line["unit_price"]), price_from_po=True)
            if line is not None and item["price"] is None and line.get("unit_price") is not None else item
            for item, line in zip(items, chosen)]


def is_sheet(item):
    return item["unit"] == "sheet" and sheet_key(item["name"]) is not None


def day(line):
    found = line["order_date"] or line["recorded_at"].astimezone(WIB).date()
    return found.strftime("%d-%m-%Y")


def _label(line):
    number = line.get("document_number")
    return "PO " + day(line) + ("" if not number else " No. " + number)


def preview_lines(items, chosen):
    """The 'Cocok dengan PO' block of a goods-receipt preview."""
    lines = []
    for number, (item, line) in enumerate(zip(items, chosen), 1):
        if line is None:
            continue
        after = Decimal(line["received"]) + Decimal(item["qty"])
        state, note = status(line["quantity"], after)
        text = (f"{number}. {_label(line)} — pesan {quantity_text(line['quantity'], 'sheet')}, "
                f"sudah datang {quantity_text(line['received'], 'sheet')} → {state}")
        if state == "Sebagian":
            note = "sisa " + quantity_text(Decimal(line["quantity"]) - after, "sheet")
        text += f" ({note})" if note else ""
        if item["price"] is None and line.get("unit_price") is not None:
            text += f" · harga PO {rupiah(line['unit_price'])}"
        lines.append(text)
    if not lines:
        return []
    value = sum((Decimal(item["qty"]) * Decimal(item["price"]))
                for item in priced(items, chosen) if item.get("price_from_po"))
    tail = [f"💰 Nilai dari harga PO: {rupiah(value)}"] if value else []
    return ["", "📋 Cocok dengan PO:"] + lines + tail


def warnings(items, chosen):
    found = []
    for item, line in zip(items, chosen):
        name = json.dumps(item["name"], ensure_ascii=False)
        if line is None and is_sheet(item):
            found.append(f"⚠️ {name}: {NO_ORDER}.")
        elif (line is not None and item["price"] is not None and line.get("unit_price") is not None
              and Decimal(item["price"]) != Decimal(line["unit_price"])):
            found.append(f"⚠️ {name}: harga {rupiah(item['price'])}, di PO {rupiah(line['unit_price'])}.")
    return found


def status_text(lines):
    """`sisa po`: every live, not closed PO with a line not yet Lengkap."""
    orders = {}
    for line in lines:
        orders.setdefault(line["order_id"], []).append(line)
    shown = [group for group in orders.values() if any(is_open(line) for line in group)]
    if not shown:
        return "Semua PO sudah lengkap diterima. 👍"
    text = [f"📦 Sisa PO ({len(shown)} PO belum lengkap, terlama di atas):"]
    size = len(text[0])
    for count, group in enumerate(shown):
        head = group[0]
        block = ["", f"{_label(head)} · {head['supplier_name']} · No. catatan {str(head['order_id'])[:8]}"]
        for line in group:
            state, note = status(line["quantity"], line["received"])
            if state == "Sebagian":
                note = "sisa " + quantity_text(Decimal(line["quantity"]) - Decimal(line["received"]), "sheet")
            block.append(f"- {line['material_name']}: pesan {quantity_text(line['quantity'], 'sheet')}, "
                         f"datang {quantity_text(line['received'], 'sheet')} → {state}"
                         + (f" ({note})" if note else ""))
        more = f"\n... dan {len(shown) - count} PO lain"
        need = len("\n".join(block)) + 1
        if size + need + (len(more) if count < len(shown) - 1 else 0) > STATUS_LIMIT:
            text.append(more)
            break
        text.extend(block)
        size += need
    return "\n".join(text)
