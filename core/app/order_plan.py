"""🗺️ Rencana pesanan: Perencana (Otak O9, docs/business/perencana.md).

The Planner turns a goal into ordered steps, computed by code from the records (no AI, nothing changed):

- `rencana`: every order not yet fully sent;
- `rencana P-12`: one order;
- `rencana 500 Produk Uji A`: "what if this order came in", counted together with the orders not yet sent.

Steps: 1 finished goods (ordered minus stock = to produce), 2 materials for that production (product
recipe: 1/out sheets or qty per piece, against material stock plus what open POs still bring), 3 what to buy
and from whom it usually comes (Ingatan M3), 4 record production and send the orders. Each step names the
command that does it, so the plan joins the work already there. Owner and Admin.
"""
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import ROUND_CEILING, Decimal
import re

from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import _access
from core.app.goods_receipt_form import quantity_text
from core.app.order_receipts import TOLERANCE
from core.app.product_units import UNITS, UnitError, parse_amount, pieces_text

DECIDERS = {"owner", "admin"}
ONLY_DECIDERS = "Rencana pesanan hanya untuk Owner dan Admin."
NOT_READY = "Rencana pesanan perlu fitur penjualan dan stok barang jadi yang sudah dipasang."
HOW = ("Tulis: rencana (semua pesanan yang belum dikirim), rencana P-12 (satu pesanan), atau "
       "rencana 500 Produk Uji A, rencana Produk Uji A 20 kodi, atau rencana 16 ikat Produk Uji A (bila ada "
       "pesanan baru, dihitung bersama pesanan yang belum dikirim; nama produk boleh sebagian).")
NOTHING = "🗺️ Semua pesanan sudah dikirim. Tidak ada yang perlu disiapkan. 👍"
MAX_ORDERS = 8
MAX_ROWS = 15

_COMMAND = re.compile(r"rencana(?: pesanan)?(?: (?P<rest>.+))?", re.IGNORECASE)
_ORDER = re.compile(r"p-?\s*0*(?P<number>[0-9]{1,6})", re.IGNORECASE)
# The amount first ("rencana 500 Produk Uji A") or last ("rencana Produk Uji A 500"), with or without a unit the
# orders use: "20kd", "20 kodi", "16 ikat", "16 ikat isi 50" (Owner 2026-12-22: "Rencana 20kd inner ef batik").
_UNIT = "|".join(sorted(UNITS, key=len, reverse=True))
_AMOUNT = rf"[0-9][0-9.,]*(?:\s*(?:{_UNIT})\b)?(?:\s+isi\s+[0-9][0-9.]*)?"
_WHAT_IF = (re.compile(rf"(?P<qty>{_AMOUNT})\s*(?P<name>[^\d\s].*)", re.IGNORECASE),
            re.compile(rf"(?P<name>[^\d].*?)\s+(?P<qty>{_AMOUNT})", re.IGNORECASE))


def command(text):
    """('all',) | ('order', 'P-0012') | ('what_if', amount text, name) | ('invalid',) | None (other text).
    The amount is read with the product's own ikat size once the product is known."""
    if type(text) is not str:
        return None
    plain = " ".join(text.split())
    match = _COMMAND.fullmatch(plain)
    if match is None or plain.casefold().startswith(("rencana kampanye", "rencana konten")):
        return None
    rest = (match.group("rest") or "").strip()
    if not rest:
        return ("all",)
    order = _ORDER.fullmatch(rest)
    if order is not None:
        return ("order", f"P-{int(order.group('number')):04d}")
    for pattern in _WHAT_IF:
        what_if = pattern.fullmatch(rest)
        if what_if is None:
            continue
        return ("what_if", " ".join(what_if.group("qty").split()), what_if.group("name").strip())
    return ("invalid",)


def _key(name):
    return " ".join(str(name).split()).casefold()


@dataclass
class Plan:
    title: str
    orders: list = field(default_factory=list)  # text per order counted
    produce: list = field(default_factory=list)  # (name, needed, stock, to make, bundle)
    enough: list = field(default_factory=list)  # (name, needed, stock, bundle)
    materials: list = field(default_factory=list)  # (name, unit, needed, stock, coming, short, usual)
    no_recipe: list = field(default_factory=list)
    unknown_material: list = field(default_factory=list)
    codes: list = field(default_factory=list)  # order numbers, for the send step
    new_order: bool = False  # a "rencana 500 <produk>" order that is not recorded yet


