"""Koreksi barang masuk: cancel a saved delivery note (rencana no 6b).

Owner decisions 2026-12-06 (docs/business/koreksi_stok.md):
- Quantity, material and price are corrected by cancelling the wrong note
  and recording the right one again with the goods form.
- The Owner and Admins cancel; the Owner is told when an Admin does.
- The note and its lines are kept; the cancellation is its own record.
- Stock goes back by the note's quantities, except for a material counted
  with sisa bahan after the note was saved: its stock already follows the
  count and is left as it is.

`koreksi barang masuk` lists the newest notes with a button each;
`koreksi barang masuk <No. catatan>` finds an older one. The bot shows the
note and what happens to the stock, and cancels on the second button.

Uses the goods-receipt transactions (same role, same lock); one transaction
per request, replies sent after it commits.
"""
from datetime import timedelta, timezone
import json
import re
from uuid import UUID

from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import ROLE_NAMES, _access, operator_reference
from core.app.goods_receipt_form import quantity_text, rupiah

COMMANDS = ("koreksi barang masuk", "batalkan barang masuk")
COMMAND = re.compile(r"(?:koreksi|batalkan) barang masuk(?: ([0-9a-f]{8,32}))?")
PICK = re.compile(r"kb:([0-9a-f]{32})")
CONFIRM = re.compile(r"kbc:([0-9a-f]{32})")
KEEP = "kbn"
LIST_LIMIT = 10
SHORT_NAMES = 3
SHORT_BUDGET = 300
DECIDERS = {"owner", "admin"}
WIB = timezone(timedelta(hours=7))
ONLY_DECIDERS = "Hanya Owner dan Admin yang bisa mengoreksi barang masuk."
NOT_FOUND = "Surat jalan tidak ditemukan. Ketik koreksi barang masuk untuk melihat daftar."
RECORD_AGAIN = "Catat surat jalan yang benar dengan: barang masuk"


def _text(text):
    return " ".join(text.split()).casefold() if type(text) is str else None


def command_kind(text):
    """'command' for the correction commands, else None."""
    text = _text(text)
    return "command" if text is not None and COMMAND.fullmatch(text) else None


def _day(value):
    return value.astimezone(WIB).strftime("%d-%m-%Y") if hasattr(value, "astimezone") else value.strftime("%d-%m-%Y")


def _short(receipt_id):
    return str(receipt_id)[:8]


def _clip(lines, budget):
    """Lines cut to `budget` characters so a reply fits one Telegram message."""
    kept, size = [], 0
    for shown, line in enumerate(lines):
        if size + len(line) + 1 > budget:
            kept.append(f"... dan {len(lines) - shown} baris lain")
            break
        kept.append(line)
        size += len(line) + 1
    return kept


def _label(row):
    receipt_id, supplier, number, document_date, received_at, _ = row
    day = (document_date or received_at.astimezone(WIB).date()).strftime("%d-%m")
    supplier = supplier if len(supplier) <= 18 else supplier[:17] + "…"
    return f"{day} · {number or 'tanpa no.'} · {supplier}"[:60]


