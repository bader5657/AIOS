"""Produk dan resep bahan (rencana No 7, docs/business/produk_resep.md).

Owner decisions 2026-12-10:
- The Owner and Admins add, change and remove products; the Owner is told
  when an Admin does.
- A product may use more than one material: a sheet with its out (1 sheet
  gives `out` pieces) and anything else with a quantity per piece.
- A product has a size and a sale price.
Proposed defaults, open to the Owner's changes: everyone who may use goods
receipt sees the products; only the Owner and Admins see the sale price.

`produk` lists the products, `produk <nama>` shows one, a form starting
with `Produk:` adds one (or replaces the one with the same name), and
`hapus produk <nama>` removes one (kept inactive as history).

Uses the goods-receipt transactions (same role); one transaction per
request, replies sent after it commits.
"""
from decimal import Decimal
import re

from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import ROLE_NAMES, _access, operator_reference
from core.app.goods_receipt_form import UNITS, _price, _quantity, quantity_text, rupiah
from core.app.order_receipts import sheet_key

HEADINGS = ("produk:", "produk baru:")
LABELS = {"nama": "name", "ukuran": "size", "harga jual": "price", "harga": "price", "bahan": "materials"}
FORM_LIMIT = 3000
NAME_LIMIT = 80
SIZE_LIMIT = 40
MAX_LINES = 20
MAX_OUT = 99
LIST_BUDGET = 3500
DECIDERS = {"owner", "admin"}
ONLY_DECIDERS = "Hanya Owner dan Admin yang bisa menambah, mengubah atau menghapus produk."
TEMPLATE = ("Produk:\n"
            "Nama: Box Nasi 20x20\n"
            "Ukuran: 20x20x8 cm\n"
            "Harga jual: 2.500\n"
            "Bahan:\n"
            "SH EF 700x565 K125/M125/M125; out 2\n"
            "Lem; 0,01 kg")
HOW = ("Tambah atau ubah produk: kirim form seperti ini (nama yang sama = mengubah):\n\n" + TEMPLATE + "\n\n"
       "Bahan ditulis persis seperti di daftar stok. Lembaran: out 1 atau out 2 (1 lembar jadi 1 atau 2 pcs); "
       "bahan lain: jumlah per pcs. Ukuran dan harga jual boleh dikosongkan.\n"
       "Hapus produk: hapus produk <nama>")
INVALID = "Form produk tidak bisa dibaca"
NOT_FOUND = "Produk \"{}\" tidak ada. Ketik produk untuk melihat daftar."


def _key(name):
    return " ".join(str(name).split()).casefold()


def command_kind(text):
    """'list', 'show', 'remove', 'form' or None."""
    if type(text) is not str:
        return None
    first = next((line for line in text.splitlines() if line.strip()), "")
    if _key(first) in HEADINGS:
        return "form"
    plain = _key(text)
    if plain == "produk":
        return "list"
    if plain.startswith("hapus produk "):
        return "remove"
    if plain.startswith("produk ") and "\n" not in text.strip():
        return "show"
    return None


class FormError(ValueError):
    """An unreadable form; the message says what to fix."""


def _material(name, unit_word, materials):
    """The active material named `name` (a sheet also by category, size either way round, grammage)."""
    found = [m for m in materials if _key(m[1]) == _key(name)]
    if not found:
        key = sheet_key(name)
        found = [m for m in materials if key is not None and m[2] == "sheet" and sheet_key(m[1]) == key]
    if unit_word:
        unit = UNITS.get(unit_word.casefold())
        found = [m for m in found if m[2] == unit]
    if not found:
        raise FormError(f"bahan \"{name}\" tidak ada di stok (tulis persis seperti di daftar stok)")
    if len(found) > 1:
        raise FormError(f"bahan \"{name}\" ada dalam beberapa satuan; tulis satuannya, mis. \"{name}; 0,01 kg\"")
    return found[0]


