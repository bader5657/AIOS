"""Turn an AI reading of a delivery-note photo into the typed goods form.

The model only copies printed text (amounts, packing notes, the date) and
never does arithmetic: small local models tend to compute 62 x 50 instead of
copying "3,138 Lbr". This module interprets the copied text with the same
rules the Owner's typed form uses. The result then goes through `parse_form`,
the preview and the Simpan button unchanged, so nothing read from a photo
reaches stock without the Owner checking it.
"""
from datetime import date
import re

from core.app.goods_receipt_form import MAX_ITEMS, TEMPLATE_HEADING, UNIT_LABELS, UNITS

# Telegram compresses photos to well under this; the cap bounds memory.
MAX_PHOTO_BYTES = 8_000_000
MAX_UNCLEAR = 5  # notes about hard-to-read text shown in the preview

_TEXT = {"type": "string"}
READING_SCHEMA = {
    "type": "object",
    "properties": {
        "supplier": _TEXT,
        "document_number": _TEXT,
        "date_text": _TEXT,
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"name": _TEXT, "quantity_text": _TEXT, "packing_text": _TEXT},
                "required": ["name", "quantity_text", "packing_text"],
                "additionalProperties": False,
            },
        },
        # Optional, so a reader that leaves it out still works.
        "unclear": {"type": "array", "items": _TEXT},
    },
    "required": ["supplier", "document_number", "date_text", "items"],
    "additionalProperties": False,
}

READING_INSTRUCTIONS = (
    "This photo is an Indonesian delivery note (surat jalan); it may be rotated. Copy text exactly as "
    "printed, character by character. Never calculate, convert or guess. "
    "supplier: sending company printed top left. document_number: like SJ-26093454. "
    "date_text: the printed date next to 'Tanggal' exactly as printed, e.g. '19 Sep 2026'. "
    "items: one per goods row. name: goods description in one line, e.g. 'SH EF 630 X 560 K150/M125/M125'. "
    "quantity_text: the amount printed in the 'Banyaknya' column for that row, e.g. '6,072 Lbr'. "
    "packing_text: the packing text in brackets for that row exactly as printed, e.g. "
    "'(121 coly @ 50 Lbr)(1 coly @ 22 Lbr)', or empty string. Ignore handwriting and stamps. "
    "unclear: short notes in Indonesian for printed text you could not read with certainty, "
    "e.g. 'jumlah baris 2: 3,138 atau 3,188', 'tanggal'; empty list when everything is clear."
)


class TooManyItems(ValueError):
    """More goods lines than one entry may hold; never post a partial note."""

    def __init__(self, count):
        super().__init__(f"{count} items")
        self.count = count


_UNSAFE = re.compile(r"[;|:\r\n\t]+")
_SPACE = re.compile(r"\s+")
_AMOUNT = re.compile(r"(?P<qty>[0-9][0-9.,]*)\s*(?P<unit>[^\W\d_]+)\.?")
_PACKING = re.compile(r"(?P<count>[0-9]{1,5})\s*(?:coly|colly|coli|koli)\s*@\s*(?P<per>[0-9][0-9.,]*)",
                      re.IGNORECASE)
_NUMERIC_DATE = re.compile(r"(?P<d>[0-9]{1,2})\s*[-/.]\s*(?P<m>[0-9]{1,2})\s*[-/.]\s*(?P<y>[0-9]{4})")
_ISO_DATE = re.compile(r"(?P<y>[0-9]{4})-(?P<m>[0-9]{1,2})-(?P<d>[0-9]{1,2})")
_NAMED_DATE = re.compile(r"(?P<d>[0-9]{1,2})[\s-]+(?P<month>[^\W\d_]+)\.?[\s-]+(?P<y>[0-9]{4})")
_MONTHS = {
    "jan": 1, "feb": 2, "peb": 2, "mar": 3, "apr": 4, "mei": 5, "may": 5, "jun": 6, "jul": 7,
    "agu": 8, "agt": 8, "ags": 8, "aug": 8, "sep": 9, "okt": 10, "oct": 10, "nov": 11,
    "nop": 11, "des": 12, "dec": 12,
}


def _text(value, limit):
    if type(value) is not str:
        return ""
    return _SPACE.sub(" ", _UNSAFE.sub(" ", value)).strip()[:limit]


def _amount(value):
    """'6,250 Lbr' -> ('6,250', 'lembar'); the form parser reads the number."""
    match = _AMOUNT.fullmatch(_text(value, 40))
    unit = UNITS.get(match["unit"].casefold()) if match else None
    if unit is None:
        raise ValueError("unreadable amount")
    return match["qty"], UNIT_LABELS[unit]


def _packing(value):
    """'(62 coly @ 50 Lbr)(1 coly @ 38 Lbr)' -> '62 coli @ 50'; the loose colly is implied."""
    match = _PACKING.search(_text(value, 120))
    if not match or int(match["count"]) <= 0:
        return ""
    return f"{int(match['count'])} coli @ {match['per'].rstrip('.,')}"


def _date(value):
    text = _text(value, 40)
    for pattern in (_NUMERIC_DATE, _ISO_DATE, _NAMED_DATE):
        match = pattern.fullmatch(text)
        if not match:
            continue
        month = match.groupdict().get("m")
        month = int(month) if month else _MONTHS.get(match["month"].casefold()[:3])
        try:
            parsed = date(int(match["y"]), month or 0, int(match["d"]))
        except ValueError:
            return ""
        return parsed.strftime("%d-%m-%Y")
    return ""


def form_from_reading(reading):
    """Return (form text, problem or None); raise ValueError if nothing usable."""
    if type(reading) is not dict or type(reading.get("items")) is not list:
        raise ValueError("unexpected reading")
    if len(reading["items"]) > MAX_ITEMS:
        raise TooManyItems(len(reading["items"]))
    lines = []
    for item in reading["items"]:
        if type(item) is not dict:
            raise ValueError("unexpected item")
        name = _text(item.get("name"), 80)
        if not name:
            raise ValueError("item without a name")
        qty, unit = _amount(item.get("quantity_text"))
        line = f"{name}; {qty} {unit}; "
        colly = _packing(item.get("packing_text"))
        if colly:
            line += "; " + colly
        lines.append(line)
    if not lines:
        raise ValueError("no items")
    supplier = _text(reading.get("supplier"), 128)
    number = _text(reading.get("document_number"), 64)
    when = _date(reading.get("date_text"))
    text = (
        TEMPLATE_HEADING[:1].upper() + TEMPLATE_HEADING[1:] + "\n\n"
        f"Supplier: {supplier}\n"
        f"No. Surat Jalan: {number}\n"
        f"Tanggal: {when}\n"
        "Barang:\n" + "\n".join(lines)
    )
    missing = [label for label, value in (("supplier", supplier), ("nomor surat jalan", number),
                                          ("tanggal", when)) if not value]
    notes = []
    if missing:
        notes.append("Tidak terbaca: " + ", ".join(missing) + ". Isi sendiri bila perlu.")
    unclear = reading.get("unclear")
    unclear = [_text(note, 60) for note in unclear[:MAX_UNCLEAR]] if type(unclear) is list else []
    unclear = [note for note in unclear if note]
    if unclear:
        notes.append("Kurang jelas di foto: " + "; ".join(unclear) + ". Cocokkan dengan kertasnya.")
    return text, " ".join(notes) or None
