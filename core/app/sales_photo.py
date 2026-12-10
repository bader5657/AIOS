"""Turn an AI reading of a handwritten sales nota into the typed order form
(rencana No 10b-3, docs/business/baca_nota_penjualan.md).

Same rule as delivery-note and PO photos: the model only copies what is
written and never calculates. This module builds the `Pesanan:` (or `Jual
langsung:`) form; the Sales app then shows a preview with a Simpan button,
so nothing read from a photo is saved without the person checking it.

Only the fields of the form are kept. Phone numbers, addresses and bank
accounts on the paper are never asked for and never stored.
"""
from decimal import Decimal, InvalidOperation
import re

from core.app.goods_receipt_photo import MAX_UNCLEAR, TooManyItems, _date, _text

MAX_LINES = 30
_TEXT = {"type": "string"}
SALES_READING_SCHEMA = {
    "type": "object",
    "properties": {
        "customer": _TEXT,
        "place": _TEXT,
        "date_text": _TEXT,
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"name_text": _TEXT, "quantity_text": _TEXT, "coli_text": _TEXT,
                               "per_coli_text": _TEXT, "price_text": _TEXT, "total_text": _TEXT},
                "required": ["name_text", "quantity_text", "coli_text", "per_coli_text", "price_text",
                             "total_text"],
                "additionalProperties": False,
            },
        },
        "total_text": _TEXT,
        "unclear": {"type": "array", "items": _TEXT},
    },
    "required": ["customer", "place", "date_text", "items", "total_text"],
    "additionalProperties": False,
}

SALES_READING_INSTRUCTIONS = (
    "This photo is a handwritten Indonesian sales nota (nota penjualan) of a box and corrugated sheet "
    "supplier; it may be rotated. Copy text exactly as written, character by character. Never "
    "calculate, convert or guess. "
    "customer: the buyer's name after 'Kepada', 'Tuan', 'Toko' or 'Yth', e.g. 'Irfan'; never the seller "
    "printed in the header. place: the town or area written with the buyer, e.g. 'Daleman', else empty "
    "string; never a street address. date_text: the nota date exactly as written, e.g. '10/12/26' or "
    "'10 Des 2026', else empty string. "
    "The printed columns are usually: Banyaknya, Nama Barang, Isi coli (two columns: coli and Lembar), "
    "Harga satuan (Rp), Jumlah (Rp). "
    "items: one per written goods row. name_text: the goods as written in 'Nama Barang', e.g. "
    "'Inner EF Pelangi'. quantity_text: the 'Banyaknya' column with its unit as written, e.g. '40 kd', "
    "'50 kodi', '16 coli', '800 lbr'. coli_text: the number in the 'Isi coli' column 'coli', else empty "
    "string. per_coli_text: the number in the 'Isi coli' column 'Lembar' (sheets in one coli), else empty "
    "string. price_text: the 'Harga satuan' on that row, e.g. '30.000', else empty string. total_text: the "
    "'Jumlah' on that row, e.g. '1.200.000', else empty string. total_text (top level): the grand total "
    "written at the bottom, else empty string. "
    "Ignore phone numbers, addresses, bank accounts, signatures and stamps. "
    "unclear: short notes in Indonesian for text you could not read with certainty, e.g. "
    "'harga baris 2: 47.000 atau 41.000'; empty list when clear."
)

_SHORT_DATE = re.compile(r"(?P<d>[0-9]{1,2})\s*[-/.]\s*(?P<m>[0-9]{1,2})\s*[-/.]\s*(?P<y>[0-9]{2})")
_NUMBER = re.compile(r"[0-9][0-9.,]*")
_THOUSANDS = re.compile(r"(?P<n>[0-9]+(?:[.,][0-9]+)?)\s*(?:rb|ribu|k)\b", re.IGNORECASE)
_QUANTITY = re.compile(r"(?P<n>[0-9][0-9.,]*)\s*(?P<unit>[a-z]+)?\.?(?:\s*(?:isi|@)\s*(?P<size>[0-9][0-9.]*)"
                       r"(?:\s*(?:pcs|lbr|lembar))?)?", re.IGNORECASE)
_UNIT_WORDS = {"pcs": "pcs", "lbr": "lbr", "lembar": "lbr", "lb": "lbr", "kodi": "kodi", "kd": "kodi",
               "ikat": "ikat", "ikt": "ikat", "coli": "coli", "colly": "coli", "coly": "coli", "koli": "coli",
               "colli": "coli", "cl": "coli"}


def money(value):
    """A written rupiah amount as Decimal (`Rp 1.200.000`, `30.000,-`, `30rb`); None when unreadable."""
    text = _text(value, 40).replace(" ", "")
    if not text:
        return None
    short = _THOUSANDS.fullmatch(text.lower().removeprefix("rp").removeprefix("."))
    if short is not None:
        try:
            return Decimal(short["n"].replace(",", ".")) * 1000
        except InvalidOperation:
            return None
    match = _NUMBER.search(text)
    if match is None:
        return None
    digits = match.group(0).rstrip(".,")
    digits = re.sub(r",-?$", "", digits)
    if re.fullmatch(r"[0-9]{1,3}(?:[.,][0-9]{3})+", digits):
        return Decimal(re.sub(r"[.,]", "", digits))
    if re.fullmatch(r"[0-9]+", digits):
        return Decimal(digits)
    return None