def _line(line, materials):
    """(material row, out_count, qty_per_piece) of one recipe line."""
    name, separator, value = line.rpartition(";")
    name, value = " ".join(name.split()), " ".join(value.split())
    if not separator or not name or not value:
        raise FormError(f"baris bahan \"{line.strip()}\": tulis \"nama bahan; out 2\" atau \"nama bahan; 0,01 kg\"")
    words = value.casefold().split(" ")
    if words[0] == "out":
        if len(words) != 2 or not words[1].isdigit() or not 1 <= int(words[1]) <= MAX_OUT:
            raise FormError(f"\"{value}\": out ditulis angka bulat 1 sampai {MAX_OUT}, mis. \"out 2\"")
        try:
            material = _material(name, "lembar", materials)
        except FormError:
            if any(_key(m[1]) == _key(name) for m in materials):
                raise FormError(f"\"{name}\" bukan lembaran; tulis jumlah per pcs, mis. \"0,01 kg\"") from None
            raise
        return material, int(words[1]), None
    number, _, unit_word = value.partition(" ")
    if unit_word and unit_word.casefold() not in UNITS:
        raise FormError(f"satuan \"{unit_word}\" tidak dikenal (kg, lembar, pcs, roll, pack)")
    material = _material(name, unit_word, materials)
    try:
        # Per piece amounts are small: a comma is always the decimal point ("0,002 roll").
        qty = _quantity(number, "kg")
    except ValueError:
        raise FormError(f"jumlah \"{number}\" untuk \"{material[1]}\" tidak terbaca") from None
    return material, None, qty


def parse_product(text, materials):
    """{'name', 'size', 'price', 'lines': [(material row, out, qty)]}; materials: (id, name, unit, stock)."""
    if len(text) > FORM_LIMIT:
        raise FormError(f"form terlalu panjang (paling banyak {FORM_LIMIT} huruf)")
    lines = [line for line in text.splitlines() if line.strip()]
    fields, recipe, in_recipe = {}, [], False
    for line in lines[1:]:
        label, separator, value = line.partition(":")
        field = LABELS.get(_key(label)) if separator else None
        if field is not None and field not in fields and not (in_recipe and ";" in line):
            if field == "materials":
                in_recipe = True
                if value.strip():
                    recipe.append(value)
            else:
                fields[field] = " ".join(value.split())
            continue
        if not in_recipe:
            raise FormError(f"baris \"{line.strip()}\" tidak dikenal; isi Nama, Ukuran, Harga jual, lalu Bahan")
        recipe.append(line)
    name = fields.get("name", "")
    if not name:
        raise FormError("Nama produk wajib diisi")
    if len(name) > NAME_LIMIT or "\u0000" in name:
        raise FormError(f"nama produk paling banyak {NAME_LIMIT} huruf")
    size = fields.get("size") or None
    if size in ("-",):
        size = None
    if size is not None and (len(size) > SIZE_LIMIT or "\u0000" in size):
        raise FormError(f"ukuran paling banyak {SIZE_LIMIT} huruf")
    price = fields.get("price") or None
    if price in ("-",):
        price = None
    if price is not None:
        try:
            price = _price(price)
        except ValueError:
            raise FormError(f"harga jual \"{price}\" tidak terbaca; tulis mis. 2.500") from None
        if price <= 0:
            raise FormError("harga jual harus lebih dari 0")
    if not recipe:
        raise FormError("Bahan wajib diisi: satu baris per bahan")
    if len(recipe) > MAX_LINES:
        raise FormError(f"{len(recipe)} bahan; paling banyak {MAX_LINES}")
    parsed = [_line(line, materials) for line in recipe]
    seen = set()
    for material, _, _ in parsed:
        if material[0] in seen:
            raise FormError(f"bahan \"{material[1]}\" ditulis dua kali")
        seen.add(material[0])
    return {"name": name, "size": size, "price": price, "lines": parsed}


def _per_piece(name, unit, out_count, qty):
    if out_count is not None:
        share = (Decimal(1) / out_count).quantize(Decimal("0.0001")).normalize()
        return f"- {name}: out {out_count} ({quantity_text(share, 'sheet')} per pcs)"
    return f"- {name}: {quantity_text(qty, unit)} per pcs"


def detail(product, lines, show_price):
    """The text of one product: (product_id, name, size, sale_price) and its recipe lines."""
    _, name, size, price = product
    text = [f"📦 {name}"]
    if size:
        text.append(f"Ukuran: {size}")
    if show_price:
        text.append("Harga jual: " + ("-" if price is None else rupiah(price)))
    text.append("Bahan:")
    text += [_per_piece(material, unit, out_count, qty) for _, _, material, unit, out_count, qty in lines]
    return "\n".join(text)


