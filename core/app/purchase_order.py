"""PO pembelian dari foto atau form (rencana No 8 tahap 2, langkah 8b).

Owner decisions 2026-12-09 (docs/business/laporan_pembelian.md):
- A PO photo captioned `catat po` is read by AI into the form below; the
  person checks the preview and presses Simpan. The form can also be typed.
  DO and nota come later.
- Owner and Admin record POs; the Owner is told when an Admin saves one.
- A material is known by its category (EF / SF), sheet size and grammage,
  never picked from a list. Prices differ per supplier and include PPN.
- The DP asked for is recorded; a DP that is not 50% of the PO value is
  only a warning (Owner: "cukup dicatat dan diberi peringatan saja").
- Every unclear or unusual value is a warning, never a refusal.

Sisa PO (rencana 8d, migration 0021): `sisa po` lists the POs not yet
fully received, line by line (core/app/order_receipts.py).

A saved PO does not change stock: stock follows delivery notes. The prices
become the supplier's price list (`harga`).

Koreksi PO (Owner approved 2026-12-09, migration 0019): `koreksi po` lists
the newest POs with a button each (`koreksi po <No. catatan>` for older
ones); the second button cancels. The PO is kept as history and no longer
counts. A wrong PO is corrected by cancelling it and recording it again.

Uses the goods-receipt transactions (same role); one transaction per
request, replies sent after it commits.
"""
from datetime import timedelta, timezone
from decimal import Decimal
import json
import re
import secrets
from uuid import UUID

from core.app import order_receipts
from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import ROLE_NAMES, owner_chat, _access, _positive_id, operator_reference
from core.app.goods_receipt_form import (
    FormError, MAX_ITEMS, _clean, _date, _price, _q, _quantity, quantity_text, rupiah,
)

START = "catat po"
CANCEL = "batal po"
HEADING = "po pembelian:"
CONFIRM = re.compile(r"po:([0-9a-f]{48})")
# Cancel names its own draft: an old preview's ❌ never cancels a newer form.
CANCEL_BUTTON = re.compile(r"pox:([0-9a-f]{48})")
DECIDERS = {"owner", "admin"}
ONLY_DECIDERS = "PO hanya dicatat oleh Owner dan Admin."
CATEGORIES = ("EF", "SF")
HEADER_LABELS = {
    "supplier": "supplier",
    "tanggal": "order_date",
    "no. po": "document_number",
    "no po": "document_number",
    "dp diminta": "dp_requested",
    "dp": "dp_requested",
}
ITEMS_LABEL = "barang"
PRICE_CHANGE = Decimal("0.20")
PREVIEW_LIMIT = 3900
TEMPLATE = "PO pembelian:\nSupplier:\nTanggal:\nNo. PO:\nDP diminta:\nBarang:\n"
HELP = (
    "Cara mencatat PO:\n"
    "- Paling mudah: kirim foto PO dengan keterangan: catat po\n"
    "- Dari Excel/CSV (kolom Ukuran dan Jumlah, satu PO per berkas): kirim berkasnya dengan keterangan: catat po\n"
    "- Atau salin form di bawah, isi, lalu kirim.\n"
    "- Satu baris per barang: kategori ukuran gramatur; jumlah lembar; harga per lembar\n"
    "- Contoh: EF 1175x525 K125/M125/M125; 6.000; 2.882\n"
    "- Kategori EF atau SF. Harga sudah termasuk PPN; boleh dikosongkan bila belum ada.\n"
    "- No. PO, Tanggal dan DP diminta boleh dikosongkan.\n"
    "- Ketik sisa po untuk melihat PO yang barangnya belum lengkap datang."
)
STATUS = ("sisa po", "status po")
INVALID = ("Form PO tidak bisa dibaca. Setiap barang satu baris: kategori ukuran gramatur; "
           "jumlah lembar; harga, misalnya \"EF 1175x525 K125/M125/M125; 6.000; 2.882\". "
           "Ketik catat po untuk form baru.")
EDITED = "Edit tidak disimpan. Pratinjau PO dari pesan itu dibatalkan; kirim form baru."
CORRECT = re.compile(r"(?:koreksi|batalkan) po(?: ([0-9a-f]{8,32}))?")
PICK = re.compile(r"pok:([0-9a-f]{32})")
CANCEL_ORDER = re.compile(r"pokc:([0-9a-f]{32})")
KEEP = "pokn"
LIST_LIMIT = 10
NOT_FOUND = "PO tidak ditemukan. Ketik koreksi po untuk melihat daftar."
NOT_INSTALLED = "Koreksi PO belum dipasang di server (migrasi 0019)."
RECORD_AGAIN = "Catat PO yang benar dengan foto berketerangan catat po, atau ketik catat po."

