"""Stok barang jadi (rencana No 10a, docs/business/stok_barang.md).

Owner decisions 2026-12-10:
- Two stocks: materials (unchanged, counted with sisa bahan / update stok)
  and finished products ready to sell, in pieces.
- Product stock grows from production (finished in 1-3 days; recorded when
  done) and from products bought ready-made; it falls when an order is sent
  (10b). A count corrects it, together with materials (`update stok`).
- The Owner, Admins and Karyawan record production and purchases; the Owner
  is told of every record by someone else. Everyone sees `stok barang`.
- A purchase may carry its price per piece; it becomes the product's
  `Beli jadi` price used by the HPP (No 9, last price).
- Amounts may be written in kodi (20 pieces) or ikat/coli (No 10b-2,
  docs/business/satuan_barang.md); a price goes with the unit written.

`produksi Box Nasi 2.000`, `beli jadi Kardus Pizza 500 harga 2.000`, or a
form with one product per line under `Produksi:` / `Beli jadi:`. Saved at
once: a wrong number is corrected with `update stok`.
"""
import re

from core.app import product_names

from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import ROLE_NAMES, _access, operator_reference
from core.app.goods_receipt_form import _price, rupiah
from core.app.product_units import (UNITS, UnitError, parse_amount, pieces_text as _pieces_text, rounded,
                                    split_price_unit, units_text)

KINDS = {"produksi": "PRODUCTION", "beli jadi": "PURCHASE"}
TITLES = {"PRODUCTION": "Produksi", "PURCHASE": "Beli jadi"}
MAX_LINES = 30
MAX_PIECES = 10_000_000
FORM_LIMIT = 4000  # a whole Telegram message: the form lists every product
LIST_BUDGET = 3500
NOT_READY = "Stok barang jadi belum dipasang di server (migrasi 0024)."
# Cara and form are two messages: the form alone is easy to copy (Owner 2026-12-17).
# The form is built from the product list when the command is typed (no fixed example):
# products made here under "Produksi:", products bought ready-made under "Beli jadi:".
SKIPPED = " Baris yang dikosongkan dilewati."
PRODUCTION_HOW = ("Catat hasil produksi. Kirim form di bawah; satu produk per baris. "
                  "Jumlah boleh pcs, kodi (20 lembar) atau ikat/coli." + SKIPPED)
PURCHASE_HOW = ("Catat barang beli jadi yang masuk. Kirim form di bawah; harga per pcs boleh dikosongkan, "
                "mis. 500 harga 2.000." + SKIPPED)
HOWS = {"PRODUCTION": PRODUCTION_HOW, "PURCHASE": PURCHASE_HOW}
NONE_YET = {"PRODUCTION": ("Belum ada produk produksi di daftar produk. Daftarkan dulu: ketik tambah produk "
                           "(isi Bahan)."),
            "PURCHASE": ("Belum ada produk beli jadi di daftar produk. Daftarkan dulu: ketik tambah produk "
                         "(isi Beli jadi: <harga per pcs>, Bahan dikosongkan).")}
NOTHING_FILLED = "belum ada jumlah yang diisi; tulis jumlah di belakang nama produk"
_PRICE_SUFFIX = re.compile(r"\s+(?:harga|@)\s*(?P<price>\S+(?:\s+per\s+[a-z]+)?)$", re.IGNORECASE)
_UNIT_WORDS = "|".join(sorted(UNITS, key=len, reverse=True))
_AMOUNT_SUFFIX = re.compile(r"(?:^|\s)(?P<amount>[0-9][0-9.,]*(?:\s*(?:" + _UNIT_WORDS + r"))?"
                            r"(?:\s+isi\s+[0-9][0-9.]*(?:\s*(?:pcs|lbr|lembar))?)?)$", re.IGNORECASE)


def _key(name):
    return " ".join(str(name).split()).casefold()


def command_kind(text):
    """('list', None), ('help', kind), ('record', kind) or None."""
    if type(text) is not str:
        return None
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return None
    first = _key(lines[0])
    if first == "stok barang" and len(lines) == 1:
        return "list", None
    for word, kind in KINDS.items():
        if first in (word, word + ":"):
            return ("help", kind) if len(lines) == 1 else ("record", kind)
        if first.startswith(word + " ") and len(lines) == 1:
            return "record", kind
    return None


class FormError(ValueError):
    """An unreadable record; the message says what to fix."""


