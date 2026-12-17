"""Ubah dan hapus lewat tombol: produk, pesanan dan biaya (rencana M1b-2, docs/business/menu_tombol.md).

Owner 2026-12-17: "Semua menu beri input update delete". The ✏️ Ubah and
🗑️ Hapus buttons of 🏷️ Produk, 🧾 Pesanan and 🧮 HPP run these commands; each
shows the records as buttons, so nothing has to be typed:

- `ubah produk`: pick a product; the bot sends its form, filled in. The form
  sent back changes it (the same name). `ubah produk <nama>` sends it at once.
- `hapus produk`: pick a product, then Ya. It is kept inactive as history,
  as `hapus produk <nama>` does.
- `hapus pesanan`: pick an order without a nota or a payment, then Ya. It
  is cancelled, as `batal pesanan P-7` does.
- `ubah pesanan`: the same cancellation, then the order form filled in with
  the old customer, day, tempo and lines, to send again with the changes.
- `hapus biaya` (Owner): pick a cost, then Ya, as `biaya <nama>: 0` does.
- `hapus pembayaran` / `hapus bayar` (migration 0035): pick one of the newest
  payments, then Ya. It is cancelled, never deleted, and no longer counts as
  paid nor goes into a wallet's balance.

The Owner and Admins change products and orders; the Owner is told when an
Admin does. Every press is checked again against the database: the buttons
carry only the record's id.

Uses the goods-receipt transactions; one transaction per request, replies
sent after it commits.
"""
import re
from uuid import UUID

from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import ROLE_NAMES, _access, operator_reference
from core.app.goods_receipt_form import rupiah
from core.app import products as product_module
from core.app import sales as sales_module

COMMANDS = {"ubah produk": ("p", "u"), "hapus produk": ("p", "h"), "ubah pesanan": ("o", "u"),
            "hapus pesanan": ("o", "h"), "hapus biaya": ("c", "h"), "hapus pembayaran": ("b", "h"),
            "hapus bayar": ("b", "h")}
SHOW = re.compile(r"ubah produk (?P<name>.+)")
# me:<object>:<action>:<id>: a record picked; mec: the same after Ya. Products and costs by UUID, orders by number.
PICK = re.compile(r"me:([pocb]):([hu]):([0-9a-f]{32}|[0-9]{1,7})")
CONFIRM = re.compile(r"mec:([pocb]):([hu]):([0-9a-f]{32}|[0-9]{1,7})")
KEEP = "men"
MAX_PICK = 40
ORDER_PICK = 15
PAYMENT_PICK = 15
PAYMENT_NOT_READY = "Hapus pembayaran belum dipasang di server (migrasi 0035)."
DECIDERS = {"owner", "admin"}
ONLY_DECIDERS = "Hanya Owner dan Admin yang bisa mengubah atau menghapus {what}."
ONLY_OWNER = "Hanya Owner yang bisa mengatur biaya."
STALE = "Pilihan ini sudah tidak berlaku (sudah berubah atau dihapus). Buka lagi dari menu."
FORM_NOTE = ("Ini form {name}. Salin, ganti yang perlu, lalu kirim. Nama jangan diganti: nama lain menjadi "
             "produk baru.")
ORDER_NOTE = ("Pesanan {code} lama dibatalkan. Ini formnya dengan isi lama: salin, ganti yang perlu, lalu kirim "
              "sebagai pesanan baru.")


def _text(text):
    return " ".join(text.split()).casefold() if type(text) is str else None


def command_kind(text):
    """(object, action) of a bare command, ("p", "show") for ubah produk <nama>, else None."""
    if type(text) is not str or "\n" in text.strip():
        return None
    plain = _text(text)
    if plain in COMMANDS:
        return COMMANDS[plain]
    if SHOW.fullmatch(plain or ""):
        return "p", "show"
    return None


def _order_label(summary):
    return (f"{sales_module.order_code(summary['number'])} · {summary['order_date']:%d-%m} · "
            f"{summary['customer']} · {rupiah(summary['total'])}")