_MATERIAL = re.compile(
    r"(?P<category>[A-Za-z]{2})\s+(?P<width>[0-9]{2,5})\s*[xX×*]\s*(?P<length>[0-9]{2,5})\s+(?P<grammage>.+)")
_GRAMMAGE = re.compile(r"[A-Z]{1,3}[0-9]{2,3}(?:/[A-Z]{1,3}[0-9]{2,3}){1,4}")
# "WK 150/M125" is "WK150/M125"; a word before the grammage ("TL") is dropped.
_LETTERS_SPACE = re.compile(r"(?<![A-Z])([A-Z]{1,3})\s+(?=[0-9])")
_SLASH = re.compile(r"\s*/\s*")
_SPACE = re.compile(r"\s+")


def input_kind(text):
    if type(text) is not str:
        return None
    command = " ".join(text.split()).casefold()
    if command == START:
        return "start"
    if command == CANCEL:
        return "cancel"
    if CORRECT.fullmatch(command):
        return "correct"
    if command in STATUS:
        return "status"
    lines = [line for line in text.splitlines() if line.strip()]
    if any(line.strip().casefold() == HEADING for line in lines):
        return "form"
    return None


def material_name(category, width, length, grammage):
    """The name delivery notes use, e.g. 'SH EF 1175x525 K125/M125/M125'."""
    return f"SH {category} {width}x{length} {grammage}"


def grammage_text(raw):
    """'TL K125 / M125/M125' -> 'K125/M125/M125'; ValueError if unreadable."""
    text = _LETTERS_SPACE.sub(r"\1", _SLASH.sub("/", _SPACE.sub(" ", raw.upper()).strip()))
    words = [word for word in text.split(" ") if "/" in word]
    if len(words) != 1 or not _GRAMMAGE.fullmatch(words[-1]):
        raise ValueError("unreadable grammage")
    return words[-1]


def _item(line, number):
    parts = [part.strip() for part in re.split(r"[;|]", line)]
    while parts and not parts[-1]:
        parts.pop()
    if not 2 <= len(parts) <= 3:
        raise FormError(f"barang {number}: tulis 'kategori ukuran gramatur; jumlah; harga'")
    match = _MATERIAL.fullmatch(_SPACE.sub(" ", parts[0]))
    if match is None or match["category"].upper() not in CATEGORIES:
        raise FormError(f"barang {number}: {_q(parts[0])} tidak terbaca; tulis mis. 'EF 1175x525 K125/M125/M125'")
    try:
        grammage = grammage_text(match["grammage"])
    except ValueError:
        raise FormError(f"barang {number}: gramatur {_q(match['grammage'])} tidak terbaca; "
                        "tulis mis. K125/M125/M125") from None
    amount = parts[1].casefold().removesuffix("lembar").removesuffix("lbr").strip()
    try:
        qty = _quantity(amount, "sheet")
    except ValueError:
        qty = None
    if qty is None or qty != qty.to_integral_value():
        raise FormError(f"barang {number}: jumlah {_q(parts[1])} tidak terbaca; tulis lembar bulat, mis. 6.000")
    price = None
    if len(parts) == 3:
        try:
            price = _price(parts[2])
        except ValueError:
            raise FormError(f"barang {number}: harga {_q(parts[2])} tidak terbaca; tulis mis. 2.882") from None
        if price <= 0:
            raise FormError(f"barang {number}: harga harus lebih dari 0, atau kosongkan")
    category, width, length = match["category"].upper(), int(match["width"]), int(match["length"])
    return {
        "category": category, "width": width, "length": length, "grammage": grammage,
        "name": material_name(category, width, length, grammage),
        "qty": str(int(qty)), "price": None if price is None else str(int(price)),
    }


