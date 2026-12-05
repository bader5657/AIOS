"""Goods-receipt ("barang masuk") workflow; transactions injected.

One transaction per message; reply only after the transaction commits.
Simpan records the supplier delivery note and posts stock in the same
transaction (Owner decision 2026-12-05). Posted stock is never edited here.

Used by the Owner and by active Admin / Karyawan (docs/business/sistem_peran.md,
tahap 3b). Each person has their own drafts. When an Admin or Karyawan saves,
the Owner gets a notice (Owner decision 2026-12-05).
"""
from datetime import timedelta
import hashlib
import json
import re
import secrets
from uuid import UUID

from core.app.customer_registration import Actor
from core.app.goods_receipt_form import (
    HELP, TEMPLATE, colly_text, input_kind, line_total, parse_form, quantity_text, rupiah,
)

TOKEN = re.compile(r"[0-9a-f]{48}")
CONFIRM_COMMAND = "konfirmasi_barang"
STOCK_REPLY_LIMIT = 3900
INVALID = (
    "Data barang masuk tidak valid. Periksa: Supplier wajib diisi; setiap barang "
    "satu baris 'nama; jumlah satuan; harga; coli' dengan satuan kg, lembar, pcs, "
    "roll atau pack; jumlah lembar harus bulat; coli ditulis '40 coli' (isi sama) "
    "atau '121 coli @ 50' (sisa kurang dari satu coli); "
    "Tanggal ditulis 01-09-2025; paling banyak 20 barang.\n\n"
)


def _positive_id(value):
    return type(value) is int and 0 < value < 2**63


def _admitted(actor, message_id):
    return (isinstance(actor, Actor) and _positive_id(actor.user_id)
            and _positive_id(actor.chat_id) and _positive_id(message_id)
            and actor.chat_type == "private" and actor.chat_id == actor.user_id
            and actor.is_bot is False)


ROLE_NAMES = {"admin": "Admin", "karyawan": "Karyawan"}


class Answer(str):
    """A reply, plus an optional notice (chat_id, text) for someone else."""
    notice = None


def _access(tx, user_id):
    """None if the person may not use goods receipt, else (role, name, owner_id).

    The Owner must be enrolled and active; an inactive Owner closes the
    capability for everyone.
    """
    owner = tx.owner()
    if owner is None or owner[1] is not True:
        return None
    if owner[0] == user_id:
        return ("owner", None, owner[0])
    member = tx.active_member(user_id)
    if member is None or member[0] not in ROLE_NAMES:
        return None
    return (member[0], member[1], owner[0])


def operator_reference(telegram_user_id):
    """Stable `operator:<uuid4-shaped>` reference required by migration 0005."""
    digest = hashlib.sha256(b"aios-business-owner:" + str(telegram_user_id).encode()).digest()
    return "operator:" + str(UUID(bytes=digest[:16], version=4))


