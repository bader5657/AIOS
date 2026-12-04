"""Turn an AI reading of a delivery-note photo into the typed goods form.

The reading only fills the same form the Owner could type. The result then
goes through `parse_form`, the preview and the Simpan button unchanged, so
nothing read from a photo reaches stock without the Owner checking it.
"""
from datetime import date
from decimal import Decimal, InvalidOperation
import re

from core.app.goods_receipt_form import MAX_ITEMS, TEMPLATE_HEADING

PHOTO_UNITS = ("lembar", "kg", "pcs", "roll", "pack")
# Base64 grows a file by a third; the API takes at most 5 MB per encoded image.
MAX_PHOTO_BYTES = 3_700_000

_NULLABLE_TEXT = {"anyOf": [{"type": "string"}, {"type": "null"}]}
READING_SCHEMA = {
    "type": "object",
    "properties": {
        "readable": {"type": "boolean"},
        "problem": _NULLABLE_TEXT,
        "supplier": _NULLABLE_TEXT,
        "document_number": _NULLABLE_TEXT,
        "document_date": {"anyOf": [{"type": "string", "format": "date"}, {"type": "null"}]},
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "quantity": {"type": "number"},
                    "unit": {"type": "string", "enum": list(PHOTO_UNITS)},
                    "full_colly": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
                    "qty_per_colly": {"anyOf": [{"type": "number"}, {"type": "null"}]},
                },
                "required": ["name", "quantity", "unit", "full_colly", "qty_per_colly"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["readable", "problem", "supplier", "document_number", "document_date", "items"],
    "additionalProperties": False,
}

READING_INSTRUCTIONS = """\
You read one photo of an Indonesian delivery note (surat jalan) for goods a
small packaging business received from its supplier. Copy what is printed;
never guess. The photo may be rotated, creased or have stamps over it.

- supplier: the company that SENT the goods, usually printed top left (for
  example "PT. ..."). Not the recipient after "Kepada Yth".
- document_number: the delivery note number, e.g. "SJ-26093454", as printed.
- document_date: the note's date as YYYY-MM-DD (e.g. "19 Sep 2026" ->
  2026-09-19). Null if absent or unreadable.
- items: one entry per goods line, in printed order.
  - name: the goods name exactly as printed, joined into one line with single
    spaces: kind, size and gramatur, e.g. "SH EF 700 X 565 K125/M125/M125".
    Do not expand abbreviations.
  - quantity: the line's total amount. Printed notes write thousands with a
    comma: "6,072 Lbr" is 6072.
  - unit: Lbr/lembar/sheet -> lembar; kg -> kg; pcs/biji/buah -> pcs;
    roll/rol -> roll; pack/pak/bungkus -> pack.
  - full_colly / qty_per_colly: from packing notes like
    "(121 coly @ 50 Lbr) (1 coly @ 22 Lbr)" give full_colly 121 and
    qty_per_colly 50 (the smaller last colly is implied by the total). Both
    null when no colly are printed.
- Ignore handwriting, signatures, stamps, vehicle numbers and order references
  (Keterangan, No PO).
- readable: false if this is not a delivery note, or any field you would
  return is too unclear to copy with confidence; then say why in `problem`
  (one short sentence in Indonesian) and return the items you could read.
"""

class TooManyItems(ValueError):
    """More goods lines than one entry may hold; never post a partial note."""

    def __init__(self, count):
        super().__init__(f"{count} items")
        self.count = count


_UNSAFE = re.compile(r"[;|:\r\n\t]+")
_SPACE = re.compile(r"\s+")


def _text(value, limit):
    if type(value) is not str:
        return ""
    return _SPACE.sub(" ", _UNSAFE.sub(" ", value)).strip()[:limit]


def _number(value):
    if type(value) not in (int, float) or isinstance(value, bool):
        raise ValueError("not a number")
    try:
        number = Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError("not a number") from error
    if not number.is_finite() or number <= 0:
        raise ValueError("not a positive number")
    # The form parser reads "1.234" as thousands and "6,072" (non-kg) as
    # thousands, so a fraction is written with a comma and never with
    # exactly three digits: 0.125 -> "0,1250", 2.5 -> "2,5".
    whole, _, fraction = format(number.normalize(), "f").partition(".")
    if not fraction:
        return whole
    return whole + "," + (fraction + "0" if len(fraction) == 3 else fraction)


def _date(value):
    try:
        return date.fromisoformat(value).strftime("%d-%m-%Y") if type(value) is str else ""
    except ValueError:
        return ""


def form_from_reading(reading):
    """Return (form text, problem or None); raise ValueError if nothing usable."""
    if type(reading) is not dict or type(reading.get("items")) is not list:
        raise ValueError("unexpected reading")
    if len(reading["items"]) > MAX_ITEMS:
        raise TooManyItems(len(reading["items"]))
    lines = []
    for item in reading["items"]:
        unit = item.get("unit") if type(item) is dict else None
        # Enum casing is not guaranteed by structured outputs.
        unit = unit.strip().casefold() if type(unit) is str else None
        if unit not in PHOTO_UNITS:
            raise ValueError("unexpected item")
        name = _text(item.get("name"), 80)
        if not name:
            raise ValueError("item without a name")
        line = f"{name}; {_number(item.get('quantity'))} {unit}; "
        colly = item.get("full_colly")
        if type(colly) is int and colly > 0:
            line += f"; {colly} coli"
            if item.get("qty_per_colly") is not None:
                line += " @ " + _number(item["qty_per_colly"])
        lines.append(line)
    if not lines:
        raise ValueError(_text(reading.get("problem"), 200) or "no items")
    text = (
        TEMPLATE_HEADING[:1].upper() + TEMPLATE_HEADING[1:] + "\n\n"
        f"Supplier: {_text(reading.get('supplier'), 128)}\n"
        f"No. Surat Jalan: {_text(reading.get('document_number'), 64)}\n"
        f"Tanggal: {_date(reading.get('document_date'))}\n"
        "Barang:\n" + "\n".join(lines)
    )
    problem = None
    if reading.get("readable") is not True:
        problem = _text(reading.get("problem"), 200) or "Sebagian isi foto kurang jelas."
    return text, problem