def parse_order(text):
    """Return a JSON-safe snapshot, or raise ValueError (FormError with a hint)."""
    if type(text) is not str or len(text) > 3500:
        raise ValueError("form too large")
    lines = [line for line in text.splitlines() if line.strip()]
    headings = [i for i, line in enumerate(lines) if line.strip().casefold() == HEADING]
    if not headings:
        raise ValueError("no heading")
    header, items, in_items = {}, [], False
    for line in lines[headings[-1] + 1:]:
        label, separator, value = line.partition(":")
        key = " ".join(label.split()).casefold()
        if not in_items and separator and key in HEADER_LABELS:
            field = HEADER_LABELS[key]
            if field in header:
                raise FormError(f"{label.strip()} ditulis dua kali")
            header[field] = value.strip() or None
        elif not in_items and separator and key == ITEMS_LABEL:
            in_items = True
            if value.strip():
                items.append(_item(value, len(items) + 1))
        elif in_items:
            items.append(_item(line, len(items) + 1))
        else:
            raise FormError(f"baris {_q(line)} tidak dikenal")
    if not header.get("supplier"):
        raise FormError("Supplier wajib diisi")
    if not items:
        raise FormError("belum ada barang di bawah 'Barang:'")
    if len(items) > MAX_ITEMS:
        raise FormError(f"{len(items)} barang; paling banyak {MAX_ITEMS} per PO")
    order_date = None
    if header.get("order_date"):
        try:
            order_date = _date(header["order_date"]).isoformat()
        except ValueError:
            raise FormError(f"tanggal {_q(header['order_date'])} tidak terbaca; tulis 02-09-2026") from None
    dp = None
    if header.get("dp_requested"):
        try:
            dp = _price(header["dp_requested"])
        except ValueError:
            raise FormError(f"DP {_q(header['dp_requested'])} tidak terbaca; tulis mis. 19.584.000") from None
        dp = None if dp == 0 else str(dp)
    return {
        "supplier": _clean(header["supplier"], 128),
        "order_date": order_date,
        "document_number": (None if not header.get("document_number")
                            else _clean(header["document_number"], 64)),
        "dp_requested": dp,
        "items": items,
    }


def line_value(item):
    if item["price"] is None:
        return None
    return Decimal(item["qty"]) * Decimal(item["price"])


def order_value(items):
    """(value of the priced lines, every line priced)."""
    values = [line_value(item) for item in items]
    return sum((v for v in values if v is not None), Decimal(0)), all(v is not None for v in values)


def size_key(name):
    """One key for a sheet whatever the order its size is written in."""
    plain = " ".join(str(name).split()).casefold().replace("×", "x")
    return re.sub(r"(?<![0-9])([0-9]{2,5})x([0-9]{2,5})(?![0-9])",
                  lambda m: "x".join(sorted((m.group(1), m.group(2)), key=int)), plain)


def warnings(snapshot, last_prices=(), same_day=0):
    """Things worth a second look; Simpan still saves.

    last_prices: (material name, unit price) of this supplier's earlier POs,
    newest first. same_day: POs already recorded for this supplier and date.
    """
    found = []
    if same_day:
        found.append("⚠️ PO ganda? Sudah ada PO dari supplier ini dengan tanggal yang sama.")
    value, complete = order_value(snapshot["items"])
    for number, item in enumerate(snapshot["items"], 1):
        if item["price"] is None:
            found.append(f"⚠️ Barang {number}: harga belum ada.")
    if snapshot["dp_requested"] is not None:
        dp = Decimal(snapshot["dp_requested"])
        if not complete:
            found.append("⚠️ DP belum bisa diperiksa karena ada harga yang kosong.")
        elif dp != value / 2:
            half = (value / 2).quantize(Decimal("1"))
            found.append(f"⚠️ DP diminta {rupiah(dp)}, padahal 50% dari nilai PO {rupiah(half)} "
                         f"(selisih {rupiah(abs(dp - half))}). Periksa kertasnya.")
    last = {}
    for name, price in last_prices:
        last.setdefault(size_key(name), Decimal(price))
    for number, item in enumerate(snapshot["items"], 1):
        before = last.get(size_key(item["name"]))
        if item["price"] is None or not before:
            continue
        change = (Decimal(item["price"]) - before) / before
        if abs(change) > PRICE_CHANGE:
            word = "naik" if change > 0 else "turun"
            found.append(f"⚠️ Barang {number}: harga {rupiah(item['price'])}, PO terakhir {rupiah(before)} "
                         f"({word} {abs(change) * 100:.0f}%).")
    return found