def plan(title, demand, products, recipes, materials, coming, usual, orders=()):
    """The plan, pure. demand {product_id: pieces}; products {product_id: (name, stock, bundle)};
    recipes {product_id: [(material name, unit, out_count, qty_per_piece)]};
    materials {(name key, unit): (material_id, name, stock)}; coming {name key: sheets still on open POs};
    usual {material_id: supplier}."""
    result = Plan(title, list(orders))
    need = defaultdict(Decimal)
    for product_id, pieces in sorted(demand.items(), key=lambda item: _key(products[item[0]][0])):
        name, stock, bundle = products[product_id]
        stock = max(int(stock or 0), 0)
        make = pieces - stock
        if make <= 0:
            result.enough.append((name, pieces, stock, bundle))
            continue
        result.produce.append((name, pieces, stock, make, bundle))
        lines = recipes.get(product_id) or []
        if not lines:
            result.no_recipe.append(name)
        for material, unit, out_count, qty in lines:
            share = Decimal(1) / out_count if out_count else Decimal(qty or 0)
            need[(_key(material), unit, material)] += share * make
    for (key, unit, shown), amount in sorted(need.items()):
        amount = amount.to_integral_value(ROUND_CEILING) if unit == "sheet" else amount
        found = materials.get((key, unit))
        if found is None:
            result.unknown_material.append(shown)
            continue
        material_id, name, stock = found
        stock = max(Decimal(stock or 0), Decimal(0))
        incoming = Decimal(coming.get(key, 0)) if unit == "sheet" else Decimal(0)
        short = max(amount - stock - incoming, Decimal(0))
        result.materials.append((name, unit, amount, stock, incoming, short, usual.get(material_id)))
    return result


def _send(result):
    if result.new_order:
        # Owner test 2026-12-22: the new order has no number yet, so it is recorded first.
        return ("bila pesanan baru itu jadi, catat dulu: ketik catat pesanan (atau 🧾 Penjualan → 🧾 Pesanan → "
                "➕ Tambah), lalu ketik nota P-… kirim dengan nomor pesanan yang muncul")
    if not result.codes:
        return "ketik nota P-… kirim dengan nomor pesanannya"
    more = " (dan begitu juga pesanan lainnya)" if len(result.codes) > 1 else ""
    return f"ketik nota {result.codes[0]} kirim{more}"


def text(result):
    """The plan as one message (pure)."""
    lines = [result.title]
    if result.orders:
        lines.append("Pesanan yang dihitung: " + "; ".join(result.orders[:MAX_ORDERS])
                     + (f"; dan {len(result.orders) - MAX_ORDERS} lainnya" if len(result.orders) > MAX_ORDERS else ""))
    lines += ["", "1️⃣ Barang jadi"]
    for name, needed, stock, make, bundle in result.produce[:MAX_ROWS]:
        lines.append(f"- {name}: perlu {pieces_text(needed, bundle)}, stok {pieces_text(stock, bundle)} "
                     f"→ produksi {pieces_text(make, bundle)}")
    for name, needed, stock, bundle in result.enough[:MAX_ROWS]:
        lines.append(f"- {name}: cukup (perlu {pieces_text(needed, bundle)}, stok {pieces_text(stock, bundle)}) ✅")
    hidden = max(len(result.produce) - MAX_ROWS, 0) + max(len(result.enough) - MAX_ROWS, 0)
    if hidden:
        lines.append(f"- dan {hidden} produk lain")
    if not result.produce:
        lines += ["", "Stok barang jadi cukup untuk semuanya: tidak perlu produksi dan tidak perlu beli bahan. "
                      f"Langkah berikutnya: kirim pesanan ({_send(result)})."]
        return "\n".join(lines)
    lines += ["", "2️⃣ Bahan untuk produksi itu"]
    buy = []
    for name, unit, needed, stock, incoming, short, usual in result.materials[:MAX_ROWS]:
        coming = f", masih datang dari PO {quantity_text(incoming, unit)}" if incoming else ""
        if short:
            where = f", biasanya dari {usual}" if usual else ""
            lines.append(f"- {name}: perlu {quantity_text(needed, unit)}, stok {quantity_text(stock, unit)}{coming} "
                         f"→ kurang {quantity_text(short, unit)}{where} ⚠️")
            buy.append((name, unit, short, usual))
        else:
            lines.append(f"- {name}: cukup (perlu {quantity_text(needed, unit)}, stok "
                         f"{quantity_text(stock, unit)}{coming}) ✅")
    if len(result.materials) > MAX_ROWS:
        lines.append(f"- dan {len(result.materials) - MAX_ROWS} bahan lain")
    if result.no_recipe:
        lines.append("ℹ️ Belum ada resep bahan, jadi bahannya tidak dihitung: " + ", ".join(result.no_recipe[:8])
                     + ". Isi resepnya di 🏷️ Produk → ✏️ Ubah.")
    if result.unknown_material:
        lines.append("ℹ️ Bahan di resep yang tidak ada di stok: " + ", ".join(result.unknown_material[:8]) + ".")
    lines += ["", "3️⃣ Beli"]
    if buy:
        for name, unit, short, usual in buy[:MAX_ROWS]:
            lines.append(f"- {name}: {quantity_text(short, unit)}" + (f" ke {usual}" if usual else ""))
        lines.append("Buat PO-nya: ketik catat po (atau 🛒 Pembelian → 📝 PO → ➕ Tambah).")
    else:
        lines.append("- Tidak perlu beli: bahan cukup (termasuk yang masih datang dari PO). ✅")
    lines += ["", "4️⃣ Produksi dan kirim",
              "- Setelah produksi: ketik produksi untuk mencatatnya ke stok barang jadi.",
              f"- Lalu kirim: {_send(result)}.",
              "", "Dihitung dari catatan saat ini; tidak ada yang diubah. Bila ada pesanan baru: ketik "
                  "rencana 500 <nama produk>."]
    return "\n".join(lines)