def _line(line, products, kind):
    """(product row, (pieces, unit, size, units), price or None, price unit) from `Box Nasi 2.000`,
    `Box Nasi: 2.000`, `...; 2.000`, `Inner EF 40 kodi` or `Inner EF 16 coli isi 50 harga 75.000`."""
    price, price_unit = None, None
    match = _PRICE_SUFFIX.search(line)
    if match is not None:
        if kind != "PURCHASE":
            raise FormError(f"baris \"{line.strip()}\": harga hanya untuk beli jadi")
        try:
            raw_price, price_unit = split_price_unit(match["price"])
            price = _price(raw_price)
        except (ValueError, UnitError):
            raise FormError(f"harga \"{match['price']}\" tidak terbaca; tulis mis. 2.000 atau "
                            "30.000 per kodi") from None
        if not re.search(r"(?:/|per)", match["price"], re.IGNORECASE):
            price_unit = None
        line = line[:match.start()]
    separator = max(line.rfind(":"), line.rfind(";"))
    if separator >= 0:
        name, raw = line[:separator], line[separator + 1:]
    else:
        found_amount = _AMOUNT_SUFFIX.search(line.strip())
        name, raw = (line.strip()[:found_amount.start()], found_amount["amount"]) if found_amount else (line, "")
    if not name.strip() or not raw.strip():
        raise FormError(f"baris \"{line.strip()}\": tulis nama produk lalu jumlahnya, mis. \"<nama produk>: 2.000\"")
    found = product_names.find(name, products)
    if found is None:
        raise FormError(product_names.not_found(name, [product[1] for product in products]))
    bundle = found[4] if len(found) > 4 else None
    try:
        amount = parse_amount(raw, bundle, found[1])
    except UnitError as error:
        raise FormError(str(error)) from None
    if price_unit == "ikat" and amount[1] != "ikat" and not bundle:
        raise FormError(f"isi ikat {found[1]} belum dicatat; tulis harga per pcs atau per kodi, atau \"16 ikat isi 50\"")
    return found, amount, price, price_unit or amount[1]


def price_basis(price, price_unit, amount, bundle):
    """(price, unit, pieces in it) to keep: per kodi, per ikat of the product's isi, else per piece."""
    _, unit, size, _ = amount
    if price_unit != unit:
        size = 20 if price_unit == "kodi" else bundle if price_unit == "ikat" else 1
        unit = price_unit
    if unit == "ikat" and size != bundle:
        return rounded(price / size), "pcs", 1
    return price, unit, size


def parse_record(text, products, kind):
    """[(product row, (pieces, unit, size, units), price, price unit)];
    products: (product_id, name, size, stock, pieces in an ikat)."""
    if len(text) > FORM_LIMIT:
        raise FormError(f"terlalu panjang (paling banyak {FORM_LIMIT} huruf)")
    lines = [line for line in text.splitlines() if line.strip()]
    word = next(word for word, value in KINDS.items() if value == kind)
    if len(lines) == 1:
        body = [" ".join(lines[0].split())[len(word):]]
    else:
        body = lines[1:]
    if len(lines) > 1:  # a product of the form left empty is skipped
        body = [line for line in body if not line.strip().endswith((":", ";"))]
    if len(body) > MAX_LINES:
        raise FormError(f"paling banyak {MAX_LINES} produk sekali kirim")
    rows, seen = [], set()
    for line in body:
        product, amount, price, price_unit = _line(line.lstrip(" :"), products, kind)
        if product[0] in seen:
            raise FormError(f"produk \"{product[1]}\" ditulis dua kali")
        seen.add(product[0])
        rows.append((product, amount, price, price_unit))
    if not rows:
        raise FormError(NOTHING_FILLED)
    return rows


def form_names(kind, products, materials):
    """The names for the `Produksi:` or `Beli jadi:` form, as the product list writes them.

    products: (product_id, name, size, sale_price, joining, buy_price); materials: {product_id: count}.
    """
    purchase = kind == "PURCHASE"
    return [row[1] for row in products
            if product_names.is_purchase(row[5], materials.get(row[0], 0)) == purchase]


def product_kinds(tx):
    """{product_id: 'PRODUCTION' or 'PURCHASE'} from the product list: bought ready-made is a buy price
    and no materials, as `produk` shows it."""
    materials = {}
    for line in tx.product_lines():
        materials[line[0]] = materials.get(line[0], 0) + 1
    return {row[0]: "PURCHASE" if product_names.is_purchase(row[5], materials.get(row[0], 0)) else "PRODUCTION"
            for row in tx.products()}


def build_form(kind, names):
    """(`Produksi:` then one `<nama>:` per product, to fill in; products left out); (None, 0) when none."""
    if not names:
        return None, 0
    shown, omitted = product_names.fit(names)
    return "\n".join([TITLES[kind] + ":"] + [name + ":" for name in shown]), omitted


def pieces_text(number, bundle=None, kodi=False):
    return _pieces_text(number, bundle, kodi)


def _kodi(tx):
    """Products sold or bought per kodi, whose stock is also shown in kodi."""
    if not tx.units_ready():
        return set()
    return {product_id for product_id, (sale, buy, _) in tx.product_units().items() if "kodi" in (sale, buy)}