def _fit(lines, room):
    if not lines:
        return []
    shown = ["", "⚠️ Perlu dicek (kalau memang benar, tetap tekan Simpan):"]
    size = len(shown[1]) + 1
    for number, line in enumerate(lines):
        line = "• " + line.removeprefix("⚠️ ")
        if size + len(line) + 1 > room:
            shown.append(f"• ... dan {len(lines) - number} catatan lain")
            break
        shown.append(line)
        size += len(line) + 1
    return shown


def preview_text(snapshot, notes):
    day = snapshot["order_date"]
    lines = [
        "🧾 Periksa PO",
        "Supplier: " + snapshot["supplier"],
        "Tanggal: " + ("-" if day is None else "-".join(reversed(day.split("-")))),
        "No. PO: " + (snapshot["document_number"] or "-"),
        "",
        "📦 Barang",
    ]
    for number, item in enumerate(snapshot["items"], 1):
        lines.append(f"{number}. {item['name']}")
        text = "    " + quantity_text(item["qty"], "sheet")
        if item["price"] is None:
            text += " · harga belum ada"
        else:
            text += f" × {rupiah(item['price'])} = {rupiah(line_value(item))}"
        lines.append(text)
    value, complete = order_value(snapshot["items"])
    lines += ["", "💰 Nilai PO: " + rupiah(value) + ("" if complete else " (sebagian tanpa harga)")]
    if snapshot["dp_requested"] is not None:
        lines.append("💵 DP diminta: " + rupiah(snapshot["dp_requested"]))
    tail = ["", "Berlaku 10 menit. PO tidak mengubah stok; stok bertambah dari surat jalan."]
    room = PREVIEW_LIMIT - len("\n".join(lines + tail)) - 1
    return "\n".join(lines + _fit(notes, room) + tail)


