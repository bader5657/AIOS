"""Baca foto daftar produk (`baca produk`, docs/business/baca_produk.md).

Owner 2026-12-14: a handwritten list of products (name, box size, and the
sheet each one is cut from, under an "out 1" or "out 2" heading) is sent to
the bot as a photo. The bot splits it into one product form per row, matches
each sheet to a sheet already in stock, and shows a preview. Nothing is saved
before Simpan, and only the rows that are complete are saved.

Same rule as the other photo readers: the model only copies what is written
and never calculates or guesses. Matching a written sheet size to a stock
sheet is done here, not by the model.
"""
import re

from core.app.goods_receipt_photo import MAX_UNCLEAR, TooManyItems, _text
from core.app.order_receipts import sheet_parts

MAX_PRODUCTS = 30
MAX_SHEETS = 20  # sheets of one product, as many as a typed form takes
MAX_LOOSE = 10
MAX_OUT = 99
_TEXT = {"type": "string"}
_SHEET_ITEM = {
    "type": "object",
    "properties": {"size_text": _TEXT, "out_text": _TEXT, "category_text": _TEXT, "grammage_text": _TEXT},
    "required": ["size_text", "out_text", "category_text", "grammage_text"],
    "additionalProperties": False,
}
PRODUCT_READING_SCHEMA = {
    "type": "object",
    "properties": {
        "products": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"name_text": _TEXT, "size_text": _TEXT,
                               "sheets": {"type": "array", "items": _SHEET_ITEM}},
                "required": ["name_text", "size_text", "sheets"],
                "additionalProperties": False,
            },
        },
        "loose_sheets": {"type": "array", "items": _SHEET_ITEM},
        "unclear": {"type": "array", "items": _TEXT},
    },
    "required": ["products", "loose_sheets", "unclear"],
    "additionalProperties": False,
}

PRODUCT_READING_INSTRUCTIONS = (
    "This photo is a handwritten Indonesian list of cardboard box products; it may be rotated. Copy text "
    "exactly as written, character by character. Never calculate, convert or guess. "
    "The list usually has columns: Nama Barang (product name), Ukuran (box size PxLxT in cm, e.g. "
    "'29x15,5x9,5'), and one or two sheet columns headed 'out 1' or 'out 2' holding the size of the corrugated "
    "sheet (lembar) the box is cut from, in mm, e.g. '540x480'. "
    "products: one per written product row, top to bottom. name_text: the product name exactly as "
    "written in that row. size_text: the box size as written, else empty string. sheets: the sheet sizes written on "
    "that same row; empty list when the row has none. For each sheet: size_text exactly as written (keep "
    "commas or dots, e.g. '117,5x525'); out_text: the number of the 'out' heading of the column it is in "
    "('1' or '2'), else empty string; category_text: 'EF' or 'SF' when written next to it, else empty "
    "string; grammage_text: the grammage when written next to it, e.g. 'K125/M125/M125', else empty string. "
    "loose_sheets: sheet sizes that are written between rows or elsewhere and do not clearly belong to one "
    "product row; same fields as sheets. Never attach a sheet to a product unless it is on that row. "
    "unclear: short notes in Indonesian for text you could not read with certainty or a sheet whose row is "
    "unclear, e.g. 'ukuran baris 3: 117,5x525 atau 1175x525'; empty list when clear. "
    "Every name and number must come from the photo itself, never from these instructions. When the photo "
    "is not a product list (for example a purchase order, a delivery note or a sales note) or cannot be read, "
    "return empty lists; never invent rows."
)

_SIZE = re.compile(r"(?P<a>[0-9]+(?:[.,][0-9]+)?)\s*[x×X*]\s*(?P<b>[0-9]+(?:[.,][0-9]+)?)")
_CATEGORY = {"ef": "EF", "e": "EF", "e flute": "EF", "sf": "SF", "s": "SF", "s flute": "SF"}


def _sheet(item):
    """{'size', 'out', 'category', 'grammage'} of one read sheet (texts, '' when not written)."""
    if type(item) is not dict:
        raise ValueError("unexpected sheet")
    out = _text(item.get("out_text"), 10).casefold().removeprefix("out").strip()
    return {"size": _text(item.get("size_text"), 30), "out": out,
            "category": _CATEGORY.get(_text(item.get("category_text"), 10).casefold(), ""),
            "grammage": _text(item.get("grammage_text"), 30)}