def order_form(order, lines):
    """The `Pesanan:` form of an order, filled in with its customer, day, tempo, note and lines (with the
    agreed price), for ubah pesanan."""
    text = ["Pesanan:", f"Pelanggan: {order['customer']} ({order['city']})",
            f"Tanggal: {order['order_date']:%d-%m-%Y}",
            "Tempo: " + ("tunai" if order["tempo_days"] == 0 else f"{order['tempo_days']} hari")]
    if order["note"]:
        text.append(f"Catatan: {order['note']}")
    text.append("Barang:")
    for _, name, count, price, _, unit, size, units in lines:
        amount = sales_module.pieces(count) if unit == "pcs" else sales_module.units_text(units, unit, size)
        text.append(f"{name}; {amount}; {rupiah(price)}")
    return "\n".join(text)


class RecordEdits:
    def __init__(self, transactions):
        self._transactions = transactions

    def handle(self, actor, text):
        """Replies for ubah / hapus produk, pesanan and hapus biaya; None for any other text."""
        command = command_kind(text)
        if command is None:
            return None
        if not _private(actor):
            chat = getattr(actor, "chat_id", None)
            return [Reply(chat, DENIED)] if type(chat) is int else []
        kind, action = command
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            refused = self._refused(tx, access, kind)
            if refused is not None:
                return [Reply(actor.chat_id, refused)]
            if action == "show":
                name = " ".join(text.split())[len("ubah produk "):]
                found = tx.product_by_name(name)
                if found is None:
                    return [Reply(actor.chat_id, product_module.NOT_FOUND.format(name))]
                return self._product_form(tx, actor, found[0])
            if kind == "p":
                return self._pick_product(tx, actor, action)
            if kind == "o":
                return self._pick_order(tx, actor, action)
            if kind == "b":
                return self._pick_payment(tx, actor)
            return self._pick_cost(tx, actor)

    def press(self, actor, data):
        """Replies for a record button; None if the data is not ours."""
        if type(data) is not str:
            return None
        pick, confirm = PICK.fullmatch(data), CONFIRM.fullmatch(data)
        if pick is None and confirm is None and data != KEEP:
            return None
        if not _private(actor):
            chat = getattr(actor, "chat_id", None)
            return [Reply(chat, DENIED)] if type(chat) is int else []
        if data == KEEP:
            return [Reply(actor.chat_id, "Tidak ada yang diubah.")]
        kind, action, key = (pick or confirm).groups()
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            refused = self._refused(tx, access, kind)
            if refused is not None:
                return [Reply(actor.chat_id, refused)]
            if (kind == "o") != key.isdigit() or (kind in "cb" and action != "h"):
                return [Reply(actor.chat_id, STALE)]
            if kind == "p" and action == "u":
                return self._product_form(tx, actor, UUID(key)) if pick is not None else [Reply(actor.chat_id, STALE)]
            if kind == "p":
                return self._product(tx, actor, access, UUID(key), confirm is not None)
            if kind == "o":
                return self._order(tx, actor, access, int(key), action, confirm is not None)
            if kind == "b":
                return self._payment(tx, actor, access, UUID(key), confirm is not None)
            return self._cost(tx, actor, UUID(key), confirm is not None)

    @staticmethod
    def _refused(tx, access, kind):
        """The refusal for this person and object, or None when they may go on."""
        if access is None:
            return DENIED
        if kind == "c":
            if access[0] != "owner":
                return ONLY_OWNER
            return None if tx.costs_ready() else "Biaya belum dipasang di server (migrasi 0023)."
        if access[0] not in DECIDERS:
            return ONLY_DECIDERS.format(what={"p": "produk", "o": "pesanan", "b": "pembayaran"}[kind])
        if kind in "ob" and not tx.sales_ready():
            return sales_module.NOT_READY
        if kind == "b" and not tx.payment_cancel_ready():
            return PAYMENT_NOT_READY
        return None

    @staticmethod
    def _notice(access, done):
        role, member, owner_id = access
        if role == "owner":
            return []
        return [Reply(owner_id, f"ℹ️ {member} ({ROLE_NAMES[role]}) {done}")]

    # Produk.

    @staticmethod
    def _pick_product(tx, actor, action):
        rows = tx.products()
        if not rows:
            return [Reply(actor.chat_id, "Belum ada produk. Tambah dulu: tambah produk.")]
        verb = "diubah" if action == "u" else "dihapus"
        text = f"Pilih produk yang mau {verb}."
        if action == "u":
            text += " Bot lalu mengirim formnya yang sudah terisi."
        if len(rows) > MAX_PICK:
            text += (f" Yang tampil {MAX_PICK} dari {len(rows)} produk; produk lain: ketik "
                     + ("ubah produk <nama>." if action == "u" else "hapus produk <nama>."))
        buttons = tuple((((" · ".join([row[1]] + ([row[2]] if row[2] else [])))[:60], f"me:p:{action}:{row[0].hex}"),)
                        for row in rows[:MAX_PICK])
        return [Reply(actor.chat_id, text, buttons)]

    @staticmethod
    def _product_form(tx, actor, product_id):
        product = next((row for row in tx.products() if row[0] == product_id), None)
        if product is None:
            return [Reply(actor.chat_id, STALE)]
        lines = [row for row in tx.product_lines() if row[0] == product_id]
        work = [row for row in tx.product_work() if row[0] == product_id]
        units = product_module._units(tx).get(product_id)
        return [Reply(actor.chat_id, FORM_NOTE.format(name=product[1])),
                Reply(actor.chat_id, product_module.product_form(product, lines, work, units))]

    @staticmethod
    def _product(tx, actor, access, product_id, confirmed):
        product = next((row for row in tx.products() if row[0] == product_id), None)
        if product is None:
            return [Reply(actor.chat_id, STALE)]
        if not confirmed:
            text = (f"🗑️ Hapus produk {product[1]}?\nProduk tidak tampil lagi di daftar, form, dan tombol. "
                    "Catatan lamanya (pesanan, stok) tetap tersimpan.")
            yes = ("🗑️ Ya, hapus", f"mec:p:h:{product_id.hex}")
            return [Reply(actor.chat_id, text, (yes, ("❌ Batal", KEEP)))]
        tx.remove_product(product_id, operator_reference(actor.user_id))
        return ([Reply(actor.chat_id, f"✅ Produk {product[1]} dihapus. Ketik produk untuk melihat daftar.")]
                + RecordEdits._notice(access, f"menghapus produk {product[1]}."))

    # Pesanan.

    @staticmethod
    def _pick_order(tx, actor, action):
        rows = [s for s in tx.sales_summaries() if not s["direct"] and s["paid"] == 0 and s["delivered"] == 0]
        verb = "diubah" if action == "u" else "dihapus"
        if not rows:
            return [Reply(actor.chat_id, f"Tidak ada pesanan yang bisa {verb}: yang sudah punya nota atau "
                                         "pembayaran tidak bisa diubah atau dihapus lewat sini.")]
        text = (f"Pilih pesanan yang mau {verb} (terbaru di atas). Yang sudah punya nota atau pembayaran "
                "tidak ada di sini.")
        if action == "u":
            text += " Pesanan lama dibatalkan, lalu bot mengirim formnya dengan isi lama untuk dikirim ulang."
        buttons = tuple(((_order_label(s)[:60], f"me:o:{action}:{s['number']}"),) for s in rows[:ORDER_PICK])
        return [Reply(actor.chat_id, text, buttons)]

    @staticmethod
    def _order(tx, actor, access, number, action, confirmed):
        order = tx.sales_order(number)
        if order is None or order["cancelled_at"] is not None or order["direct"]:
            return [Reply(actor.chat_id, STALE)]
        code = sales_module.order_code(number)
        if tx.sales_notes_of(order["order_id"]) or tx.sales_payments_of(order["order_id"]):
            return [Reply(actor.chat_id, f"{code} sudah punya nota atau pembayaran, jadi tidak bisa diubah atau "
                                         "dihapus.")]
        lines = tx.sales_order_lines(order["order_id"])
        if not confirmed:
            today = tx.clock().astimezone(sales_module.WIB).date()
            head = (f"🗑️ Hapus pesanan {code}?" if action == "h" else
                    f"✏️ Ubah pesanan {code}? Pesanan lama dibatalkan, lalu bot mengirim formnya dengan isi lama.")
            yes = "🗑️ Ya, hapus" if action == "h" else "✏️ Ya, ubah"
            return [Reply(actor.chat_id, head + "\n" + sales_module.Sales._detail(tx, order, today),
                          ((yes, f"mec:o:{action}:{number}"), ("❌ Batal", KEEP)))]
        tx.cancel_sales_order(order["order_id"], operator_reference(actor.user_id))
        done = f"{'mengubah' if action == 'u' else 'menghapus'} pesanan {code} ({order['customer']})."
        if action == "h":
            replies = [Reply(actor.chat_id, f"✅ Pesanan {code} dihapus (dibatalkan). Ketik pesanan untuk melihat "
                                            "daftar.")]
        else:
            replies = [Reply(actor.chat_id, ORDER_NOTE.format(code=code)),
                       Reply(actor.chat_id, order_form(order, lines))]
        return replies + RecordEdits._notice(access, done)

    # Pembayaran.

    @staticmethod
    def _payment_label(code, customer, amount, method, day):
        return f"{code} · {day:%d-%m} · {customer} · {rupiah(amount)} {method}"

    @staticmethod
    def _pick_payment(tx, actor):
        rows = tx.recent_sales_payments(PAYMENT_PICK)
        if not rows:
            return [Reply(actor.chat_id, "Belum ada pembayaran yang bisa dihapus.")]
        buttons = tuple(((RecordEdits._payment_label(sales_module.order_code(number), customer, amount, method,
                                                     day)[:60], f"me:b:h:{payment_id.hex}"),)
                        for payment_id, number, customer, amount, method, day in rows)
        return [Reply(actor.chat_id, "Pilih pembayaran yang mau dihapus (terbaru di atas). Pembayaran dibatalkan, "
                                     "tidak dihitung lagi sebagai bayar dan tidak masuk saldo dompet.", buttons)]

    @staticmethod
    def _payment(tx, actor, access, payment_id, confirmed):
        row = tx.sales_payment(payment_id)
        if row is None or row["cancelled"] or row["order_cancelled"]:
            return [Reply(actor.chat_id, STALE)]
        code = sales_module.order_code(row["order_number"])
        shown = (f"{code} · {row['customer']} ({row['city']}) · {rupiah(row['amount'])} {row['method']} · "
                 f"{row['paid_on']:%d-%m-%Y}")
        if not confirmed:
            return [Reply(actor.chat_id, f"🗑️ Hapus pembayaran ini?\n{shown}",
                          (("🗑️ Ya, hapus", f"mec:b:h:{payment_id.hex}"), ("❌ Batal", KEEP)))]
        if not tx.cancel_sales_payment(payment_id, operator_reference(actor.user_id)):
            return [Reply(actor.chat_id, STALE)]
        summary = next((s for s in tx.sales_summaries() if s["number"] == row["order_number"]), None)
        rest = ""
        if summary is not None:
            paid, total = summary["paid"], summary["total"]
            rest = (f"\nSudah dibayar {rupiah(paid)} dari {rupiah(total)}; "
                    + ("lunas." if paid >= total else f"sisa {rupiah(total - paid)}."))
        return ([Reply(actor.chat_id, f"✅ Pembayaran dihapus (dibatalkan):\n{shown}{rest}")]
                + RecordEdits._notice(access, f"menghapus pembayaran:\n{shown}"))

    # Biaya.

    @staticmethod
    def _pick_cost(tx, actor):
        rates = tx.cost_rates()
        if not rates:
            return [Reply(actor.chat_id, "Belum ada biaya.")]
        buttons = tuple(((rate[1][:60], f"me:c:h:{rate[0].hex}"),) for rate in rates[:MAX_PICK])
        return [Reply(actor.chat_id, "Pilih biaya yang mau dihapus.", buttons)]

    @staticmethod
    def _cost(tx, actor, rate_id, confirmed):
        rate = next((row for row in tx.cost_rates() if row[0] == rate_id), None)
        if rate is None:
            return [Reply(actor.chat_id, STALE)]
        used = {row[0] for row in tx.product_work() if row[3] == rate_id}
        users = [product[1] for product in tx.products() if product[0] in used]
        if users:
            return [Reply(actor.chat_id, f"Biaya {rate[1]} masih dipakai di produk: " + ", ".join(users)
                                         + ". Hapus dari bagian Kerja produk itu dulu "
                                           "(🏷️ Produk → ✏️ Ubah).")]
        if not confirmed:
            return [Reply(actor.chat_id, f"🗑️ Hapus biaya {rate[1]}?",
                          (("🗑️ Ya, hapus", f"mec:c:h:{rate_id.hex}"), ("❌ Batal", KEEP)))]
        tx.remove_cost_rate(rate_id)
        return [Reply(actor.chat_id, f"✅ Biaya {rate[1]} dihapus. Ketik biaya untuk melihat daftar.")]
