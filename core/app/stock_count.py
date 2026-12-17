"""Sisa bahan: stock updated from counted leftovers (rencana no 5).

Owner decisions 2026-12-05 (docs/business/sisa_bahan.md):
- Usage is never recorded per event. Someone counts what is left, and the
  difference to the system stock is recorded: less is USAGE, more is a
  COUNT_SURPLUS that the Owner is told about so it can be checked.
- Owner, Admin and Karyawan may report; it is saved on Simpan, and the Owner
  is told of every report from an Admin or Karyawan.

`sisa bahan` sends the form: every active material with its system stock.
The person replaces the numbers with what is counted and sends it back;
lines left empty are not changed. Simpan is refused if the stock changed
after the preview (for example a delivery note saved meanwhile), so a count
never erases a receipt.

With minimums on (rencana F1, docs/business/stok_menipis.md), the saved
reply, and the Owner's notice, list the counted materials now at or below
their minimum.

Stok barang jadi (rencana No 10a, docs/business/stok_barang.md): with
produk on and migration 0024 applied, `update stok` sends one form with the
finished products (under "Barang jadi:") and the materials (under
"Bahan:"); both are saved together on Simpan. `sisa bahan` stays as it was.

Uses the goods-receipt transactions (same role, same lock); one transaction
per request, replies sent after it commits.
"""
from datetime import timedelta
from decimal import Decimal
import re
import secrets

from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import (
    LOW_STOCK_HEADING, ROLE_NAMES, _access, _positive_id, low_stock, low_stock_lines, operator_reference,
)
from core.app.goods_receipt_form import UNITS, _quantity, quantity_text
from core.app import product_names, stock_entry
from core.app.product_stock import NOT_READY as PRODUCTS_NOT_READY, _kodi, product_kinds, record_line
from core.app.product_units import UnitError, parse_amount

START = "sisa bahan"
UPDATE = "update stok"
CANCEL = "batal sisa"
HEADING = "sisa bahan:"
HEADINGS = (HEADING, "update stok:")
SECTIONS = {"barang jadi": "product", "bahan": "material"}
CONFIRM = re.compile(r"sb:([0-9a-f]{48})")
# Cancel names its own draft: an old preview's ❌ never cancels a newer form.
CANCEL_BUTTON = re.compile(r"sbx:([0-9a-f]{48})")
MAX_MATERIALS = 60
FORM_LIMIT = 3900
# Telegram allows 4096 characters per message. The form leaves room for the
# person's own numbers, which may be longer than the system's.
FORM_BUDGET = 3300
REPLY_BUDGET = 3700
# Low-stock lines after the summary, which is shortened by as much.
LOW_BUDGET = 300
EDITED = "Edit tidak disimpan. Pratinjau sisa bahan dari pesan itu dibatalkan; kirim form baru."
HELP = ("Cara melaporkan sisa bahan:\n"
        "1. Salin pesan berikut (mulai dari \"Sisa bahan:\").\n"
        "2. Ganti angkanya dengan sisa hasil hitung. Bahan yang tidak dihitung: "
        "hapus angkanya atau hapus barisnya.\n"
        "3. Kirim. Bot menampilkan pemakaian, lalu tekan Simpan.")
UPDATE_HELP = ("Cara update stok barang jadi dan bahan:\n"
               "1. Salin pesan berikut (mulai dari \"Update stok:\").\n"
               "2. Ganti angkanya dengan hasil hitung. Yang tidak dihitung: hapus angkanya atau hapus barisnya.\n"
               "3. Kirim. Bot menampilkan selisihnya, lalu tekan Simpan.")
INVALID = ("Form sisa bahan tidak bisa dibaca. Setiap baris: nama bahan: jumlah, misalnya "
           "\"SH EF 1200x1020: 2.500\". Jumlah lembar harus bulat. Ketik sisa bahan untuk form baru.")