def rows_from_reading(reading):
    """{'products': [{'name', 'size', 'sheets'}], 'loose': [sheet], 'unclear': [text]}; ValueError if unusable."""
    if type(reading) is not dict or type(reading.get("products")) is not list:
        raise ValueError("unexpected reading")
    if len(reading["products"]) > MAX_PRODUCTS:
        raise TooManyItems(len(reading["products"]))
    products = []
    for item in reading["products"]:
        if type(item) is not dict or type(item.get("sheets", [])) is not list:
            raise ValueError("unexpected product")
        name = _text(item.get("name_text"), 80)
        if not name:
            continue  # an empty row on the paper
        # One more than the limit is kept, so such a row is refused rather than saved with a partial recipe.
        sheets = [_sheet(sheet) for sheet in item.get("sheets", [])[:MAX_SHEETS + 1]]
        products.append({"name": name, "size": _text(item.get("size_text"), 40),
                         "sheets": [sheet for sheet in sheets if sheet["size"]]})
    if not products:
        raise ValueError("no products")
    loose = reading.get("loose_sheets")
    loose = [_sheet(sheet) for sheet in loose[:MAX_LOOSE]] if type(loose) is list else []
    unclear = reading.get("unclear")
    unclear = [_text(note, 80) for note in unclear[:MAX_UNCLEAR]] if type(unclear) is list else []
    return {"products": products, "loose": [sheet for sheet in loose if sheet["size"]],
            "unclear": [note for note in unclear if note]}


def _number(text):
    return int(text) if text.isdigit() else None


def stock_sheets(materials):
    """[(name, category, short side, long side, grammage)] of the active sheets in stock."""
    sheets = []
    for _, name, unit, _ in materials:
        parts = sheet_parts(name) if unit == "sheet" else None
        if parts is not None:
            category, width, length, grammage = parts
            sheets.append((name, category, min(width, length), max(width, length), grammage))
    return sheets


def match_sheet(sheet, sheets):
    """(stock sheet name, None) or (None, why not), for a read sheet; sheets: stock_sheets()."""
    match = _SIZE.fullmatch(sheet["size"].replace(" ", ""))
    if match is None:
        return None, f"ukuran lembar \"{sheet['size']}\" tidak terbaca"
    a, b = _number(match["a"]), _number(match["b"])
    if a is None or b is None:
        # '117,5x525': perhaps 1175x525, but that is for the person to say.
        tenfold = [_number(re.sub(r"[.,]", "", side)) for side in (match["a"], match["b"])]
        hint = ""
        if None not in tenfold:
            short, long = sorted(tenfold)
            if any(s[2:4] == (short, long) for s in sheets):
                hint = f" (di stok ada {tenfold[0]}x{tenfold[1]}; tulis itu bila benar)"
        return None, f"ukuran lembar \"{sheet['size']}\" ada komanya{hint}"
    short, long = sorted((a, b))
    found = [s for s in sheets if s[2:4] == (short, long)]
    if sheet["category"]:
        found = [s for s in found if s[1] == sheet["category"]]
    if sheet["grammage"]:
        written = re.sub(r"\s+", "", sheet["grammage"]).casefold()
        found = [s for s in found if re.sub(r"\s+", "", s[4]).casefold() == written]
    names = sorted({s[0] for s in found})
    if not names:
        return None, f"lembar {a}x{b} belum ada di stok"
    if len(names) > 1:
        return None, f"lembar {a}x{b} ada {len(names)} di stok: " + ", ".join(names) + "; pilih satu"
    return names[0], None


def _out(sheet):
    out = _number(sheet["out"])
    return out if out is not None and 1 <= out <= MAX_OUT else None


def drafts(rows, materials, existing):
    """One draft per product row: {'name', 'size', 'form', 'lines', 'problems'}.

    lines: the recipe as `name; out N` lines; problems: why the row cannot be saved from the photo
    (empty = ready). existing: casefolded names of the active products (never changed from a photo).
    """
    sheets = stock_sheets(materials)
    seen, result = set(existing), []
    for row in rows["products"]:
        key = " ".join(row["name"].split()).casefold()
        problems, lines = [], []
        if key in existing:
            problems.append("produk ini sudah ada; tidak diubah dari foto (ubah lewat form bila perlu)")
        elif key in seen:
            problems.append("nama ini ditulis dua kali di foto")
        seen.add(key)
        if not row["sheets"]:
            problems.append("lembarnya tidak tertulis di baris ini")
        if len(row["sheets"]) > MAX_SHEETS:
            problems.append(f"lebih dari {MAX_SHEETS} lembar; tulis lewat form")
        for sheet in row["sheets"][:MAX_SHEETS]:
            name, why = match_sheet(sheet, sheets)
            out = _out(sheet)
            if why:
                problems.append(why)
            if out is None:
                problems.append(f"out untuk lembar {sheet['size']} tidak terbaca")
            written = f"SH {sheet['category'] or 'EF'} {sheet['size']} ?"
            lines.append(f"{name or written}; out {out or '?'}")
        if len({line.rpartition(';')[0] for line in lines}) != len(lines):
            problems.append("lembar yang sama ditulis dua kali")
        form = "\n".join(["Produk:", f"Nama: {row['name']}", f"Ukuran: {row['size'] or '-'}", "Harga jual: -",
                          "Bahan:"] + lines)
        result.append({"name": row["name"], "size": row["size"], "form": form, "lines": lines,
                       "problems": problems})
    return result


def loose_text(loose):
    """A line about sheets that belong to no row, or None."""
    if not loose:
        return None
    parts = [sheet["size"] + (f" (out {sheet['out']})" if sheet["out"] else "") for sheet in loose]
    return ("⚠️ Lembar ini tidak jelas milik barang mana: " + ", ".join(parts)
            + ". Tambahkan ke form barangnya sendiri.")