def _rupiah_text(amount):
    return f"{int(amount):,}".replace(",", ".")


def _quantity(value):
    """'40 kd' -> '40 kodi', '16 coli @50' -> '16 coli isi 50'; '' when unreadable."""
    match = _QUANTITY.fullmatch(_text(value, 40))
    if match is None:
        return ""
    unit = _UNIT_WORDS.get((match["unit"] or "pcs").casefold())
    if unit is None:
        return ""
    text = f"{match['n'].rstrip('.,')} {unit}"
    if match["size"]:
        if unit not in ("ikat", "coli"):
            return ""
        text += f" isi {match['size'].rstrip('.')}"
    return text


def _whole(value):
    """A written whole count (`16`, `1.000`); None when empty or unreadable."""
    text = _text(value, 20).rstrip(".,")
    if re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{3})+|[0-9]+", text):
        return int(text.replace(".", ""))
    return None


def _pieces(quantity):
    """Pieces of `40 kodi` / `800 lbr`; None for coli without isi or anything else."""
    number, _, unit = quantity.partition(" ")
    try:
        count = Decimal(number.replace(".", "").replace(",", "."))
    except InvalidOperation:
        return None
    return {"kodi": count * 20, "lbr": count, "pcs": count}.get(unit)


def _with_coli(quantity, coli, per_coli, name, notes):
    """The 'Isi coli' columns: they give a coli its isi, fill an empty Banyaknya, or are checked."""
    if not per_coli:
        return quantity
    if quantity.endswith((" coli", " ikat")):
        return f"{quantity} isi {per_coli}"
    if not quantity and coli:
        return f"{coli} coli isi {per_coli}"
    pieces = _pieces(quantity) if quantity else None
    if coli and pieces is not None and pieces != coli * per_coli:
        notes.append(f"⚠️ {name}: {quantity} = {_rupiah_text(pieces)} lembar, tetapi isi coli "
                     f"{coli} × {per_coli} = {_rupiah_text(coli * per_coli)} lembar. Cocokkan dengan barangnya.")
    return quantity


def _when(value):
    text = _text(value, 40)
    match = _SHORT_DATE.fullmatch(text)
    if match is not None:
        text = f"{match['d']}-{match['m']}-20{match['y']}"
    return _date(text)


def form_from_sales_reading(reading, direct=False):
    """(form text, notes, written) from a reading; raise ValueError if nothing usable.

    written: {'lines': [row amount or None], 'total': grand total or None}, to check the sums.
    """
    if type(reading) is not dict or type(reading.get("items")) is not list:
        raise ValueError("unexpected reading")
    if len(reading["items"]) > MAX_LINES:
        raise TooManyItems(len(reading["items"]))
    lines, amounts, notes = [], [], []
    for number, item in enumerate(reading["items"], 1):
        if type(item) is not dict:
            raise ValueError("unexpected item")
        name = _text(item.get("name_text"), 80)
        if not name:
            continue  # an empty row on the paper
        quantity = _with_coli(_quantity(item.get("quantity_text")), _whole(item.get("coli_text")),
                              _whole(item.get("per_coli_text")), name, notes)
        if not quantity:
            quantity = "?"
            notes.append(f"⚠️ Jumlah baris {number} ({name}) tidak terbaca; isi sendiri.")
        price = money(item.get("price_text"))
        line = f"{name}; {quantity}" + ("" if price is None else f"; {_rupiah_text(price)}")
        lines.append(line)
        amounts.append(money(item.get("total_text")))
    if not lines:
        raise ValueError("no items")
    customer = _text(reading.get("customer"), 80)
    place = _text(reading.get("place"), 40)
    when = _when(reading.get("date_text"))
    head = "Jual langsung:" if direct else "Pesanan:"
    text = (f"{head}\n"
            f"Pelanggan: {customer}\n"
            + (f"Tanggal: {when}\n" if when else "")
            + ("Bayar: tunai\n" if direct else "")
            + "Barang:\n" + "\n".join(lines))
    missing = [label for label, value in (("pelanggan", customer), ("tanggal", when)) if not value]
    if missing:
        notes.insert(0, "⚠️ Tidak terbaca: " + ", ".join(missing)
                     + (". Tanggal memakai hari ini." if missing == ["tanggal"] else ". Isi sendiri."))
    if place:
        notes.append(f"Tempat di nota: {place}.")
    unclear = reading.get("unclear")
    unclear = [_text(note, 60) for note in unclear[:MAX_UNCLEAR]] if type(unclear) is list else []
    unclear = [note for note in unclear if note]
    if unclear:
        notes.append("⚠️ Kurang jelas di foto: " + "; ".join(unclear) + ". Cocokkan dengan kertasnya.")
    return text, notes, {"lines": amounts, "total": money(reading.get("total_text")), "place": place}