PRODUCTS_CHANGED = ("Stok berubah sejak pratinjau (mungkin ada produksi, penjualan, barang masuk, atau produk "
                    "dihapus). Tidak ada yang disimpan. Ketik update stok untuk form baru, lalu hitung ulang.")
CHANGED = ("Stok berubah sejak pratinjau (mungkin ada barang masuk yang baru disimpan). "
           "Tidak ada yang disimpan. Ketik sisa bahan untuk form baru, lalu hitung ulang.")


def _key(name):
    return " ".join(str(name).split()).casefold()


def input_kind(text):
    if type(text) is not str:
        return None
    command = " ".join(text.split()).casefold()
    if stock_entry.is_command(text):
        return "entry"
    if stock_entry.is_form(text):
        return "entry_form"
    if command == START:
        return "start"
    if command == UPDATE:
        return "update"
    if command == CANCEL:
        return "cancel"
    first = next((line for line in text.splitlines() if line.strip()), "")
    if " ".join(first.split()).casefold() in HEADINGS:
        return "form"
    return None


def _number(raw, unit):
    raw = raw.strip()
    if re.fullmatch(r"0+(?:,0+)?", raw):
        return Decimal(0)
    return _quantity(raw, unit)


def parse_counts(text, materials):
    """{material_id: counted} from the form; materials: (id, name, unit, stock)."""
    counts, products = parse_stock(text, materials)
    return counts


def parse_stock(text, materials, products=()):
    """({material_id: counted}, {product_id: counted}); products: (id, name, size, stock, isi ikat).

    Under "Barang jadi:" a name is a product, under "Bahan:" a material;
    before either, a material, else a product.
    """
    by_name = {}
    for material in materials:
        by_name.setdefault(_key(material[1]), []).append(material)
    by_product = {_key(product[1]): product for product in products}
    counts, product_counts, section = {}, {}, None
    lines = [line for line in text.splitlines() if line.strip()]
    if len(text) > FORM_LIMIT or not lines or _key(lines[0]) not in HEADINGS:
        raise ValueError("not a form")
    for line in lines[1:]:
        if products and _key(line).rstrip(":").strip() in SECTIONS and _key(line).endswith(":"):
            section = SECTIONS[_key(line).rstrip(":").strip()]
            continue
        name, separator, value = line.rpartition(":")
        if not separator or not name.strip():
            raise ValueError("line without a name")
        value = " ".join(value.split())
        if value in ("", "-"):
            continue  # not counted
        number, _, unit_word = value.partition(" ")
        product = by_product.get(_key(name)) if section != "material" else None
        if product is not None and (section == "product" or not by_name.get(_key(name))):
            if product[0] in product_counts:
                raise ValueError("product twice")
            try:  # pcs, kodi or ikat (No 10b-2)
                product_counts[product[0]] = parse_amount(value, product[4] if len(product) > 4 else None,
                                                          product[1], zero=True)[0]
            except UnitError:
                raise ValueError("pieces are whole") from None
            continue
        if section == "product":
            raise ValueError("unknown product")
        found = by_name.get(_key(name), [])
        if unit_word:
            unit = UNITS.get(unit_word.casefold())
            found = [m for m in found if m[2] == unit]
        if len(found) != 1:
            raise ValueError("unknown material")
        material = found[0]
        if material[0] in counts:
            raise ValueError("material twice")
        counted = _number(number, material[2])
        if material[2] == "sheet" and counted != counted.to_integral_value():
            raise ValueError("sheets are whole")
        counts[material[0]] = counted
    if not counts and not product_counts:
        raise ValueError("nothing counted")
    return counts, product_counts


