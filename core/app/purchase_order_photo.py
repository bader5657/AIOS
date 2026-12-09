"""Turn an AI reading of a PO photo into the typed PO form (rencana 8b).

Same rule as delivery-note photos (goods_receipt_photo.py): the model only
copies what is written, including handwritten prices, and never calculates.
This module builds the form; the preview and the Simpan button follow, so
nothing read from a photo is saved without the person checking it.

Only the fields of the form are kept. Phone numbers, addresses and bank
accounts on the paper are never asked for and never stored.
"""
import re

from core.app.goods_receipt_form import MAX_ITEMS
from core.app.goods_receipt_photo import MAX_UNCLEAR, TooManyItems, _date, _text
from core.app.purchase_order import CATEGORIES, grammage_text

_TEXT = {"type": "string"}
PO_READING_SCHEMA = {
    "type": "object",
    "properties": {
        "supplier": _TEXT,
        "document_number": _TEXT,
        "date_text": _TEXT,
        "category": _TEXT,
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"size_text": _TEXT, "grammage_text": _TEXT, "quantity_text": _TEXT,
                               "price_text": _TEXT},
                "required": ["size_text", "grammage_text", "quantity_text", "price_text"],
                "additionalProperties": False,
            },
        },
        "dp_text": _TEXT,
        "unclear": {"type": "array", "items": _TEXT},
    },
    "required": ["supplier", "document_number", "date_text", "category", "items", "dp_text"],
    "additionalProperties": False,
}

PO_READING_INSTRUCTIONS = (
    "This photo is an Indonesian purchase order (PO) for corrugated sheets, often a printed email "
    "with handwritten prices; it may be rotated. Copy text exactly as written, character by "
    "character. Never calculate, convert or guess. "
    "supplier: the company the order is sent to and paid to, e.g. the name after 'AN :' in a "
    "transfer box like 'PT. UNIVERSAL JASA KEMAS'; never the person who orders. "
    "document_number: a printed PO number if one is written, else empty string; ignore a "
    "handwritten 'po. 02/09/26' near the top, it is not a PO number. "
    "date_text: the order date exactly as written, e.g. '2 Sep 2026'. "
    "category: 'EF' for E flute / Eflut sheets, 'SF' for single face, else empty string. "
    "items: one per ordered size. size_text: e.g. '1175x525'. grammage_text: the grammage code only, "
    "e.g. 'K125/M125/M125' or 'WK 150/M125/M125' (leave out words like TL or Kraft). "
    "quantity_text: the ordered amount, e.g. '6000 lbr'. price_text: the price per sheet written next "
    "to that size, usually by hand, e.g. 'Rp. 2882', or empty string. "
    "dp_text: the amount after 'MOHON TRANSFER SEJUMLAH' or a DP amount, e.g. '19.439.000', else "
    "empty string. Ignore other handwriting such as a lone number in brackets, phone numbers, "
    "addresses and bank accounts. "
    "unclear: short notes in Indonesian for text you could not read with certainty, e.g. "
    "'harga baris 2: 1898 atau 1888', 'DP: 19.439.000 atau 19.434.000'; empty list when clear."
)

_HANDWRITTEN_PO_DATE = re.compile(
    r"(?:po\s*[.:]?\s*)?[0-9]{1,2}\s*[-/.]\s*[0-9]{1,2}\s*[-/.]\s*(?:[0-9]{2}|[0-9]{4})", re.IGNORECASE)
_SIZE = re.compile(r"([0-9]{2,5})\s*[xX×*]\s*([0-9]{2,5})")
_AMOUNT = re.compile(r"([0-9][0-9.,]*)")
_MONEY = re.compile(r"(?:rp\.?\s*)?([0-9][0-9.,]*)(?:,-)?", re.IGNORECASE)


def _money(value):
    match = _MONEY.search(_text(value, 40))
    return match.group(1).rstrip(".,") if match else ""


def form_from_po_reading(reading):
    """Return (form text, notes); raise ValueError if nothing usable."""
    if type(reading) is not dict or type(reading.get("items")) is not list:
        raise ValueError("unexpected reading")
    if len(reading["items"]) > MAX_ITEMS:
        raise TooManyItems(len(reading["items"]))
    category = _text(reading.get("category"), 4).upper()
    notes = []
    if category not in CATEGORIES:
        notes.append("⚠️ Kategori (EF/SF) tidak terbaca; ditulis EF, ganti bila perlu.")
        category = "EF"
    lines = []
    for number, item in enumerate(reading["items"], 1):
        if type(item) is not dict:
            raise ValueError("unexpected item")
        size = _SIZE.search(_text(item.get("size_text"), 30))
        if size is None:
            raise ValueError("item without a size")
        try:
            grammage = grammage_text(_text(item.get("grammage_text"), 60))
        except ValueError:
            grammage = "K125/M125/M125"
            notes.append(f"⚠️ Gramatur barang {number} tidak terbaca; ditulis {grammage}, ganti bila perlu.")
        amount = _AMOUNT.search(_text(item.get("quantity_text"), 30))
        if amount is None:
            raise ValueError("item without a quantity")
        line = f"{category} {size.group(1)}x{size.group(2)} {grammage}; {amount.group(1).rstrip('.,')}"
        price = _money(item.get("price_text"))
        if price:
            line += "; " + price
        lines.append(line)
    if not lines:
        raise ValueError("no items")
    supplier = _text(reading.get("supplier"), 128)
    number = _text(reading.get("document_number"), 64)
    if _HANDWRITTEN_PO_DATE.fullmatch(number):
        number = ""  # the handwritten 'po. 02/09/26' is a date the Owner ignores, not a PO number
    when = _date(reading.get("date_text"))
    dp = _money(reading.get("dp_text"))
    text = ("PO pembelian:\n"
            f"Supplier: {supplier}\n"
            f"Tanggal: {when}\n"
            f"No. PO: {number}\n"
            f"DP diminta: {dp}\n"
            "Barang:\n" + "\n".join(lines))
    missing = [label for label, value in (("supplier", supplier), ("tanggal", when)) if not value]
    if missing:
        notes.insert(0, "⚠️ Tidak terbaca: " + ", ".join(missing) + ". Isi sendiri lalu kirim ulang form.")
    unclear = reading.get("unclear")
    unclear = [_text(note, 60) for note in unclear[:MAX_UNCLEAR]] if type(unclear) is list else []
    unclear = [note for note in unclear if note]
    if unclear:
        notes.append("⚠️ Kurang jelas di foto: " + "; ".join(unclear) + ". Cocokkan dengan kertasnya.")
    return text, notes
