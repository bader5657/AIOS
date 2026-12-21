"""Produk dan resep bahan (rencana No 7, docs/business/produk_resep.md).

Owner decisions 2026-12-10:
- The Owner and Admins add, change and remove products; the Owner is told
  when an Admin does.
- A product may use more than one material: a sheet with its out (1 sheet
  gives `out` pieces) and anything else with a quantity per piece.
- A product has a size and a sale price.
No 9 (HPP, docs/business/hpp.md) adds how it is joined (lem, stitching,
langsung), a buy price for a product bought ready-made, the daily work it
needs, and the HPP and profit, shown to the Owner only.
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
import secrets
import threading
import time

from core.app import product_costs as costs
from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import ROLE_NAMES, _access, operator_reference, owner_chat
from core.app.goods_receipt_form import UNITS, _price, _quantity, quantity_text, rupiah
from core.app.order_receipts import sheet_key
from core.app.product_photo import drafts, loose_text
from core.app.product_units import MAX_BUNDLE, SINGLE, UnitError, per_piece, price_text, rounded, split_price_unit

HEADINGS = ("produk:", "produk baru:")
HOW_COMMANDS = ("tambah produk",)  # bare "ubah produk" picks a product (record_edits.py)
LABELS = {"nama": "name", "ukuran": "size", "harga jual": "price", "harga": "price", "bahan": "materials",
          "sambungan": "joining", "beli jadi": "buy", "harga beli": "buy", "kerja": "work",
          "isi ikat": "bundle", "isi coli": "bundle", "isi": "bundle"}
SECTIONS = ("materials", "work")
JOININGS = {"lem": "lem", "stitching": "stitching", "stitch": "stitching", "jahit": "stitching",
            "langsung": "langsung", "tanpa lem": "langsung"}
MAX_WORK = 10
FORM_LIMIT = 3000
NAME_LIMIT = 80
SIZE_LIMIT = 40
MAX_LINES = 20
MAX_OUT = 99
LIST_BUDGET = 3500
DECIDERS = {"owner", "admin"}
ONLY_DECIDERS = "Hanya Owner dan Admin yang bisa menambah, mengubah atau menghapus produk."
ONLY_OWNER = "Hanya Owner yang bisa melihat dan mengatur biaya dan HPP."
TEMPLATE = ("Produk:\n"
            "Nama: Box Nasi 20x20\n"
            "Ukuran: 20x20x8 cm\n"
            "Harga jual: 2.500\n"
            "Sambungan: lem\n"
            "Bahan:\n"
            "SH EF 700x565 K125/M125/M125; out 2\n"
            "Lem; 0,01 kg\n"
            "Kerja:\n"
            "Pond; 2.000 per hari")
# Cara and form are two messages: the form alone is easy to copy.
HOW = ("Tambah atau ubah produk: salin form berikut, ganti isinya, lalu kirim (nama yang sama = mengubah).\n\n"
       "Bahan ditulis persis seperti di daftar stok. Lembaran: out 1 atau out 2 (1 lembar jadi 1 atau 2 pcs); "
       "bahan lain: jumlah per pcs. Sambungan: lem, stitching atau langsung. Kerja: pekerjaan dari daftar biaya "
       "dan berapa pcs selesai sehari. Produk yang dibeli jadi: Beli jadi: <harga per pcs> (Bahan boleh kosong). "
       "Harga boleh per kodi (20 lembar) atau per ikat/coli: \"Harga jual: 30.000 per kodi\"; "
       "untuk ikat tulis juga isinya: \"Isi ikat: 50\". "
       "Selain Nama, semua boleh dikosongkan.\n"
       "Banyak produk sekaligus dari daftar tulisan tangan: kirim fotonya dengan keterangan baca produk.\n"
       "Dari Excel/CSV (kolom Nama, Ukuran, out 1, out 2): kirim berkasnya dengan keterangan baca produk.\n"
       "Hapus produk: hapus produk <nama>")
INVALID = "Form produk tidak bisa dibaca"
NOT_FOUND = "Produk \"{}\" tidak ada. Ketik produk untuk melihat daftar."
# Baca produk (docs/business/baca_produk.md): Simpan / Batal on a photo preview.
CONFIRM = re.compile(r"pf:([0-9a-f]{32})")
CANCEL = re.compile(r"pfx:([0-9a-f]{32})")
DRAFT_SECONDS = 15 * 60
PHOTO_START = "baca produk"
PREVIEW_BUDGET = 3900


def _units(tx):
    """{product_id: (sale_unit, buy_unit, pieces in an ikat)}; {} before migration 0026."""
    return tx.product_units() if tx.units_ready() else {}


def _key(name):
    return " ".join(str(name).split()).casefold()


def command_kind(text):
    """'list', 'show', 'how', 'remove', 'form', 'costs', 'cost', 'hpp' or None."""
    if type(text) is not str:
        return None
    cost = costs.command_kind(text)
    if cost is not None:
        return cost
    first = next((line for line in text.splitlines() if line.strip()), "")
    if _key(first) in HEADINGS:
        return "form"
    plain = _key(text)
    if plain == "produk":
        return "list"
    if plain in HOW_COMMANDS:
        return "how"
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


def _work(line, rates):
    """(rate row, pieces_per_day) of one work line: `Pond; 2.000 per hari`."""
    name, separator, value = line.rpartition(";")
    name, value = " ".join(name.split()), " ".join(value.split()).casefold()
    value = value.removesuffix(" per hari").removesuffix(" pcs").strip()
    if not separator or not name or not value:
        raise FormError(f"baris kerja \"{line.strip()}\": tulis \"nama pekerjaan; 2.000 per hari\"")
    found = [rate for rate in rates if _key(rate[1]) == _key(name)]
    if not found:
        raise FormError(f"pekerjaan \"{name}\" belum ada di biaya; atur dulu, mis. \"biaya {name}: 135.000 per hari\"")
    if found[0][3]:
        raise FormError(f"\"{found[0][1]}\" biaya per bulan, sudah dibagi otomatis; tidak perlu ditulis di Kerja")
    try:
        pieces = _quantity(value, "pcs")
    except ValueError:
        pieces = None
    if pieces is None or pieces != pieces.to_integral_value() or pieces > 10_000_000:
        raise FormError(f"\"{value}\" untuk {found[0][1]}: tulis jumlah pcs bulat yang selesai sehari, mis. 2.000")
    return found[0], int(pieces)


def parse_product(text, materials, rates=()):
    """{'name', 'size', 'price', 'joining', 'buy', 'lines': [(material row, out, qty)],
    'work': [(rate row, pieces per day)]}; materials: (id, name, unit, stock); rates: cost rates."""
    if len(text) > FORM_LIMIT:
        raise FormError(f"form terlalu panjang (paling banyak {FORM_LIMIT} huruf)")
    lines = [line for line in text.splitlines() if line.strip()]
    fields, sections, section = {}, {"materials": [], "work": []}, None
    for line in lines[1:]:
        label, separator, value = line.partition(":")
        field = LABELS.get(_key(label)) if separator else None
        if field is not None and field not in fields and not (section and ";" in line):
            if field in SECTIONS:
                section = field
                fields[field] = True
                if value.strip():
                    sections[field].append(value)
            else:
                fields[field] = " ".join(value.split())
            continue
        if section is None:
            raise FormError(f"baris \"{line.strip()}\" tidak dikenal; isi Nama, Ukuran, Harga jual, lalu Bahan")
        sections[section].append(line)
    name = fields.get("name", "")
    if not name:
        raise FormError("Nama produk wajib diisi")
    if len(name) > NAME_LIMIT or "\u0000" in name:
        raise FormError(f"nama produk paling banyak {NAME_LIMIT} huruf")
    size = _blank(fields.get("size"))
    if size is not None and (len(size) > SIZE_LIMIT or "\u0000" in size):
        raise FormError(f"ukuran paling banyak {SIZE_LIMIT} huruf")
    price, sale_unit = _money_unit(fields.get("price"), "harga jual")
    buy, buy_unit = _money_unit(fields.get("buy"), "harga beli jadi")
    bundle = _bundle(fields.get("bundle"))
    if bundle is None and "ikat" in (sale_unit, buy_unit):
        raise FormError("harga per ikat: tulis juga isinya, mis. \"Isi ikat: 50\"")
    joining = _blank(fields.get("joining"))
    if joining is not None:
        if _key(joining) not in JOININGS:
            raise FormError(f"sambungan \"{joining}\": tulis lem, stitching atau langsung")
        joining = JOININGS[_key(joining)]
    recipe, work = sections["materials"], sections["work"]
    if not recipe and buy is None:
        raise FormError("Bahan wajib diisi: satu baris per bahan (atau Beli jadi: harga per pcs)")
    if len(recipe) > MAX_LINES:
        raise FormError(f"{len(recipe)} bahan; paling banyak {MAX_LINES}")
    if len(work) > MAX_WORK:
        raise FormError(f"{len(work)} pekerjaan; paling banyak {MAX_WORK}")
    parsed = [_line(line, materials) for line in recipe]
    seen = set()
    for material, _, _ in parsed:
        if material[0] in seen:
            raise FormError(f"bahan \"{material[1]}\" ditulis dua kali")
        seen.add(material[0])
    jobs = [_work(line, rates) for line in work]
    if len({rate[0] for rate, _ in jobs}) != len(jobs):
        raise FormError("pekerjaan yang sama ditulis dua kali")
    return {"name": name, "size": size, "price": price, "joining": joining, "buy": buy, "lines": parsed,
            "work": jobs, "sale_unit": sale_unit, "buy_unit": buy_unit, "bundle": bundle}


def _blank(value):
    return None if value in (None, "", "-") else value


def _money(value, what):
    value = _blank(value)
    if value is None:
        return None
    try:
        amount = _price(value)
    except ValueError:
        raise FormError(f"{what} \"{value}\" tidak terbaca; tulis mis. 2.500") from None
    if amount <= 0:
        raise FormError(f"{what} harus lebih dari 0")
    return amount


def _money_unit(value, what):
    """(price, unit) of `2.500`, `30.000 per kodi` or `75.000/ikat`; unit None without a price."""
    value = _blank(value)
    if value is None:
        return None, None
    try:
        raw, unit = split_price_unit(value)
    except UnitError as error:
        raise FormError(str(error)) from None
    return _money(raw, what), unit


def _bundle(value):
    value = _blank(value)
    if value is None:
        return None
    text = _key(value)
    for word in (" pcs", " lbr", " lembar"):
        text = text.removesuffix(word)
    if not text.replace(".", "").isdigit() or not 1 <= int(text.replace(".", "")) <= MAX_BUNDLE:
        raise FormError(f"isi ikat \"{value}\": tulis jumlah lembar, mis. 50")
    return int(text.replace(".", ""))


def piece_prices(product, units):
    """(sale price, buy price) per piece of a products() row, rounded to rupiah; None when unknown."""
    sale_unit, buy_unit, bundle = units.get(product[0], (None, None, None))
    sale, buy = per_piece(product[3], sale_unit, bundle), per_piece(product[5], buy_unit, bundle)
    return (None if sale is None else rounded(sale)), (None if buy is None else rounded(buy))


def piece_costs(tx):
    """{product_id: estimated HPP per piece} of the active products whose HPP is complete (No 9): the
    cheaper of made here and bought ready-made, or the buy price of a product that is only bought.
    Products without a complete HPP are left out. For the Owner only; {} before migration 0023."""
    if not tx.costs_ready():
        return {}
    recipes, works = Products._grouped(tx.product_lines()), Products._grouped(tx.product_work())
    rates, lookup, units = tx.cost_rates(), Products._lookup(tx), _units(tx)
    result = {}
    for row in tx.products():
        _, buy = piece_prices(row, units)
        recipe, work = recipes.get(row[0], []), works.get(row[0], [])
        if recipe or work:
            cost = costs.hpp(recipe, work, rates, lookup)
            if cost["missing"]:
                continue
            result[row[0]] = cost["total"] if buy is None else min(cost["total"], Decimal(buy))
        elif buy is not None:
            result[row[0]] = Decimal(buy)
    return result


def _price_line(price, unit, bundle):
    if not unit or unit in SINGLE:
        return f"{rupiah(price)} per {unit or 'pcs'}"
    return f"{price_text(price, unit)} ({rupiah(rounded(per_piece(price, unit, bundle)))} per pcs)"


def _per_piece(name, unit, out_count, qty):
    if out_count is not None:
        share = (Decimal(1) / out_count).quantize(Decimal("0.0001")).normalize()
        return f"- {name}: out {out_count} ({quantity_text(share, 'sheet')} per pcs)"
    return f"- {name}: {quantity_text(qty, unit)} per pcs"


def detail(product, lines, show_price, work=(), units=None):
    """The text of one product: (product_id, name, size, sale_price, joining, buy_price), its recipe and work;
    units: (sale_unit, buy_unit, pieces in an ikat) with migration 0026."""
    _, name, size, price, joining, buy = product
    sale_unit, buy_unit, bundle = units or (None, None, None)
    text = [f"📦 {name}"]
    if size:
        text.append(f"Ukuran: {size}")
    if joining:
        text.append(f"Sambungan: {joining}")
    if bundle:
        text.append(f"Isi ikat: {bundle} pcs")
    if show_price:
        text.append("Harga jual: " + ("-" if price is None else
                                      rupiah(price) if not sale_unit or sale_unit == "pcs" else
                                      _price_line(price, sale_unit, bundle)))
        if buy is not None:
            text.append(f"Beli jadi: {_price_line(buy, buy_unit, bundle)}")
    if lines:
        text.append("Bahan:")
        text += [_per_piece(material, unit, out_count, qty) for _, _, material, unit, out_count, qty in lines]
    if work:
        text.append("Kerja:")
        text += [f"- {rate}: {pieces:,} pcs per hari".replace(",", ".") for _, _, rate, _, pieces in work]
    return "\n".join(text)


def _plain_number(value):
    return format(Decimal(value).normalize(), ",f").replace(",", "#").replace(".", ",").replace("#", ".")


def _form_price(price, unit):
    if price is None:
        return ""
    return _plain_number(price) + ("" if unit in (None, "pcs") else f" per {unit}")


def product_form(product, lines, work=(), units=None):
    """The `Produk:` form of a saved product, filled in, for ubah produk (rencana M1b-2): sent back as it is,
    it saves the same product. product: a products() row; lines / work: its product_lines() / product_work()
    rows; units: (sale_unit, buy_unit, pieces in an ikat) with migration 0026."""
    _, name, size, price, joining, buy = product
    sale_unit, buy_unit, bundle = units or (None, None, None)
    text = ["Produk:", f"Nama: {name}", f"Ukuran: {size or ''}", f"Harga jual: {_form_price(price, sale_unit)}",
            f"Sambungan: {joining or ''}", f"Beli jadi: {_form_price(buy, buy_unit)}",
            f"Isi ikat: {bundle or ''}", "Bahan:"]
    for _, _, material, unit, out_count, qty in lines:
        text.append(f"{material}; out {out_count}" if out_count is not None
                    else f"{material}; {quantity_text(qty, unit)}")
    text.append("Kerja:")
    text += [f"{rate}; {pieces} per hari" for _, _, rate, _, pieces in work]
    return "\n".join(text)


def photo_caption(text):
    """Whether a photo caption (or a reply to a photo) asks to read a product list."""
    return type(text) is str and _key(text) == PHOTO_START


class Products:
    def __init__(self, transactions, clock=time.monotonic):
        self._transactions = transactions
        # Product lists read from a photo, waiting for Simpan: token -> (user, chat, [forms], deadline).
        # Kept in memory only: a restart drops them and the photo is simply sent again.
        self._drafts, self._lock, self._clock = {}, threading.Lock(), clock

    def owner_chat(self):
        """The active Owner's Telegram ID, for paid-reader alerts on photos."""
        return owner_chat(self._transactions)

    def authorized(self, actor):
        """Owner or Admin in a private chat; checked before a product-list photo is downloaded."""
        if not _private(actor):
            return False
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            return access is not None and access[0] in DECIDERS

    def prepare_photo(self, actor, rows, source="foto"):
        """The forms and the preview of a product list read from a photo (product_photo.rows_from_reading),
        with Simpan / Batal when at least one product is complete."""
        if not _private(actor):
            return [Reply(actor.chat_id, DENIED)] if type(getattr(actor, "chat_id", None)) is int else []
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None:
                return [Reply(actor.chat_id, DENIED)]
            if access[0] not in DECIDERS:
                return [Reply(actor.chat_id, ONLY_DECIDERS)]
            existing = {_key(row[1]) for row in tx.products()}
            found = drafts(rows, tx.active_materials(), existing)
        ready = [draft for draft in found if not draft["problems"]]
        waiting = [draft for draft in found if draft["problems"]]
        tail = []
        loose = loose_text(rows.get("loose"))
        if loose:
            tail.append(loose)
        if rows.get("unclear"):
            tail.append(f"⚠️ Kurang jelas di {source}: " + "; ".join(rows["unclear"]) + ". Cocokkan dengan kertasnya.")
        if waiting:
            tail.append(f"Yang ⚠️ ({len(waiting)}) tidak ikut disimpan. Formnya ada di pesan di atas: salin, "
                        "lengkapi, lalu kirim satu per satu.")
        if ready:
            tail.append(f"✅ Simpan menyimpan {len(ready)} produk bertanda ✅ (harga jual kosong, bisa diisi nanti "
                        "lewat form). Berlaku 15 menit.")
        else:
            tail.append("Belum ada produk yang lengkap, jadi tidak ada tombol Simpan.")
        # One Telegram message holds 4096 characters; the rows give way, never the summary and the button.
        budget = PREVIEW_BUDGET - sum(len(line) + 1 for line in tail)
        shown = [f"Periksa produk dari {source} ({len(found)} barang):"]
        for number, draft in enumerate(found):
            parts = [draft["name"]] + ([draft["size"]] if draft["size"] else [])
            parts += [line.replace("; ", " ") for line in draft["lines"]]
            mark = "⚠️" if draft["problems"] else "✅"
            block = [f"{mark} " + " · ".join(parts)] + [f"   - {problem}" for problem in draft["problems"]]
            size = sum(len(line) + 1 for line in shown + block)
            if size > budget:
                shown.append(f"... dan {len(found) - number} barang lain (ketik produk setelah Simpan).")
                break
            shown += block
        shown += tail
        replies = [Reply(actor.chat_id, draft["form"]) for draft in waiting]
        if not ready:
            return replies + [Reply(actor.chat_id, "\n".join(shown))]
        token = secrets.token_hex(16)
        with self._lock:
            now = self._clock()
            self._drafts = {key: draft for key, draft in self._drafts.items()
                            if draft[3] > now and draft[0] != actor.user_id}  # one draft per person
            self._drafts[token] = (actor.user_id, actor.chat_id, [draft["form"] for draft in ready],
                                   now + DRAFT_SECONDS)
        return replies + [Reply(actor.chat_id, "\n".join(shown),
                                (("✅ Simpan", "pf:" + token), ("❌ Batal", "pfx:" + token)))]

    def press(self, actor, data):
        """Simpan / Batal on a product-list preview; None if the data is not ours."""
        confirm = CONFIRM.fullmatch(data) if type(data) is str else None
        cancel = CANCEL.fullmatch(data) if type(data) is str else None
        if confirm is None and cancel is None:
            return None
        if not _private(actor):
            return [Reply(actor.chat_id, DENIED)] if type(getattr(actor, "chat_id", None)) is int else []
        token = (confirm or cancel).group(1)
        with self._lock:
            draft = self._drafts.get(token)
            if draft is None or draft[:2] != (actor.user_id, actor.chat_id):
                return [Reply(actor.chat_id, "Pratinjau ini sudah tidak berlaku. Kirim fotonya lagi bila perlu.")]
            del self._drafts[token]  # taken while saving: a double tap never saves twice
        if cancel is not None:
            return [Reply(actor.chat_id, "Dibatalkan, tidak ada yang disimpan.")]
        if self._clock() >= draft[3]:
            return [Reply(actor.chat_id, "Pratinjau sudah lewat 15 menit. Kirim fotonya lagi.")]
        try:
            return self._save_drafts(actor, draft[2])
        except Exception:
            with self._lock:  # nothing was committed: the same Simpan can be pressed again
                self._drafts.setdefault(token, draft)
            raise

    def _save_drafts(self, actor, forms):
        """Save the complete products of a photo preview in one transaction."""
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None:
                return [Reply(actor.chat_id, DENIED)]
            if access[0] not in DECIDERS:
                return [Reply(actor.chat_id, ONLY_DECIDERS)]
            saved, skipped = [], []
            for form in forms:
                try:
                    product = parse_product(form, tx.active_materials())
                except FormError as error:  # the stock changed since the preview
                    skipped.append(f"{form.splitlines()[1][len('Nama: '):]}: {error}")
                    continue
                if tx.product_by_name(product["name"]) is not None:
                    skipped.append(f"{product['name']}: sudah ada")
                    continue
                tx.save_product(None, product["name"], product["size"], None,
                                [(material[0], out_count, qty) for material, out_count, qty in product["lines"]],
                                operator_reference(actor.user_id))
                saved.append(product["name"])
        text = [f"✅ {len(saved)} produk tersimpan: " + ", ".join(saved) + "." if saved
                else "Tidak ada produk yang tersimpan."]
        if skipped:
            text.append("Tidak disimpan: " + "; ".join(skipped) + ".")
        text.append("Ketik produk untuk melihat daftar, produk <nama> untuk bahannya.")
        notice = self._notice(access, "menambah produk dari foto: " + ", ".join(saved) + ".") if saved else []
        return [Reply(actor.chat_id, "\n".join(text))] + notice

    def handle(self, actor, text):
        """Replies for the produk, biaya and hpp commands and the form; None for any other text."""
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
            role = access[0]
            decider = role in DECIDERS
            if kind in ("costs", "cost_how", "cost_form", "cost", "hpp"):
                if role != "owner":
                    return [Reply(actor.chat_id, ONLY_OWNER)]
                if kind == "costs":
                    return [Reply(actor.chat_id, part) for part in self._costs(tx)]
                if kind == "cost_how":
                    return [Reply(actor.chat_id, costs.HOW), Reply(actor.chat_id, costs.TEMPLATE)]
                if kind == "cost_form":
                    return [Reply(actor.chat_id, self._cost_form(tx, actor, text))]
                if kind == "cost":
                    return [Reply(actor.chat_id, self._set_cost(tx, actor, text))]
                return [Reply(actor.chat_id, self._hpp(tx))]
            if kind == "list":
                return [Reply(actor.chat_id, part) for part in self._list(tx, decider)]
            if kind == "show":
                return [Reply(actor.chat_id, self._show(tx, " ".join(text.split())[len("produk "):], role))]
            if not decider:
                return [Reply(actor.chat_id, ONLY_DECIDERS)]
            if kind == "how":
                return [Reply(actor.chat_id, HOW), Reply(actor.chat_id, TEMPLATE)]
            if kind == "remove":
                return self._remove(tx, actor, " ".join(text.split())[len("hapus produk "):], access)
            return self._save(tx, actor, text, access)

    @staticmethod
    def _grouped(rows):
        grouped = {}
        for row in rows:
            grouped.setdefault(row[0], []).append(row)
        return grouped

    @staticmethod
    def _lookup(tx):
        orders = tx.order_prices() if tx.orders_ready() else []
        return costs.prices(tx.last_prices(), orders)

    def _list(self, tx, decider):
        rows = tx.products()
        if not rows:
            return ["Belum ada produk.\n\n" + HOW, TEMPLATE] if decider else ["Belum ada produk."]
        recipes = self._grouped(tx.product_lines())
        units = _units(tx)
        lines, size = [f"Produk ({len(rows)}):"], 0
        for shown, (product_id, name, product_size, price, joining, buy) in enumerate(rows):
            parts = [name] + ([product_size] if product_size else []) + ([joining] if joining else [])
            if decider and price is not None:
                unit = units.get(product_id, (None,))[0]
                parts.append(rupiah(price) + ("" if unit in (None, "pcs") else f"/{unit}"))
            count = len(recipes.get(product_id, []))
            parts.append(f"{count} bahan" if count or buy is None else "beli jadi")
            line = "- " + " · ".join(parts)
            if size + 1 + len(line) > LIST_BUDGET:
                lines.append(f"... dan {len(rows) - shown} produk lain")
                break
            lines.append(line)
            size += 1 + len(line)
        lines.append("Ketik produk <nama> untuk melihat bahannya.")
        return ["\n".join(lines) + ("\n\nTambah atau ubah produk: ketik tambah produk. Ubah produk: ubah produk. "
                                     "Hapus produk: hapus produk"
                                     if decider else "")]

    def _detail(self, tx, product_id, role):
        product = next(row for row in tx.products() if row[0] == product_id)
        lines = self._grouped(tx.product_lines()).get(product_id, [])
        work = self._grouped(tx.product_work()).get(product_id, [])
        units = _units(tx)
        text = detail(product, lines, role in DECIDERS, work, units.get(product_id))
        if role == "owner" and tx.costs_ready():
            cost = costs.hpp(lines, work, tx.cost_rates(), self._lookup(tx))
            sale, buy = piece_prices(product, units)
            text += "\n\n" + "\n".join(costs.summary(cost, sale, buy, bool(lines or work)))
        return text

    def _show(self, tx, name, role):
        found = tx.product_by_name(name)
        if found is None:
            return NOT_FOUND.format(name)
        return self._detail(tx, found[0], role)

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
            product = parse_product(text, tx.active_materials(), tx.cost_rates())
        except FormError as error:
            return [Reply(actor.chat_id, f"{INVALID}: {error}.\n\nContoh:\n{TEMPLATE}")]
        units = tx.units_ready()
        if not units and ({product["sale_unit"], product["buy_unit"]} - {None, "pcs"} or product["bundle"]):
            return [Reply(actor.chat_id, "Harga per kodi/ikat dan isi ikat belum dipasang di server "
                                         "(migrasi 0026). Tulis harga per pcs dulu.")]
        existing = tx.product_by_name(product["name"])
        lines = [(material[0], out_count, qty) for material, out_count, qty in product["lines"]]
        extra = dict(sale_unit=product["sale_unit"], buy_unit=product["buy_unit"],
                     bundle=product["bundle"]) if units else {}
        product_id = tx.save_product(None if existing is None else existing[0], product["name"], product["size"],
                                     product["price"], lines, operator_reference(actor.user_id),
                                     joining=product["joining"], buy_price=product["buy"],
                                     work=[(rate[0], pieces) for rate, pieces in product["work"]], **extra)
        verb = "tersimpan" if existing is None else "diperbarui"
        replies = [Reply(actor.chat_id, f"✅ Produk {verb}.\n{self._detail(tx, product_id, access[0])}\n"
                                        "Ketik produk untuk melihat semua produk.")]
        shown = self._detail(tx, product_id, "admin")  # the Owner's notice: without the HPP
        return replies + self._notice(access, ("menambah" if existing is None else "mengubah") + " produk:\n" + shown)

    @staticmethod
    def _costs(tx):
        """The list; with no rates the cara and the form follow, each its own message."""
        rates = tx.cost_rates()
        if not rates:
            return ["Belum ada biaya.\n\n" + costs.HOW, costs.TEMPLATE]
        return ["Biaya:\n" + "\n".join(costs.rate_text(rate) for rate in rates) + "\n\n" + costs.LIST_TAIL]

    @staticmethod
    def _cost_form(tx, actor, text):
        """Each line of the `Biaya:` form, as if typed `biaya <line>`; one answer per line."""
        try:
            commands = costs.form_lines(text)
        except ValueError:
            return f"Paling banyak {costs.MAX_LINES} biaya sekali kirim."
        return "\n".join(Products._set_cost(tx, actor, command) for command in commands)

    @staticmethod
    def _set_cost(tx, actor, text):
        if not tx.costs_ready():
            return "Biaya belum dipasang di server (migrasi 0023)."
        try:
            name, amount, per_month, days = costs.parse_cost(text)
        except ValueError:
            return costs.INVALID
        found = next((rate for rate in tx.cost_rates() if _key(rate[1]) == _key(name)), None)
        if amount == 0:
            if found is None:
                return f"Biaya \"{name}\" tidak ada. Ketik biaya untuk melihat daftar."
            users = [product for product in tx.products()
                     if any(row[3] == found[0] for row in tx.product_work() if row[0] == product[0])]
            if users:
                return (f"Biaya {found[1]} masih dipakai di produk: " + ", ".join(p[1] for p in users)
                        + ". Hapus dari bagian Kerja produk itu dulu.")
            tx.remove_cost_rate(found[0])
            return f"Biaya {found[1]} dihapus. Ketik biaya untuk melihat daftar."
        if found is not None and per_month and any(row[3] == found[0] for row in tx.product_work()):
            # A daily wage that products list under Kerja stays daily.
            return (f"{found[1]} dipakai di bagian Kerja produk, jadi tetap per hari. Hapus dulu dari Kerja "
                    "produk itu bila ingin menjadikannya per bulan.")
        tx.set_cost_rate(None if found is None else found[0], name, amount, per_month, days,
                         operator_reference(actor.user_id))
        shown = costs.rate_text((None, name, amount, per_month, days))[2:]
        return f"Biaya tersimpan: {shown}. Ketik biaya untuk melihat semua."

    def _hpp(self, tx):
        if not tx.costs_ready():
            return "HPP belum dipasang di server (migrasi 0023)."
        rows = tx.products()
        if not rows:
            return "Belum ada produk. Ketik produk untuk cara menambah."
        recipes, works = self._grouped(tx.product_lines()), self._grouped(tx.product_work())
        rates, lookup = tx.cost_rates(), self._lookup(tx)
        units = _units(tx)
        lines, size = ["HPP per pcs (perkiraan):"], 0
        for shown, row in enumerate(rows):
            product_id, name = row[0], row[1]
            price, buy = piece_prices(row, units)
            recipe, work = recipes.get(product_id, []), works.get(product_id, [])
            made = bool(recipe or work)
            cost = costs.hpp(recipe, work, rates, lookup)
            if made and cost["missing"]:
                parts = [f"HPP sementara {costs.money(cost['total'])} ⚠️ harga bahan belum lengkap"]
            else:
                base = cost["total"] if made else Decimal(buy)
                parts = [f"HPP {costs.money(base)}" + ("" if made else " (beli jadi)")
                         + (" ⚠️" if made and not cost["work"] else "")]
                if made and buy is not None:
                    parts.append(f"beli jadi {rupiah(buy)}")
                    base = min(base, Decimal(buy))
                if price is not None:
                    profit = price - base
                    parts.append(f"jual {rupiah(price)} · " + (f"laba {costs.money(profit)}" if profit >= 0
                                                                 else f"rugi {costs.money(-profit)}"))
            line = f"- {name}: " + " · ".join(parts)
            if size + 1 + len(line) > LIST_BUDGET:
                lines.append(f"... dan {len(rows) - shown} produk lain")
                break
            lines.append(line)
            size += 1 + len(line)
        lines.append("⚠️ = belum lengkap (harga bahan, atau upah di bagian Kerja, belum ada). "
                     "Laba memakai yang lebih murah: bikin sendiri atau beli jadi. Rincian: produk <nama>.")
        return "\n".join(lines)