class StockCount:
    def __init__(self, transactions, minimums=False, products=False):
        self._transactions = transactions
        self._minimums = minimums is True
        self._products = products is True

    def _with_products(self, tx):
        return self._products and tx.product_stock_ready()

    def handle(self, actor, message_id, text):
        """Replies for the commands and form; None for any other text."""
        kind = input_kind(text)
        if kind is None:
            return None
        if not _private(actor) or not _positive_id(message_id):
            chat = getattr(actor, "chat_id", None)
            return [Reply(chat, DENIED)] if type(chat) is int else []
        with self._transactions() as tx:
            if _access(tx, actor.user_id) is None:
                return [Reply(actor.chat_id, DENIED)]
            if kind in ("entry", "entry_form") and not self._with_products(tx):
                return [Reply(actor.chat_id, PRODUCTS_NOT_READY)]
            if kind == "entry":
                return self._entry_form(tx, actor)
            if kind == "entry_form":
                return self._entry_prepare(tx, actor, message_id, text)
            if kind in ("start", "update"):
                return self._start(tx, actor, kind == "update" and self._with_products(tx))
            if kind == "cancel":
                tx.supersede_count_drafts(actor.user_id)
                return [Reply(actor.chat_id, "Laporan sisa bahan dibatalkan.")]
            return self._prepare(tx, actor, message_id, text)

    def press(self, actor, data):
        """Replies for Simpan / Batal on a preview; None if the data is not ours."""
        match = CONFIRM.fullmatch(data) if type(data) is str else None
        cancel = CANCEL_BUTTON.fullmatch(data) if type(data) is str else None
        if match is None and cancel is None:
            return None
        if not _private(actor):
            chat = getattr(actor, "chat_id", None)
            return [Reply(chat, DENIED)] if type(chat) is int else []
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None:
                return [Reply(actor.chat_id, DENIED)]
            if cancel is not None:
                return self._cancel(tx, actor, cancel.group(1))
            return self._confirm(tx, actor, match.group(1), access)

    def invalidate_edit(self, actor, message_id):
        """An edited form cancels its pending preview; None if it made none."""
        if not _private(actor) or not _positive_id(message_id):
            return None
        with self._transactions() as tx:
            if _access(tx, actor.user_id) is None:
                return None
            row = tx.count_draft_by_message(actor.user_id, message_id)
            if row is None:
                return None
            if row["state"] == "consumed":
                return [Reply(actor.chat_id, "Edit tidak mengubah sisa bahan yang sudah tersimpan. "
                                             "Kirim form baru bila perlu.")]
            tx.cancel_count_draft(row["token"])
            return [Reply(actor.chat_id, EDITED)]

    @staticmethod
    def _cancel(tx, actor, token):
        row = tx.count_draft(token)
        if row is None or (row["owner_id"], row["chat_id"]) != (actor.user_id, actor.chat_id):
            return [Reply(actor.chat_id, "Konfirmasi tidak valid.")]
        entry = row["snapshot"].get("kind") == "entry"
        if row["state"] == "consumed" or row["snapshot"].get("saved"):
            return [Reply(actor.chat_id, ("Catat stok" if entry else "Sisa bahan")
                          + " ini sudah tersimpan; tidak bisa dibatalkan.")]
        if row["state"] != "pending":
            return [Reply(actor.chat_id, "Pratinjau ini sudah tidak berlaku.")]
        tx.cancel_count_draft(token)
        return [Reply(actor.chat_id, "Catat stok dibatalkan." if entry else "Laporan sisa bahan dibatalkan.")]

    @staticmethod
    def _entry_form(tx, actor):
        """The cara, then one form with every registered product, each its own message."""
        form, omitted = stock_entry.build_form([row[1] for row in tx.product_stock()])
        if form is None:
            return [Reply(actor.chat_id, stock_entry.NO_PRODUCTS)]
        return [Reply(actor.chat_id, stock_entry.HOW + product_names.left_out(omitted)), Reply(actor.chat_id, form)]

    @staticmethod
    def _entry_prepare(tx, actor, message_id, text):
        if message_id <= tx.last_count_message_id(actor.user_id):
            return [Reply(actor.chat_id, "Form lama tidak berlaku; ketik catat stok untuk form baru.")]
        if len(text) > FORM_LIMIT:
            return [Reply(actor.chat_id, f"Form terlalu panjang (paling banyak {FORM_LIMIT} huruf).")]
        tx.supersede_count_drafts(actor.user_id)
        units = tx.product_units() if tx.units_ready() else {}
        good, bad = stock_entry.parse_entry(text, tx.product_stock(), product_kinds(tx), units)
        fix = stock_entry.fix_lines(bad)
        if not good:
            if not fix:
                return [Reply(actor.chat_id, "Belum ada jumlah yang diisi. Tulis jumlah di belakang nama produk.")]
            return [Reply(actor.chat_id, _cut("Tidak ada yang bisa dicatat.\nPerlu diperbaiki:\n" + "\n".join(fix),
                                              note="dipendekkan; perbaiki baris di atas dulu"))]
        now = tx.clock()
        row = dict(token=secrets.token_hex(24), owner_id=actor.user_id, chat_id=actor.chat_id,
                   message_id=message_id, snapshot={"kind": "entry", "lines": good, "unsaved": len(bad)},
                   created_at=now, expires_at=now + timedelta(minutes=10))
        tx.add_count_draft(row)
        parts = ["Periksa catat stok:", "Akan dicatat:"] + stock_entry.preview_lines(good)
        if fix:
            parts += ["", "Perlu diperbaiki (tidak ikut disimpan; kirim lagi setelah dibetulkan):"] + fix
        parts += ["", "Berlaku 10 menit. Simpan hanya mencatat bagian Akan dicatat."]
        return [Reply(actor.chat_id, _cut("\n".join(parts)), (("✅ Simpan", "sb:" + row["token"]),
                                                               ("❌ Batal", "sbx:" + row["token"])))]

    def _entry_confirm(self, tx, actor, row, access):
        lines = row["snapshot"]["lines"]
        if not self._with_products(tx):
            return [Reply(actor.chat_id, "Pratinjau tidak berlaku lagi; ketik catat stok untuk form baru.")]
        products = {str(product[0]): product for product in tx.product_stock()}
        active = tx.lock_product_stock([line["product_id"] for line in lines])
        if any(line["product_id"] not in active or line["product_id"] not in products
               or products[line["product_id"]][4] != line.get("bundle") for line in lines):
            tx.supersede_count_drafts(actor.user_id)
            return [Reply(actor.chat_id, "Ada produk yang dihapus atau isi ikatnya diubah sejak pratinjau. "
                                         "Tidak ada yang disimpan. Ketik catat stok untuk form baru.")]
        reference, kodi = operator_reference(actor.user_id), _kodi(tx)
        shown = {kind: [] for kind, _ in stock_entry.GROUPS}
        for line in lines:
            product = products[line["product_id"]]
            amount = (line["pieces"], line["unit"], line["size"], Decimal(line["count"]))
            price = None if line["price"] is None else Decimal(line["price"])
            shown[line["kind"]].append(record_line(tx, line["kind"], product, amount, price, line["price_unit"],
                                                   reference, kodi))
        tx.finish_count_draft(row["token"])
        body = []
        for kind, title in stock_entry.GROUPS:
            if shown[kind]:
                body += [title] + shown[kind]
        body = _cut("\n".join(body))
        text = "✅ Catat stok tersimpan:\n" + body + "\nKetik stok barang untuk melihat semua. Salah angka: update stok."
        if row["snapshot"].get("unsaved"):
            text += f"\n{row['snapshot']['unsaved']} baris yang perlu diperbaiki tidak ikut disimpan."
        replies = [Reply(actor.chat_id, text)]
        role, name, owner_id = access
        if role != "owner":
            replies.append(Reply(owner_id, f"ℹ️ {name} ({ROLE_NAMES[role]}) mencatat stok barang jadi:\n" + body))
        return replies

    @staticmethod
    def _start(tx, actor, with_products=False):
        materials = tx.active_materials()
        products = tx.product_stock() if with_products else []
        if not materials and not products:
            return [Reply(actor.chat_id, "Belum ada bahan di stok. Catat barang masuk dulu.")]
        if products:
            lines = ["Update stok:", "Barang jadi:"]
            for _, name, _, stock, *_ in products[:MAX_MATERIALS]:
                lines.append(f"{name}: {quantity_text(Decimal(stock), 'pcs')}")
            lines.append("Bahan:")
        else:
            lines = ["Sisa bahan:"]
        fixed, size = len(lines), sum(len(line) + 1 for line in lines) - 1
        for _, name, unit, stock in materials[:MAX_MATERIALS]:
            line = f"{name}: {quantity_text(stock, unit)}"
            if size + 1 + len(line) > FORM_BUDGET:
                break
            lines.append(line)
            size += 1 + len(line)
        replies = [Reply(actor.chat_id, UPDATE_HELP if products else HELP), Reply(actor.chat_id, "\n".join(lines))]
        left = len(materials) - (len(lines) - fixed)
        if left:
            heading = "Update stok:" if products else "Sisa bahan:"
            replies.append(Reply(actor.chat_id, f"Ada {left} bahan lain yang tidak muat; laporkan di form "
                                                "berikutnya: kirim form ini dulu, lalu tulis sendiri "
                                                f"\"{heading}\" dan baris bahan lainnya."))
        return replies

    def _prepare(self, tx, actor, message_id, text):
        if message_id <= tx.last_count_message_id(actor.user_id):
            return [Reply(actor.chat_id, "Form lama tidak berlaku; kirim form sisa bahan baru.")]
        tx.supersede_count_drafts(actor.user_id)
        materials = tx.active_materials()
        products = tx.product_stock() if self._with_products(tx) else []
        try:
            counts, product_counts = parse_stock(text, materials, products)
        except ValueError:
            return [Reply(actor.chat_id, INVALID)]
        lines = [dict(product_id=str(product_id), name=name, unit="pcs",
                      system=str(stock), counted=str(product_counts[product_id]))
                 for product_id, name, _, stock, *_ in products if product_id in product_counts]
        lines += [dict(material_id=str(material_id), name=name, unit=unit,
                       system=str(stock), counted=str(counts[material_id]))
                  for material_id, name, unit, stock in materials if material_id in counts]
        now = tx.clock()
        row = dict(token=secrets.token_hex(24), owner_id=actor.user_id, chat_id=actor.chat_id,
                   message_id=message_id, snapshot={"lines": lines}, created_at=now,
                   expires_at=now + timedelta(minutes=10))
        tx.add_count_draft(row)
        text = (("Periksa update stok:\n" if product_counts else "Periksa sisa bahan:\n") + _summary(lines)
                + "\nBerlaku 10 menit. Setelah Simpan, stok menjadi angka sisa ini.")
        return [Reply(actor.chat_id, text, (("✅ Simpan", "sb:" + row["token"]),
                                            ("❌ Batal", "sbx:" + row["token"])))]

    def _confirm(self, tx, actor, token, access):
        row = tx.count_draft(token)
        if row is None or (row["owner_id"], row["chat_id"]) != (actor.user_id, actor.chat_id):
            return [Reply(actor.chat_id, "Konfirmasi tidak valid.")]
        entry = row["snapshot"].get("kind") == "entry"
        if row["state"] == "consumed" or row["snapshot"].get("saved"):
            if entry:
                return [Reply(actor.chat_id, "Catat stok ini sudah tersimpan. Ketik stok barang untuk melihat stok.")]
            return [Reply(actor.chat_id, "Sisa bahan ini sudah tersimpan. Ketik stok untuk melihat stok.")]
        if row["state"] != "pending" or tx.clock() >= row["expires_at"]:
            return [Reply(actor.chat_id, "Pratinjau tidak berlaku lagi; ketik "
                                         + ("catat stok" if entry else "sisa bahan") + " untuk form baru.")]
        if entry:
            return self._entry_confirm(tx, actor, row, access)
        lines = row["snapshot"]["lines"]
        current = tx.lock_stock([line["material_id"] for line in lines if "material_id" in line])
        if any("product_id" in line for line in lines):
            if not self._with_products(tx):
                return [Reply(actor.chat_id, "Pratinjau tidak berlaku lagi; ketik update stok untuk form baru.")]
            current.update({key: Decimal(value) for key, value in tx.lock_product_stock(
                [line["product_id"] for line in lines if "product_id" in line]).items()})
        if any(current.get(line.get("material_id", line.get("product_id"))) != Decimal(line["system"])
               for line in lines):
            tx.supersede_count_drafts(actor.user_id)
            products = any("product_id" in line for line in lines)
            return [Reply(actor.chat_id, PRODUCTS_CHANGED if products else CHANGED)]
        count_id = tx.post_count(row, operator_reference(actor.user_id))
        tx.consume_count(token, count_id)
        low = ""
        if self._minimums:
            rows = low_stock(tx.minimums(), {line["material_id"] for line in lines if "material_id" in line})
            if rows:
                low = "\n" + LOW_STOCK_HEADING + "\n" + "\n".join(low_stock_lines(rows, LOW_BUDGET))
        summary = _summary(lines, REPLY_BUDGET - len(low))
        products = any("product_id" in line for line in lines)
        title = "Update stok" if products else "Sisa bahan"
        replies = [Reply(actor.chat_id, f"{title} tersimpan; stok sudah diperbarui.\n" + summary + low
                         + ("\nKetik stok barang atau stok untuk melihat stok." if products
                            else "\nKetik stok untuk melihat stok."))]
        role, name, owner_id = access
        surplus = any(Decimal(line["counted"]) > Decimal(line["system"]) for line in lines)
        if role != "owner":
            text = f"ℹ️ {name} ({ROLE_NAMES[role]}) melaporkan {title.lower()}.\n" + summary
            if surplus:
                text += "\nAda selisih lebih: mungkin ada surat jalan yang belum dicatat. Mohon dicek."
            text += low
            replies.append(Reply(owner_id, text))
        return replies


