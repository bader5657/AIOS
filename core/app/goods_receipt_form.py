"""Narrow, stateless text format for recording goods received from a supplier.

Owner decisions 2026-12-05 (docs/business/goods_receipt_telegram_v1.md):
manual form, prices recorded, unknown materials are added on Simpan, and
Simpan posts stock immediately.
"""
from datetime import date
from decimal import Decimal, InvalidOperation
import re

HELP = (
    "Cara mengisi barang masuk:\n"
    "- Salin form di bawah, isi, lalu kirim.\n"
    "- Satu baris per barang: nama; jumlah satuan; harga per satuan; jumlah coli\n"
    "- Contoh: Lem Pelangi; 200 kg; 31.000; 40 coli\n"
    "- Satuan: kg, lembar, pcs, roll, pack. Harga, coli, No. Surat Jalan dan "
    "Tanggal boleh dikosongkan."
)
TEMPLATE = "Masukkan barang masuk:\n\nSupplier:\nNo. Surat Jalan:\nTanggal:\nBarang:\n"

HEADER_LABELS = {
    "supplier": "supplier",
    "no. surat jalan": "document_number",
    "no surat jalan": "document_number",
    "tanggal": "document_date",
}
ITEMS_LABEL = "barang"
TEMPLATE_HEADING = "masukkan barang masuk:"
UNITS = {
    "kg": "kg", "kilo": "kg", "kilogram": "kg",
    "lembar": "sheet", "lbr": "sheet", "sheet": "sheet",
    "pcs": "pcs", "pc": "pcs", "biji": "pcs", "buah": "pcs",
    "roll": "roll", "rol": "roll", "gulung": "roll",
    "pack": "pack", "pak": "pack", "bungkus": "pack", "bks": "pack",
}
UNIT_LABELS = {"kg": "kg", "sheet": "lembar", "pcs": "pcs", "roll": "roll", "pack": "pack"}
MAX_ITEMS = 20
MAX_QTY = Decimal("100000000")
MAX_PRICE = Decimal("10000000000")
_QUANTITY = re.compile(r"(?P<qty>[0-9][0-9.,]*)\s*(?P<unit>[^\W\d_]+)")
_PRICE = re.compile(r"(?:rp\.?\s*)?(?P<digits>[0-9]{1,3}(?:[.,][0-9]{3})*|[0-9]+)(?:,-)?")
_COLLY = re.compile(r"(?P<count>[0-9]{1,5})\s*(?:coli|colly|koli)")
_DATE = re.compile(r"(?P<d>[0-9]{1,2})[-/.](?P<m>[0-9]{1,2})[-/.](?P<y>[0-9]{4})")
_SPACE = re.compile(r"\s+")
# "720 X 565" and "K150 / M125" name the same sheet as "720x565" and "K150/M125".
_SIZE = re.compile(r"(?<=\d)\s*[xX\u00d7]\s*(?=\d)")
_SLASH = re.compile(r"\s*/\s*")


def input_kind(text):
    if type(text) is not str:
        return None
    command = text.strip().casefold()
    if command == "catat barang masuk":
        return "start"
    if command == "batal barang":
        return "cancel"
    if command == "stok":
        return "stock"
    if text.partition(" ")[0] == "konfirmasi_barang":
        return "confirm"
    # A known header anywhere also catches malformed replacement forms: they
    # must cancel a pending draft instead of entering generic ingestion.
    labels = {line.partition(":")[0].strip().casefold() for line in text.splitlines()}
    if labels & (set(HEADER_LABELS) | {TEMPLATE_HEADING.rstrip(":")}):
        return "form"
    return None


def _clean(value, limit):
    value = _SPACE.sub(" ", value).strip()
    if not value or len(value) > limit or "\u0000" in value:
        raise ValueError("invalid text")
    value.encode("utf-8", errors="strict")
    return value


def _quantity(raw):
    if "," in raw:
        text = raw.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{3})+", raw):
        text = raw.replace(".", "")
    else:
        text = raw
    try:
        value = Decimal(text)
    except InvalidOperation as error:
        raise ValueError("invalid quantity") from error
    if not value.is_finite() or value <= 0 or value > MAX_QTY or value != value.quantize(Decimal("0.000001")):
        raise ValueError("invalid quantity")
    return value.normalize()