class OrderPlan:
    def __init__(self, transactions):
        self._transactions = transactions

    def handle(self, actor, message_text):
        """Replies for `rencana …`; None for any other text."""
        found = command(message_text)
        if found is None:
            return None
        if not _private(actor):
            chat = getattr(actor, "chat_id", None)
            return [Reply(chat, DENIED)] if type(chat) is int else []
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None:
                return [Reply(actor.chat_id, DENIED)]
            if access[0] not in DECIDERS:
                return [Reply(actor.chat_id, ONLY_DECIDERS)]
            if found[0] == "invalid":
                return [Reply(actor.chat_id, HOW)]
            if not (tx.sales_ready() and tx.product_stock_ready()):
                return [Reply(actor.chat_id, NOT_READY)]
            answer = self._plan(tx, found)
        return [Reply(actor.chat_id, answer)]

    @staticmethod
    def _plan(tx, found):
        open_lines = tx.plan_order_lines()  # (order number, customer, product_id, ordered, delivered)
        products = {row[0]: (row[1], row[3], row[4]) for row in tx.product_stock()}
        demand, orders = defaultdict(int), {}
        chosen = found[1] if found[0] == "order" else None
        for number, customer, product_id, ordered, delivered in open_lines:
            number = f"P-{int(number):04d}"
            if chosen is not None and number != chosen:
                continue
            left = ordered - delivered
            if left > 0 and product_id in products:
                demand[product_id] += left
                orders.setdefault(number, f"{number} {customer}")
        if found[0] == "order":
            if not orders:
                return f"🗺️ Pesanan {chosen} tidak ada atau semua barangnya sudah dikirim."
            title = f"🗺️ Rencana pesanan {chosen} (stok dihitung seluruhnya untuk pesanan ini)"
        elif found[0] == "what_if":
            _, amount, name = found
            product = next((pid for pid, row in products.items() if _key(row[0]) == _key(name)), None)
            if product is None:
                # Part of the name is enough when it fits one product only.
                words = _key(name).split()
                fits = [pid for pid, row in products.items() if all(word in _key(row[0]) for word in words)]
                if len(fits) == 1:
                    product = fits[0]
                elif fits:
                    names = sorted(products[pid][0] for pid in fits)
                    return (f"🗺️ Ada {len(fits)} produk dengan nama \"{name}\": " + "; ".join(names[:10])
                            + f". Tulis nama lengkapnya, mis. rencana {amount} {names[0]}.")
            if product is None:
                return f"🗺️ Produk \"{name}\" tidak ada di daftar produk. Cek namanya di 🏷️ Produk."
            try:
                pieces = parse_amount(amount, products[product][2], products[product][0])[0]
            except UnitError as error:
                return f"🗺️ Jumlah belum terbaca: {error}."
            demand[product] += pieces
            title = (f"🗺️ Rencana bila ada pesanan baru {pieces_text(pieces, products[product][2])} "
                     f"{products[product][0]} (dihitung bersama pesanan yang belum dikirim)")
        else:
            if not demand:
                return NOTHING
            title = "🗺️ Rencana semua pesanan yang belum dikirim"
        recipes = defaultdict(list)
        for product_id, _, material, unit, out_count, qty in tx.product_lines():
            recipes[product_id].append((material, unit, out_count, qty))
        materials = {(_key(name), unit): (material_id, name, stock)
                     for material_id, name, unit, stock in tx.plan_materials()}
        coming = defaultdict(Decimal)
        for line in tx.open_order_lines(TOLERANCE):
            coming[_key(line["material_name"])] += max(Decimal(line["quantity"]) - Decimal(line["received"]), 0)
        result = plan(title, dict(demand), products, recipes, materials, coming, tx.usual_suppliers(),
                      orders.values())
        result.codes = [code.split(" ", 1)[0] for code in orders.values()]
        result.new_order = found[0] == "what_if"
        if found[0] == "order":
            result.orders = []
        return text(result)