class ReceiptCorrection:
    def __init__(self, transactions):
        self._transactions = transactions

    def handle(self, actor, text):
        """Replies for the correction commands; None for any other text."""
        if command_kind(text) is None:
            return None
        if not _private(actor):
            chat = getattr(actor, "chat_id", None)
            return [Reply(chat, DENIED)] if type(chat) is int else []
        prefix = COMMAND.fullmatch(_text(text)).group(1)
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None:
                return [Reply(actor.chat_id, DENIED)]
            if access[0] not in DECIDERS:
                return [Reply(actor.chat_id, ONLY_DECIDERS)]
            if prefix is not None:
                found = tx.receipts_by_prefix(prefix, LIST_LIMIT)
                if not found:
                    return [Reply(actor.chat_id, NOT_FOUND)]
                if len(found) == 1:
                    return self._preview(tx, actor, found[0][0])
                return [Reply(actor.chat_id, "Ada beberapa catatan dengan awalan itu; pilih surat jalannya:",
                              self._buttons(found))]
            return self._list(tx, actor)

    def press(self, actor, data):
        """Replies for a correction button; None if the data is not ours."""
        if type(data) is not str:
            return None
        pick, confirm = PICK.fullmatch(data), CONFIRM.fullmatch(data)
        if pick is None and confirm is None and data != KEEP:
            return None
        if not _private(actor):
            chat = getattr(actor, "chat_id", None)
            return [Reply(chat, DENIED)] if type(chat) is int else []
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None or access[0] not in DECIDERS:
                return [Reply(actor.chat_id, DENIED)]
            if data == KEEP:
                return [Reply(actor.chat_id, "Tidak ada yang dibatalkan.")]
            if pick is not None:
                return self._preview(tx, actor, UUID(pick.group(1)))
            return self._cancel(tx, actor, access, UUID(confirm.group(1)))

    @staticmethod
    def _list(tx, actor):
        rows = tx.recent_receipts(LIST_LIMIT)
        if not rows:
            return [Reply(actor.chat_id, "Belum ada barang masuk yang bisa dikoreksi.")]
        text = ("Pilih surat jalan yang salah (terbaru di atas). Setelah dibatalkan, catat yang benar "
                "dengan barang masuk.\nSurat jalan lebih lama: koreksi barang masuk <No. catatan>")
        return [Reply(actor.chat_id, text, ReceiptCorrection._buttons(rows))]

    @staticmethod
    def _buttons(rows):
        return tuple(((_label(row), "kb:" + row[0].hex),) for row in rows)

    @staticmethod
    def _describe(plan):
        date = plan["document_date"]
        lines = [
            "Supplier: " + json.dumps(plan["supplier_name"], ensure_ascii=False),
            "No. Surat Jalan: " + (plan["document_number"] or "-")
            + " · Tanggal: " + ("-" if date is None else date.strftime("%d-%m-%Y")),
            f"No. catatan: {_short(plan['receipt_id'])} · dicatat {_day(plan['received_at'])}",
            "Barang:",
        ]
        for item in plan["items"]:
            text = f"{item['line_number']}. {json.dumps(item['name'], ensure_ascii=False)} — " \
                   f"{quantity_text(item['qty'], item['unit'])}"
            if item["price"] is not None:
                text += f" × {rupiah(item['price'])}"
            lines.append(text)
        return lines[:4] + _clip(lines[4:], 1500)

    @staticmethod
    def _effects(plan, done):
        lines = []
        for material in plan["materials"]:
            name, unit, stock = material["name"], material["unit"], material["stock"]
            if material["counted_at"] is not None:
                lines.append(f"- {name}: stok tetap {quantity_text(stock, unit)} (sudah ada laporan sisa bahan "
                             f"{_day(material['counted_at'])}; stok mengikuti hitungan itu)")
            elif done:
                lines.append(f"- {name}: {quantity_text(stock + material['qty'], unit)} → "
                             f"{quantity_text(stock, unit)}")
            else:
                lines.append(f"- {name}: {quantity_text(stock, unit)} → "
                             f"{quantity_text(stock - material['qty'], unit)}")
        return _clip(lines, 1700)

    def _preview(self, tx, actor, receipt_id):
        plan = tx.cancellation(receipt_id)
        if plan is None:
            return [Reply(actor.chat_id, NOT_FOUND)]
        if plan["cancelled_at"] is not None:
            return [Reply(actor.chat_id, f"Surat jalan ini sudah dibatalkan ({_day(plan['cancelled_at'])}). "
                                         + RECORD_AGAIN)]
        short = [m for m in plan["materials"] if m["counted_at"] is None and m["stock"] < m["qty"]]
        text = "\n".join(["Batalkan surat jalan ini?"] + self._describe(plan)
                         + ["Akibat ke stok:"] + self._effects(plan, False))
        if short:
            names = ", ".join(m["name"] for m in short[:SHORT_NAMES])
            if len(short) > SHORT_NAMES:
                names += f" dan {len(short) - SHORT_NAMES} bahan lain"
            names = names if len(names) <= SHORT_BUDGET else names[:SHORT_BUDGET - 1] + "…"
            return [Reply(actor.chat_id, text + f"\nTidak bisa dibatalkan: stok {names} sekarang lebih kecil "
                                                "dari isi surat jalan. Laporkan sisa bahan dulu, lalu coba lagi.")]
        text += "\nSetelah dibatalkan, catatan ini tetap tersimpan sebagai riwayat. " + RECORD_AGAIN
        return [Reply(actor.chat_id, text, (("🗑 Batalkan surat jalan", "kbc:" + plan["receipt_id"].hex),
                                            ("❌ Tidak", KEEP)))]

    def _cancel(self, tx, actor, access, receipt_id):
        plan = tx.cancellation(receipt_id, lock=True)
        if plan is None:
            return [Reply(actor.chat_id, NOT_FOUND)]
        if plan["cancelled_at"] is not None:
            return [Reply(actor.chat_id, "Surat jalan ini sudah dibatalkan. " + RECORD_AGAIN)]
        if any(m["counted_at"] is None and m["stock"] < m["qty"] for m in plan["materials"]):
            return self._preview(tx, actor, receipt_id)
        tx.cancel_receipt(plan, operator_reference(actor.user_id))
        for material in plan["materials"]:
            if material["counted_at"] is None:
                material["stock"] -= material["qty"]
        number = plan["document_number"] or _short(plan["receipt_id"])
        summary = self._effects(plan, True)
        replies = [Reply(actor.chat_id, "\n".join(
            [f"Surat jalan {number} dari {plan['supplier_name']} dibatalkan.", "Stok:"] + summary
            + [RECORD_AGAIN]))]
        role, name, owner_id = access
        if role != "owner":
            replies.append(Reply(owner_id, "\n".join(
                [f"ℹ️ {name} ({ROLE_NAMES[role]}) membatalkan surat jalan {number} dari "
                 f"{plan['supplier_name']} (No. catatan {_short(plan['receipt_id'])}).", "Stok:"] + summary)))
        return replies