class PurchaseOrder:
    def __init__(self, transactions):
        self._transactions = transactions


    def owner_chat(self):
        """The active Owner's Telegram ID, for paid-reader alerts on photos."""
        return owner_chat(self._transactions)
    def authorized(self, actor):
        """Owner or Admin; checked before reading a photo."""
        if not _private(actor):
            return False
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
        return access is not None and access[0] in DECIDERS

    def handle(self, actor, message_id, text):
        """Replies for the commands and form; None for any other text."""
        kind = input_kind(text)
        if kind is None:
            return None
        if not _private(actor) or not _positive_id(message_id):
            chat = getattr(actor, "chat_id", None)
            return [Reply(chat, DENIED)] if type(chat) is int else []
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None:
                return [Reply(actor.chat_id, DENIED)]
            if access[0] not in DECIDERS:
                return [Reply(actor.chat_id, ONLY_DECIDERS)]
            if kind == "start":
                return [Reply(actor.chat_id, HELP), Reply(actor.chat_id, TEMPLATE)]
            if kind == "cancel":
                tx.supersede_order_drafts(actor.user_id)
                return [Reply(actor.chat_id, "Draft PO dibatalkan.")]
            if kind == "status":
                if not tx.order_matching_ready():
                    return [Reply(actor.chat_id, order_receipts.NOT_INSTALLED)]
                return [Reply(actor.chat_id, order_receipts.status_text(
                    tx.open_order_lines(order_receipts.TOLERANCE)))]
            if kind == "correct":
                return self._correct(tx, actor, CORRECT.fullmatch(" ".join(text.split()).casefold()).group(1))
            return self._prepare(tx, actor, message_id, text)

    def press(self, actor, data):
        """Replies for Simpan / Batal on a preview; None if the data is not ours."""
        match = CONFIRM.fullmatch(data) if type(data) is str else None
        cancel = CANCEL_BUTTON.fullmatch(data) if type(data) is str else None
        pick = PICK.fullmatch(data) if type(data) is str else None
        cancel_order = CANCEL_ORDER.fullmatch(data) if type(data) is str else None
        if match is None and cancel is None and pick is None and cancel_order is None and data != KEEP:
            return None
        if not _private(actor):
            chat = getattr(actor, "chat_id", None)
            return [Reply(chat, DENIED)] if type(chat) is int else []
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None or access[0] not in DECIDERS:
                return [Reply(actor.chat_id, DENIED)]
            if data == KEEP:
                return [Reply(actor.chat_id, "Tidak ada PO yang dibatalkan.")]
            if pick is not None:
                return self._order_preview(tx, actor, UUID(pick.group(1)))
            if cancel_order is not None:
                return self._cancel_order(tx, actor, access, UUID(cancel_order.group(1)))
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
            row = tx.order_draft_by_message(actor.user_id, message_id)
            if row is None:
                return None
            if row["state"] == "consumed":
                return [Reply(actor.chat_id, "Edit tidak mengubah PO yang sudah tersimpan.")]
            tx.cancel_order_draft(row["token"])
            return [Reply(actor.chat_id, EDITED)]

    @staticmethod
    def _cancel(tx, actor, token):
        row = tx.order_draft(token)
        if row is None or (row["owner_id"], row["chat_id"]) != (actor.user_id, actor.chat_id):
            return [Reply(actor.chat_id, "Konfirmasi tidak valid.")]
        if row["state"] == "consumed":
            return [Reply(actor.chat_id, "PO ini sudah tersimpan; tidak bisa dibatalkan.")]
        if row["state"] != "pending":
            return [Reply(actor.chat_id, "Pratinjau ini sudah tidak berlaku.")]
        tx.cancel_order_draft(token)
        return [Reply(actor.chat_id, "Draft PO dibatalkan.")]

    def _prepare(self, tx, actor, message_id, text, notes=()):
        if message_id <= tx.last_order_message_id(actor.user_id):
            return [Reply(actor.chat_id, "Form lama tidak berlaku; kirim form PO baru.")]
        tx.supersede_order_drafts(actor.user_id)
        try:
            snapshot = parse_order(text)
        except ValueError as error:
            hint = getattr(error, "hint", None)
            return [Reply(actor.chat_id, ("" if hint is None else "Yang perlu dibetulkan: " + hint + ".\n\n")
                          + INVALID)]
        found = list(notes) + warnings(snapshot, tx.supplier_order_prices(snapshot["supplier"]),
                                       tx.same_day_orders(snapshot["supplier"], snapshot["order_date"]))
        now = tx.clock()
        row = dict(token=secrets.token_hex(24), owner_id=actor.user_id, chat_id=actor.chat_id,
                   message_id=message_id, snapshot=snapshot, created_at=now,
                   expires_at=now + timedelta(minutes=10))
        tx.add_order_draft(row)
        return [Reply(actor.chat_id, preview_text(snapshot, found),
                      (("✅ Simpan", "po:" + row["token"]), ("❌ Batal", "pox:" + row["token"])))]

    def prepare_read(self, actor, message_id, text, notes=()):
        """The preview for a form read from a photo, with the reading's own notes."""
        if not _private(actor) or not _positive_id(message_id):
            return [Reply(actor.chat_id, DENIED)] if type(getattr(actor, "chat_id", None)) is int else []
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None or access[0] not in DECIDERS:
                return [Reply(actor.chat_id, DENIED)]
            return self._prepare(tx, actor, message_id, text, notes)

    @staticmethod
    def _confirm(tx, actor, token, access):
        row = tx.order_draft(token)
        if row is None or (row["owner_id"], row["chat_id"]) != (actor.user_id, actor.chat_id):
            return [Reply(actor.chat_id, "Konfirmasi tidak valid.")]
        snapshot = row["snapshot"]
        if row["state"] == "consumed":
            return [Reply(actor.chat_id, _saved(snapshot, row["order_id"]))]
        if row["state"] != "pending" or tx.clock() >= row["expires_at"]:
            return [Reply(actor.chat_id, "Pratinjau tidak berlaku lagi; kirim foto atau form PO lagi.")]
        order_id = tx.post_order(row, operator_reference(actor.user_id))
        tx.consume_order(token, order_id)
        replies = [Reply(actor.chat_id, _saved(snapshot, order_id))]
        role, name, owner_id = access
        if role != "owner":
            replies.append(Reply(owner_id, f"ℹ️ {name} ({ROLE_NAMES[role]}) mencatat PO.\n"
                                           + _saved(snapshot, order_id, heading=False)))
        return replies


    # Koreksi PO (migration 0019).

    @staticmethod
    def _correct(tx, actor, prefix):
        if not tx.order_cancellations_ready():
            return [Reply(actor.chat_id, NOT_INSTALLED)]
        rows = tx.recent_orders(LIST_LIMIT, prefix)
        if not rows:
            return [Reply(actor.chat_id, NOT_FOUND if prefix else "Belum ada PO yang bisa dikoreksi.")]
        if prefix is not None and len(rows) == 1:
            return PurchaseOrder._order_preview(tx, actor, rows[0][0])
        text = ("Pilih PO yang salah (terbaru di atas). Setelah dibatalkan, catat yang benar lagi.\n"
                "PO lebih lama: koreksi po <No. catatan>")
        return [Reply(actor.chat_id, text, tuple(((_order_label(row), "pok:" + row[0].hex),) for row in rows))]

    @staticmethod
    def _order_preview(tx, actor, order_id):
        if not tx.order_cancellations_ready():
            return [Reply(actor.chat_id, NOT_INSTALLED)]
        order = tx.order(order_id)
        if order is None:
            return [Reply(actor.chat_id, NOT_FOUND)]
        if order["cancelled_at"] is not None:
            return [Reply(actor.chat_id, "PO ini sudah dibatalkan. " + RECORD_AGAIN)]
        text = "\n".join(["🗑 Batalkan PO ini?", ""] + _order_lines(order)
                         + ["", "Setelah dibatalkan, PO tetap tersimpan sebagai riwayat, tetapi tidak dihitung "
                            "lagi di harga dan laporan. Stok tidak berubah."])
        return [Reply(actor.chat_id, text, (("🗑 Batalkan PO", "pokc:" + order["order_id"].hex),
                                            ("❌ Tidak", KEEP)))]

    @staticmethod
    def _cancel_order(tx, actor, access, order_id):
        if not tx.order_cancellations_ready():
            return [Reply(actor.chat_id, NOT_INSTALLED)]
        order = tx.order(order_id)
        if order is None:
            return [Reply(actor.chat_id, NOT_FOUND)]
        if order["cancelled_at"] is not None:
            return [Reply(actor.chat_id, "PO ini sudah dibatalkan. " + RECORD_AGAIN)]
        tx.cancel_order(order_id, operator_reference(actor.user_id))
        short = str(order_id)[:8]
        replies = [Reply(actor.chat_id, f"PO dari {order['supplier_name']} (No. catatan {short}) dibatalkan. "
                                        + RECORD_AGAIN)]
        role, name, owner_id = access
        if role != "owner":
            replies.append(Reply(owner_id, f"ℹ️ {name} ({ROLE_NAMES[role]}) membatalkan PO dari "
                                           f"{order['supplier_name']} (No. catatan {short})."))
        return replies