def _price(raw):
    match = _PRICE.fullmatch(raw.casefold().replace(" ", ""))
    if not match:
        raise ValueError("invalid price")
    value = Decimal(re.sub(r"[.,]", "", match["digits"]))
    if value > MAX_PRICE:
        raise ValueError("invalid price")
    return value


def _date(raw):
    match = _DATE.fullmatch(raw.strip())
    if not match:
        raise ValueError("invalid date")
    value = date(int(match["y"]), int(match["m"]), int(match["d"]))
    if not 2000 <= value.year <= 2100:
        raise ValueError("invalid date")
    return value


def _item(line):
    parts = [part.strip() for part in re.split(r"[;|]", line)]
    while parts and not parts[-1]:
        parts.pop()
    if not 2 <= len(parts) <= 4:
        raise ValueError("item needs name and quantity")
    name = _clean(_SLASH.sub("/", _SIZE.sub("x", parts[0])), 80)
    match = _QUANTITY.fullmatch(parts[1].casefold())
    if not match or match["unit"] not in UNITS:
        raise ValueError("invalid quantity or unit")
    unit = UNITS[match["unit"]]
    qty = _quantity(match["qty"])
    if unit == "sheet" and qty != qty.to_integral_value():
        raise ValueError("sheet quantities must be whole numbers")
    price = None
    colly = None
    for extra in parts[2:]:
        if not extra or extra == "-":
            continue
        colly_match = _COLLY.fullmatch(extra.casefold().replace(" ", ""))
        if colly_match:
            if colly is not None:
                raise ValueError("duplicate colly")
            colly = int(colly_match["count"])
            if colly <= 0:
                raise ValueError("invalid colly")
        elif price is None:
            price = _price(extra)
        else:
            raise ValueError("unexpected item part")
    if colly is not None:
        per_colly = qty / colly
        if per_colly != per_colly.quantize(Decimal("0.000001")) or (
                unit == "sheet" and per_colly != per_colly.to_integral_value()):
            raise ValueError("quantity does not divide evenly per colly")
    return {
        "name": name,
        "qty": format(qty, "f"),
        "unit": unit,
        "price": None if price is None else format(price, "f"),
        "colly": colly,
    }


def parse_form(text):
    """Return a JSON-safe snapshot, or raise ValueError."""
    if type(text) is not str or len(text) > 3500:
        raise ValueError("form too large")
    lines = [line for line in text.splitlines() if line.strip()]
    # A copied bot message may still carry the help text above the heading.
    headings = [i for i, line in enumerate(lines) if line.strip().casefold() == TEMPLATE_HEADING]
    if headings:
        lines = lines[headings[-1] + 1:]
    header = {}
    items = []
    in_items = False
    for line in lines:
        label, separator, value = line.partition(":")
        key = label.strip().casefold()
        if not in_items and separator and key in HEADER_LABELS:
            field = HEADER_LABELS[key]
            if field in header:
                raise ValueError("duplicate field")
            header[field] = value.strip() or None
        elif not in_items and separator and key == ITEMS_LABEL:
            in_items = True
            if value.strip():
                items.append(_item(value))
        elif in_items:
            items.append(_item(line))
        else:
            raise ValueError("unknown or malformed line")
    if not header.get("supplier") or not items or len(items) > MAX_ITEMS:
        raise ValueError("supplier and 1-20 items are required")
    document_date = header.get("document_date")
    return {
        "supplier": _clean(header["supplier"], 128),
        "document_number": (None if not header.get("document_number")
                            else _clean(header["document_number"], 64)),
        "document_date": None if not document_date else _date(document_date).isoformat(),
        "items": items,
    }


def rupiah(value):
    return "Rp" + f"{int(value):,}".replace(",", ".")


def line_total(item):
    if item["price"] is None:
        return None
    return (Decimal(item["qty"]) * Decimal(item["price"])).quantize(Decimal("1"), rounding="ROUND_HALF_UP")


def quantity_text(value, unit):
    number = format(Decimal(value).normalize(), "f")
    whole, _, fraction = number.partition(".")
    whole = f"{int(whole):,}".replace(",", ".")
    return (whole + ("," + fraction if fraction else "")) + " " + UNIT_LABELS[unit]