def record_line(tx, kind, product, amount, price, price_unit, reference, kodi=frozenset()):
    """Add one product's production or purchase to its stock (and a purchase price as its buy price);
    the line shown for it. product: (product_id, name, ..., pieces in an ikat at [4])."""
    product_id, name, bundle = product[0], product[1], product[4]
    pieces, unit, size, count = amount
    units = tx.units_ready()
    kept = None
    if price is not None:
        kept = price_basis(price, price_unit, amount, bundle)
        if not units:  # before migration 0026 a price is kept per piece
            kept = (rounded(kept[0] / kept[2]), "pcs", 1)
    if kept is not None and units:
        _, after = tx.add_product_stock(product_id, kind, pieces, kept[0], reference,
                                        price_unit=(kept[1], kept[2]))
    else:
        _, after = tx.add_product_stock(product_id, kind, pieces, kept and kept[0], reference)
    written = (pieces_text(pieces) if unit == "pcs" else units_text(count, unit, size) if size == 1
               else f"{units_text(count, unit, size)} = {pieces_text(pieces)}")
    line = f"- {name}: +{written} → stok {pieces_text(after, bundle, unit == 'kodi' or product_id in kodi)}"
    if price is not None:
        line += f" (harga {rupiah(price)} per {price_unit})"
        if kind == "PURCHASE" and tx.costs_ready():
            tx.set_buy_price(product_id, kept[0], kept[1] if units else None)
    return line


class ProductStock:
    def __init__(self, transactions):
        self._transactions = transactions

    def handle(self, actor, text):
        """Replies for stok barang, produksi and beli jadi; None for any other text."""
        command = command_kind(text)
        if command is None:
            return None
        if not _private(actor):
            chat = getattr(actor, "chat_id", None)
            return [Reply(chat, DENIED)] if type(chat) is int else []
        kind, record = command
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None:
                return [Reply(actor.chat_id, DENIED)]
            if not tx.product_stock_ready():
                return [Reply(actor.chat_id, NOT_READY)]
            if kind == "list":
                return [Reply(actor.chat_id, self._list(tx))]
            if kind == "help":
                return self._form(tx, actor, record)
            return self._record(tx, actor, text, record, access)

    @staticmethod
    def _form(tx, actor, kind, error=None):
        """The cara, then the form of the registered products, each its own message."""
        materials = {}
        for line in tx.product_lines():
            materials[line[0]] = materials.get(line[0], 0) + 1
        form, omitted = build_form(kind, form_names(kind, tx.products(), materials))
        how = HOWS[kind] + product_names.left_out(omitted)
        if error is not None:
            how = f"{TITLES[kind]} tidak bisa dibaca: {error}.\n\n{how}"
        if form is None:
            return [Reply(actor.chat_id, NONE_YET[kind] if error is None else how)]
        return [Reply(actor.chat_id, how), Reply(actor.chat_id, form)]

    @staticmethod
    def _list(tx):
        rows = tx.product_stock()
        if not rows:
            return ("Belum ada produk. Ketik produk untuk cara menambah.\n"
                    "Catat produksi: ketik produksi. Catat beli jadi: ketik beli jadi.")
        lines, size, kodi = [f"Stok barang jadi ({len(rows)} produk):"], 0, _kodi(tx)
        for shown, (product_id, name, product_size, stock, bundle) in enumerate(rows):
            line = (f"- {name}" + (f" · {product_size}" if product_size else "")
                    + f": {pieces_text(stock, bundle, product_id in kodi)}"
                    + (f" · isi ikat {bundle}" if bundle else ""))
            if size + 1 + len(line) > LIST_BUDGET:
                lines.append(f"... dan {len(rows) - shown} produk lain")
                break
            lines.append(line)
            size += 1 + len(line)
        lines.append("Stok bahan: ketik stok. Catat produksi: ketik produksi. Catat beli jadi: ketik beli jadi.")
        return "\n".join(lines)

    @staticmethod
    def _record(tx, actor, text, kind, access):
        try:
            rows = parse_record(text, tx.product_stock(), kind)
        except FormError as error:
            return ProductStock._form(tx, actor, kind, error)
        reference = operator_reference(actor.user_id)
        kodi = _kodi(tx)
        shown = [record_line(tx, kind, product, amount, price, price_unit, reference, kodi)
                 for product, amount, price, price_unit in rows]
        body = "\n".join(shown)
        replies = [Reply(actor.chat_id, f"✅ {TITLES[kind]} tercatat:\n{body}\n"
                                        "Ketik stok barang untuk melihat semua. Salah angka: update stok.")]
        role, member, owner_id = access
        if role != "owner":
            replies.append(Reply(owner_id, f"ℹ️ {member} ({ROLE_NAMES[role]}) mencatat "
                                           f"{TITLES[kind].lower()}:\n{body}"))
        return replies
