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

START = "sisa bahan"
CANCEL = "batal sisa"
HEADING = "sisa bahan:"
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
INVALID = ("Form sisa bahan tidak bisa dibaca. Setiap baris: nama bahan: jumlah, misalnya "
           "\"SH EF 1200x1020: 2.500\". Jumlah lembar harus bulat. Ketik sisa bahan untuk form baru.")
CHANGED = ("Stok berubah sejak pratinjau (mungkin ada barang masuk yang baru disimpan). "
           "Tidak ada yang disimpan. Ketik sisa bahan untuk form baru, lalu hitung ulang.")


def _key(name):
    return " ".join(str(name).split()).casefold()


def input_kind(text):
    if type(text) is not str:
        return None
    command = " ".join(text.split()).casefold()
    if command == START:
        return "start"
    if command == CANCEL:
        return "cancel"
    first = next((line for line in text.splitlines() if line.strip()), "")
    if " ".join(first.split()).casefold() == HEADING:
        return "form"
    return None


def _number(raw, unit):
    raw = raw.strip()
    if re.fullmatch(r"0+(?:,0+)?", raw):
        return Decimal(0)
    return _quantity(raw, unit)


def parse_counts(text, materials):
    """{material_id: counted} from the form; materials: (id, name, unit, stock)."""
    by_name = {}
    for material in materials:
        by_name.setdefault(_key(material[1]), []).append(material)
    counts = {}
    lines = [line for line in text.splitlines() if line.strip()]
    if len(text) > FORM_LIMIT or not lines or _key(lines[0]) != HEADING:
        raise ValueError("not a form")
    for line in lines[1:]:
        name, separator, value = line.rpartition(":")
        if not separator or not name.strip():
            raise ValueError("line without a name")
        value = " ".join(value.split())
        if value in ("", "-"):
            continue  # not counted
        number, _, unit_word = value.partition(" ")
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
    if not counts:
        raise ValueError("nothing counted")
    return counts


class StockCount:
    def __init__(self, transactions, minimums=False):
        self._transactions = transactions
        self._minimums = minimums is True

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
            if kind == "start":
                return self._start(tx, actor)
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
        if row["state"] == "consumed":
            return [Reply(actor.chat_id, "Sisa bahan ini sudah tersimpan; tidak bisa dibatalkan.")]
        if row["state"] != "pending":
            return [Reply(actor.chat_id, "Pratinjau ini sudah tidak berlaku.")]
        tx.cancel_count_draft(token)
        return [Reply(actor.chat_id, "Laporan sisa bahan dibatalkan.")]

    @staticmethod
    def _start(tx, actor):
        materials = tx.active_materials()
        if not materials:
            return [Reply(actor.chat_id, "Belum ada bahan di stok. Catat barang masuk dulu.")]
        lines, size = ["Sisa bahan:"], len("Sisa bahan:")
        for _, name, unit, stock in materials[:MAX_MATERIALS]:
            line = f"{name}: {quantity_text(stock, unit)}"
            if size + 1 + len(line) > FORM_BUDGET:
                break
            lines.append(line)
            size += 1 + len(line)
        replies = [Reply(actor.chat_id, HELP), Reply(actor.chat_id, "\n".join(lines))]
        left = len(materials) - (len(lines) - 1)
        if left:
            replies.append(Reply(actor.chat_id, f"Ada {left} bahan lain yang tidak muat; laporkan di form "
                                                "berikutnya: kirim form ini dulu, lalu tulis sendiri "
                                                "\"Sisa bahan:\" dan baris bahan lainnya."))
        return replies

    def _prepare(self, tx, actor, message_id, text):
        if message_id <= tx.last_count_message_id(actor.user_id):
            return [Reply(actor.chat_id, "Form lama tidak berlaku; kirim form sisa bahan baru.")]
        tx.supersede_count_drafts(actor.user_id)
        materials = tx.active_materials()
        try:
            counts = parse_counts(text, materials)
        except ValueError:
            return [Reply(actor.chat_id, INVALID)]
        lines = [dict(material_id=str(material_id), name=name, unit=unit,
                      system=str(stock), counted=str(counts[material_id]))
                 for material_id, name, unit, stock in materials if material_id in counts]
        now = tx.clock()
        row = dict(token=secrets.token_hex(24), owner_id=actor.user_id, chat_id=actor.chat_id,
                   message_id=message_id, snapshot={"lines": lines}, created_at=now,
                   expires_at=now + timedelta(minutes=10))
        tx.add_count_draft(row)
        text = ("Periksa sisa bahan:\n" + _summary(lines)
                + "\nBerlaku 10 menit. Setelah Simpan, stok menjadi angka sisa ini.")
        return [Reply(actor.chat_id, text, (("✅ Simpan", "sb:" + row["token"]),
                                            ("❌ Batal", "sbx:" + row["token"])))]

    def _confirm(self, tx, actor, token, access):
        row = tx.count_draft(token)
        if row is None or (row["owner_id"], row["chat_id"]) != (actor.user_id, actor.chat_id):
            return [Reply(actor.chat_id, "Konfirmasi tidak valid.")]
        if row["state"] == "consumed":
            return [Reply(actor.chat_id, "Sisa bahan ini sudah tersimpan. Ketik stok untuk melihat stok.")]
        if row["state"] != "pending" or tx.clock() >= row["expires_at"]:
            return [Reply(actor.chat_id, "Pratinjau tidak berlaku lagi; ketik sisa bahan untuk form baru.")]
        lines = row["snapshot"]["lines"]
        current = tx.lock_stock([line["material_id"] for line in lines])
        if any(current.get(line["material_id"]) != Decimal(line["system"]) for line in lines):
            tx.supersede_count_drafts(actor.user_id)
            return [Reply(actor.chat_id, CHANGED)]
        count_id = tx.post_count(row, operator_reference(actor.user_id))
        tx.consume_count(token, count_id)
        low = ""
        if self._minimums:
            rows = low_stock(tx.minimums(), {line["material_id"] for line in lines})
            if rows:
                low = "\n" + LOW_STOCK_HEADING + "\n" + "\n".join(low_stock_lines(rows, LOW_BUDGET))
        summary = _summary(lines, REPLY_BUDGET - len(low))
        replies = [Reply(actor.chat_id, "Sisa bahan tersimpan; stok sudah diperbarui.\n" + summary
                         + low + "\nKetik stok untuk melihat stok.")]
        role, name, owner_id = access
        surplus = any(Decimal(line["counted"]) > Decimal(line["system"]) for line in lines)
        if role != "owner":
            text = f"ℹ️ {name} ({ROLE_NAMES[role]}) melaporkan sisa bahan.\n" + summary
            if surplus:
                text += "\nAda selisih lebih: mungkin ada surat jalan yang belum dicatat. Mohon dicek."
            text += low
            replies.append(Reply(owner_id, text))
        return replies


def _line_text(line):
    system, counted, unit = Decimal(line["system"]), Decimal(line["counted"]), line["unit"]
    text = f"- {line['name']}: {quantity_text(system, unit)} → {quantity_text(counted, unit)}"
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