class GoodsReceipt:
    def __init__(self, transactions):
        self._transactions = transactions

    def handle(self, actor, message_id, text):
        kind = input_kind(text)
        if kind is None:
            return None
        if not _admitted(actor, message_id):
            return "Akses ditolak."
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None:
                return "Akses ditolak."
            if kind == "stock":
                return self._stock(tx.stock())
            if kind == "start":
                return HELP + "\n\n" + TEMPLATE
            if kind == "cancel":
                if message_id > tx.last_message_id(actor.user_id):
                    tx.supersede_pending(actor.user_id)
                return "Draft barang masuk dibatalkan."
            if kind == "form":
                return self._prepare(tx, actor, message_id, text)
            return self._confirm(tx, actor, message_id, text.partition(" ")[2], access)

    def authorized(self, actor, message_id):
        """Access check before slow work such as reading a photo."""
        if not _admitted(actor, message_id):
            return False
        with self._transactions() as tx:
            return _access(tx, actor.user_id) is not None

    def invalidate_edit(self, actor, message_id, quiet=False):
        """Cancel a draft whose form message was edited.

        quiet: the edited text no longer looks like a form; answer only when
        the message is a stored goods draft, else None so others handle it.
        """
        if not _admitted(actor, message_id):
            return None if quiet else "Akses ditolak."
        with self._transactions() as tx:
            if _access(tx, actor.user_id) is None:
                return None if quiet else "Akses ditolak."
            if quiet and tx.by_message(actor.user_id, message_id) is None:
                return None
            if message_id == tx.last_message_id(actor.user_id):
                tx.supersede_pending(actor.user_id)
        return "Edit tidak disimpan. Draft barang masuk terkait dibatalkan; kirim form baru."

    def _prepare(self, tx, actor, message_id, text):
        previous = tx.by_message(actor.user_id, message_id)
        if message_id <= tx.last_message_id(actor.user_id):
            if previous is not None:
                try:
                    same = previous["snapshot"] == parse_form(text)
                except ValueError:
                    same = False
                if same and previous["state"] == "consumed":
                    return self._receipt(tx, previous)
                if same and previous["state"] == "pending" and tx.clock() < previous["expires_at"]:
                    return self._preview(tx, previous)
            return "Draft lama tidak berlaku; kirim form barang masuk baru."
        # A newer message, even an invalid one, replaces the pending draft.
        tx.supersede_pending(actor.user_id)
        try:
            snapshot = parse_form(text)
            if len(json.dumps(snapshot, ensure_ascii=False)) > 3000:
                raise ValueError("preview too large")
        except ValueError:
            return INVALID + TEMPLATE
        for item in snapshot["items"]:
            if tx.material_state(item["name"], item["unit"]) is False:
                return (f"Bahan {json.dumps(item['name'], ensure_ascii=False)} sudah dinonaktifkan "
                        "di daftar stok, jadi stoknya tidak bisa ditambah. Kirim ulang form tanpa bahan itu.")
        now = tx.clock()
        row = dict(token=secrets.token_hex(24), owner_id=actor.user_id, chat_id=actor.chat_id,
                   message_id=message_id, snapshot=snapshot, created_at=now,
                   expires_at=now + timedelta(minutes=10), state="pending", receipt_id=None)
        tx.add_confirmation(row)
        return self._preview(tx, row)

    def _confirm(self, tx, actor, message_id, token, access):
        if not TOKEN.fullmatch(token):
            return "Konfirmasi tidak valid."
        row = tx.by_token(token)
        if row is None:
            return "Konfirmasi tidak valid."
        if (row["owner_id"], row["chat_id"]) != (actor.user_id, actor.chat_id) or message_id <= row["message_id"]:
            return "Akses ditolak."
        if row["state"] == "consumed":
            return self._receipt(tx, row)
        if row["state"] != "pending":
            return "Konfirmasi tidak berlaku; kirim form barang masuk baru."
        if tx.clock() >= row["expires_at"]:
            return "Konfirmasi kedaluwarsa; kirim form barang masuk baru."
        reference = operator_reference(actor.user_id)
        receipt_id = tx.post_receipt(row, reference)
        tx.consume(token, receipt_id)
        row = dict(row, state="consumed", receipt_id=receipt_id)
        answer = Answer(self._receipt(tx, row))
        role, name, owner_id = access
        if role != "owner":
            # Only a new posting is announced; a repeated press is not.
            items = row["snapshot"]["items"]
            answer.notice = (owner_id, (
                f"ℹ️ {name} ({ROLE_NAMES[role]}) mencatat barang masuk.\n"
                f"Supplier: {row['snapshot']['supplier']} — {len(items)} barang.\n"
                f"No. catatan: {str(receipt_id)[:8]}\n"
                "Ketik stok untuk melihat stok."))
        return answer

    @staticmethod
    def _lines(tx, snapshot, mark_new):
        lines = []
        total = 0
        priced = True
        for number, item in enumerate(snapshot["items"], 1):
            text = f"{number}. {json.dumps(item['name'], ensure_ascii=False)} — {quantity_text(item['qty'], item['unit'])}"
            if item["colly"] is not None:
                text += " (" + colly_text(item) + ")"
            amount = line_total(item)
            if amount is None:
                priced = False
            else:
                total += amount
                text += f" × {rupiah(item['price'])} = {rupiah(amount)}"
            if mark_new and tx.material_state(item["name"], item["unit"]) is None:
                text += " [bahan baru]"
            lines.append(text)
        if total:
            lines.append("Total: " + rupiah(total) + ("" if priced else " (sebagian tanpa harga)"))
        return lines

    def _preview(self, tx, row):
        snapshot = row["snapshot"]
        date = snapshot["document_date"]
        header = [
            "Periksa barang masuk:",
            "Supplier: " + json.dumps(snapshot["supplier"], ensure_ascii=False),
            "No. Surat Jalan: " + json.dumps(snapshot["document_number"], ensure_ascii=False),
            "Tanggal: " + ("-" if date is None else "-".join(reversed(date.split("-")))),
        ]
        return "\n".join(
            header + self._lines(tx, snapshot, True)
            + ["Berlaku 10 menit. Setelah Simpan, stok langsung bertambah dan tidak bisa diubah lewat bot.",
               "Kirim: " + CONFIRM_COMMAND + " " + row["token"]]
        )

    @staticmethod
    def _receipt(tx, row):
        items = row["snapshot"]["items"]
        return ("Barang masuk tersimpan dan stok bertambah.\n"
                f"Supplier: {row['snapshot']['supplier']} — {len(items)} barang.\n"
                f"No. catatan: {str(row['receipt_id'])[:8]}\n"
                "Ketik stok untuk melihat stok.")

    @staticmethod
    def _stock(rows):
        if not rows:
            return "Stok masih kosong. Catat barang masuk dulu dengan: catat barang masuk"
        lines = ["Stok bahan:"]
        size = len(lines[0])
        for shown, (name, quantity, unit) in enumerate(rows):
            line = f"- {name}: {quantity_text(quantity, unit)}"
            # Telegram rejects texts over 4096 characters; keep room for the tail.
            if size + 1 + len(line) > STOCK_REPLY_LIMIT:
                lines.append(f"... dan {len(rows) - shown} bahan lain")
                break
            lines.append(line)
            size += 1 + len(line)
        return "\n".join(lines)