def _cut(text, budget=REPLY_BUDGET, note="dipendekkan; semua baris Akan dicatat tetap ikut disimpan"):
    """One Telegram message; a preview cut short still saves every line of Akan dicatat."""
    if len(text) <= budget:
        return text
    return text[:budget].rsplit("\n", 1)[0] + f"\n... ({note})"


def _line_text(line):
    system, counted, unit = Decimal(line["system"]), Decimal(line["counted"]), line["unit"]
    text = f"- {line['name']}: {quantity_text(system, unit)} → {quantity_text(counted, unit)}"
    if "product_id" in line:  # a finished product: not used up, sold or lost
        if counted < system:
            return text + f" (berkurang {quantity_text(system - counted, unit)})"
        if counted > system:
            return text + f" (bertambah {quantity_text(counted - system, unit)}, mohon dicek)"
        return text + " (tetap)"
    if counted < system:
        return text + f" (terpakai {quantity_text(system - counted, unit)})"
    if counted > system:
        return text + f" (selisih lebih {quantity_text(counted - system, unit)}, mohon dicek)"
    return text + " (tetap)"


def _summary(lines, budget=REPLY_BUDGET):
    """One line per material, cut to fit one Telegram message; all are saved."""
    shown, size = [], 0
    for number, line in enumerate(lines):
        text = _line_text(line)
        if size + len(text) + 1 > budget:
            shown.append(f"... dan {len(lines) - number} bahan lain (ikut disimpan)")
            break
        shown.append(text)
        size += len(text) + 1
    return "\n".join(shown)
