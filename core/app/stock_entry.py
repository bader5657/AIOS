"""Catat stok: one form for every finished product coming in (Owner 2026-12-17).

- `catat stok` sends the cara, then one form with every registered product
  (names without size), one line each; lines left empty are skipped.
- The product list says whether a product is made here (hasil produksi) or
  bought ready-made (beli jadi masuk); the bot does not ask.
- A number without a unit is the product's base unit: ikat when the product
  has its isi per ikat, else pcs. A product sold or bought per ikat without
  its isi is skipped with a message. A unit written on the line wins.
- A wrong line never cancels the others: the preview shows "Akan dicatat"
  and "Perlu diperbaiki", and Simpan records only "Akan dicatat".
The preview and Simpan / Batal use the stock-count confirmations (StockCount);
the old `Produksi:`, `Beli jadi:` and `update stok` forms are unchanged.
"""
import re
from decimal import Decimal

from core.app import product_names
from core.app.goods_receipt_form import rupiah
from core.app.product_stock import _PRICE_SUFFIX, FormError, _line
from core.app.product_units import pieces_text, units_text

COMMAND = "catat stok"
HEADING = "catat stok:"
TITLE = "Catat stok:"
MAX_LINES = 30
HOW = ("Catat barang jadi yang masuk, hasil produksi dan beli jadi, dalam satu form. Isi jumlah di belakang nama; "
       "angka tanpa satuan dibaca sebagai satuan dasar produk (ikat bila produk punya isi per ikat, selain itu "
       "pcs). Baris yang dikosongkan dilewati.")
NO_PRODUCTS = "Belum ada produk di daftar produk. Daftarkan dulu: ketik tambah produk."
NO_BUNDLE = "{name} belum punya isi per ikat; atur lewat tambah produk (Isi ikat: <jumlah>)"
GROUPS = (("PRODUCTION", "🏭 Hasil produksi:"), ("PURCHASE", "🛍️ Beli jadi masuk:"))
_BARE = re.compile(r"[0-9][0-9.,]*")


def is_command(text):
    return type(text) is str and " ".join(text.split()).casefold() == COMMAND


def is_form(text):
    if type(text) is not str:
        return False
    first = next((line for line in text.splitlines() if line.strip()), "")
    return " ".join(first.split()).casefold() == HEADING


def base_unit(product_id, units):
    """'ikat' (the product has its isi per ikat), 'no_bundle' (sold or bought per ikat without it) or 'pcs'."""
    sale, buy, bundle = units.get(product_id, (None, None, None))
    if bundle:
        return "ikat"
    if "ikat" in (sale, buy):
        return "no_bundle"
    return "pcs"


def build_form(names):
    """(`Catat stok:` then `<nama>:` per product, products left out); (None, 0) without products."""
    if not names:
        return None, 0
    shown, omitted = product_names.fit(names)
    return "\n".join([TITLE] + [name + ":" for name in shown]), omitted


def parse_entry(text, products, kinds, units):
    """(lines to record, lines to fix).

    products: (product_id, name, size, stock, pieces in an ikat); kinds: {product_id: kind};
    units: {product_id: (sale_unit, buy_unit, bundle)}. A line to record is a dict ready for the
    preview snapshot; a line to fix is (the line as written, why).
    """
    good, bad, seen = [], [], set()
    body = [line for line in text.splitlines() if line.strip()][1:]
    for raw_line in body:
        line = " ".join(raw_line.split())
        if line.endswith((":", ";")):
            continue  # left empty
        if len(good) + len(bad) == MAX_LINES:
            bad.append((line, f"paling banyak {MAX_LINES} produk sekali kirim; kirim sisanya di form berikutnya"))
            continue
        priced = _PRICE_SUFFIX.search(line)
        head, tail = (line[:priced.start()], line[priced.start():]) if priced else (line, "")
        separator = max(head.rfind(":"), head.rfind(";"))
        if separator < 0:
            bad.append((line, "tulis nama produk, titik dua, lalu jumlahnya"))
            continue
        name, amount = head[:separator].strip(), head[separator + 1:].strip()
        product = product_names.find(name, products)
        if product is None:
            bad.append((line, product_names.not_found(name, [row[1] for row in products])))
            continue
        kind = kinds.get(product[0], "PRODUCTION")
        if _BARE.fullmatch(amount):
            base = base_unit(product[0], units)
            if base == "no_bundle":
                bad.append((line, NO_BUNDLE.format(name=product[1])))
                continue
            if base == "ikat":
                amount += " ikat"
        try:
            found, (pieces, unit, size, count), price, price_unit = _line(f"{product[1]}: {amount}{tail}",
                                                                          products, kind)
        except FormError as error:
            bad.append((line, str(error)))
            continue
        if found[0] in seen:
            bad.append((line, f"{found[1]} ditulis dua kali"))
            continue
        seen.add(found[0])
        good.append(dict(product_id=str(found[0]), name=found[1], kind=kind, bundle=found[4],
                         pieces=int(pieces), unit=unit,
                         size=int(size), count=str(count), price=None if price is None else str(price),
                         price_unit=price_unit))
    return good, bad


def amount_text(line):
    pieces, unit, size, count = line["pieces"], line["unit"], line["size"], Decimal(line["count"])
    if unit == "pcs":
        return pieces_text(pieces)
    written = units_text(count, unit, size)
    return written if size == 1 else f"{written} = {pieces_text(pieces)}"


def preview_lines(good):
    """The "Akan dicatat" part, grouped into hasil produksi and beli jadi masuk."""
    text = []
    for kind, title in GROUPS:
        rows = [line for line in good if line["kind"] == kind]
        if rows:
            text.append(title)
            text += [f"- {line['name']}: +{amount_text(line)}"
                     + (f" (harga {rupiah(Decimal(line['price']))} per {line['price_unit']})" if line["price"] else "")
                     for line in rows]
    return text


def fix_lines(bad):
    return [f"- \"{line}\": {why}" for line, why in bad]