WIB = timezone(timedelta(hours=7))  # the PO price queries also date by Asia/Jakarta


def _order_day(order_date, recorded_at):
    """The written order date, else the day it was saved, in WIB."""
    return order_date if order_date is not None else recorded_at.astimezone(WIB).date()


def _day(order):
    return _order_day(order["order_date"], order["recorded_at"]).strftime("%d-%m-%Y")


def _value_text(value, complete):
    if complete:
        return rupiah(value)
    return rupiah(value) + " (sebagian tanpa harga)" if value else "belum ada harga"


def _order_label(row):
    order_id, supplier, number, order_date, recorded_at, lines, value, complete = row
    day = _order_day(order_date, recorded_at).strftime("%d-%m")
    supplier = supplier if len(supplier) <= 18 else supplier[:17] + "…"
    value = rupiah(value) if complete else (rupiah(value) + "+" if value else "tanpa harga")
    return f"{day} · {supplier} · {lines} brg · {value}"[:60]


def _order_lines(order):
    lines = [
        "Supplier: " + json.dumps(order["supplier_name"], ensure_ascii=False),
        "Tanggal: " + _day(order) + " · No. PO: " + (order["document_number"] or "-"),
        f"No. catatan: {str(order['order_id'])[:8]}",
    ]
    value, complete = Decimal(0), True
    for number, name, qty, price in order["lines"][:MAX_ITEMS]:
        text = f"{number}. {name} — {quantity_text(qty, 'sheet')}"
        if price is not None:
            text += f" × {rupiah(price)}"
            value += qty * price
        else:
            text += " × (tanpa harga)"
            complete = False
        lines.append(text)
    lines.append("💰 Nilai PO: " + _value_text(value, complete))
    return lines


def _saved(snapshot, order_id, heading=True):
    value, complete = order_value(snapshot["items"])
    lines = ["✅ PO tersimpan", ""] if heading else []
    lines += [f"Supplier: {snapshot['supplier']}",
              f"{len(snapshot['items'])} barang · nilai {rupiah(value)}" + ("" if complete else " (sebagian tanpa harga)"),
              f"No. catatan: {str(order_id)[:8]}"]
    if heading:
        lines += ["", "Harganya sudah masuk daftar harga. Ketik harga untuk melihat."]
    return "\n".join(lines)