class Products:
    def __init__(self, transactions):
        self._transactions = transactions

    def handle(self, actor, text):
        """Replies for the produk commands and form; None for any other text."""
        kind = command_kind(text)
        if kind is None:
            return None
        if not _private(actor):
            chat = getattr(actor, "chat_id", None)
            return [Reply(chat, DENIED)] if type(chat) is int else []
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None:
                return [Reply(actor.chat_id, DENIED)]
            decider = access[0] in DECIDERS
            if kind == "list":
                return [Reply(actor.chat_id, self._list(tx, decider))]
            if kind == "show":
                return [Reply(actor.chat_id, self._show(tx, " ".join(text.split())[len("produk "):], decider))]
            if not decider:
                return [Reply(actor.chat_id, ONLY_DECIDERS)]
            if kind == "remove":
                return self._remove(tx, actor, " ".join(text.split())[len("hapus produk "):], access)
            return self._save(tx, actor, text, access)

    @staticmethod
    def _recipes(tx):
        recipes = {}
        for line in tx.product_lines():
            recipes.setdefault(line[0], []).append(line)
        return recipes

    def _list(self, tx, decider):
        rows = tx.products()
        tail = "\n\n" + HOW if decider else ""
        if not rows:
            return "Belum ada produk." + tail
        recipes = self._recipes(tx)
        lines, size = [f"Produk ({len(rows)}):"], 0
        for shown, (product_id, name, product_size, price) in enumerate(rows):
            parts = [name] + ([product_size] if product_size else [])
            if decider and price is not None:
                parts.append(rupiah(price))
            parts.append(f"{len(recipes.get(product_id, []))} bahan")
            line = "- " + " · ".join(parts)
            if size + 1 + len(line) > LIST_BUDGET:
                lines.append(f"... dan {len(rows) - shown} produk lain")
                break
            lines.append(line)
            size += 1 + len(line)
        lines.append("Ketik produk <nama> untuk melihat bahannya.")
        return "\n".join(lines) + ("\n\nHapus produk: hapus produk <nama>" if decider else "")

    def _show(self, tx, name, decider):
        found = tx.product_by_name(name)
        if found is None:
            return NOT_FOUND.format(name)
        product = next(row for row in tx.products() if row[0] == found[0])
        return detail(product, self._recipes(tx).get(found[0], []), decider)

    @staticmethod
    def _notice(access, done):
        role, member, owner_id = access
        if role == "owner":
            return []
        return [Reply(owner_id, f"ℹ️ {member} ({ROLE_NAMES[role]}) {done}")]

    def _remove(self, tx, actor, name, access):
        found = tx.product_by_name(name)
        if found is None:
            return [Reply(actor.chat_id, NOT_FOUND.format(name))]
        tx.remove_product(found[0], operator_reference(actor.user_id))
        done = f"menghapus produk {found[1]}."
        return ([Reply(actor.chat_id, f"Produk {found[1]} dihapus. Ketik produk untuk melihat daftar.")]
                + self._notice(access, done))

    def _save(self, tx, actor, text, access):
        try:
            product = parse_product(text, tx.active_materials())
        except FormError as error:
            return [Reply(actor.chat_id, f"{INVALID}: {error}.\n\nContoh:\n{TEMPLATE}")]
        existing = tx.product_by_name(product["name"])
        lines = [(material[0], out_count, qty) for material, out_count, qty in product["lines"]]
        product_id = tx.save_product(None if existing is None else existing[0], product["name"], product["size"],
                                     product["price"], lines, operator_reference(actor.user_id))
        saved = next(row for row in tx.products() if row[0] == product_id)
        shown = detail(saved, self._recipes(tx).get(product_id, []), True)
        verb = "tersimpan" if existing is None else "diperbarui"
        replies = [Reply(actor.chat_id, f"✅ Produk {verb}.\n{shown}\nKetik produk untuk melihat semua produk.")]
        return replies + self._notice(access, ("menambah" if existing is None else "mengubah") + " produk:\n" + shown)
