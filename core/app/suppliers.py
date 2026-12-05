"""Daftar supplier (rencana no 4, docs/business/daftar_supplier.md).

`supplier` shows every supplier with its number of delivery notes, and the
written names that are not on the list yet. The Owner and Admins choose for
each such name: a new supplier, or the same as an existing one (Owner
decision 2026-12-05: only the Owner and Admins add suppliers). A Karyawan
may look at the list.

Uses the goods-receipt transactions (same role, same lock); one transaction
per request, replies sent after it commits.
"""
import re

from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import _access, operator_reference
from core.app.supplier_match import question_buttons, question_text, similar

COMMANDS = {"supplier", "daftar supplier"}
CALLBACK = re.compile(r"sp:(baru|sama):([1-9][0-9]{0,17})(?::([1-9][0-9]{0,17}))?")
LIST_REPLY_LIMIT = 3900
QUESTION_LIMIT = 10
DECIDERS = {"owner", "admin"}


def command_kind(text):
    if type(text) is not str:
        return None
    return "list" if " ".join(text.split()).casefold() in COMMANDS else None


class Suppliers:
    def __init__(self, transactions):
        self._transactions = transactions

    def handle(self, actor, text):
        """Replies for `supplier`; None for any other text."""
        if command_kind(text) is None:
            return None
        if not _private(actor):
            chat = getattr(actor, "chat_id", None)
            return [Reply(chat, DENIED)] if type(chat) is int else []
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None:
                return [Reply(actor.chat_id, DENIED)]
            return self._list(tx, actor.chat_id, access[0] in DECIDERS)

    def decide(self, actor, data):
        """Replies for a supplier button; None if the data is not ours."""
        match = CALLBACK.fullmatch(data) if type(data) is str else None
        if match is None or (match.group(1) == "sama") != (match.group(3) is not None):
            return None
        action, name_id = match.group(1), int(match.group(2))
        supplier_id = None if match.group(3) is None else int(match.group(3))
        if not _private(actor):
            return [Reply(actor.chat_id, DENIED)] if type(getattr(actor, "chat_id", None)) is int else []
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None or access[0] not in DECIDERS:
                return [Reply(actor.chat_id, DENIED)]
            row = tx.supplier_name(name_id)
            if row is None:
                return [Reply(actor.chat_id, "Nama supplier tidak ditemukan. Ketik supplier untuk melihat daftar.")]
            written = row["sample_name"]
            if row["supplier_id"] is not None:
                return [Reply(actor.chat_id, f"{written} sudah tercatat sebagai supplier "
                                             f"{row['supplier_name']}. Tidak ada yang diubah.")]
            reference = operator_reference(actor.user_id)
            if action == "baru":
                tx.register_supplier(written, reference)
                return [Reply(actor.chat_id, f"{written} ditambahkan ke daftar supplier.")]
            target = tx.supplier(supplier_id)
            if target is None:
                return [Reply(actor.chat_id, "Supplier tidak ditemukan. Ketik supplier untuk melihat daftar.")]
            tx.link_name(name_id, supplier_id, reference)
            return [Reply(actor.chat_id, f"{written} dicatat sebagai supplier {target}.")]

    @staticmethod
    def _list(tx, chat_id, decides):
        counts = tx.supplier_counts()
        pending = tx.pending_names()
        if not counts and not pending:
            return [Reply(chat_id, "Daftar supplier masih kosong. Supplier masuk daftar saat "
                                   "barang masuk disimpan.")]
        lines = [f"Daftar supplier ({len(counts)}):"]
        size = len(lines[0])
        for shown, (name, receipts) in enumerate(counts):
            line = f"- {name} — {receipts} surat jalan"
            if size + 1 + len(line) > LIST_REPLY_LIMIT:
                lines.append(f"... dan {len(counts) - shown} supplier lain")
                break
            lines.append(line)
            size += 1 + len(line)
        if pending:
            lines.append(f"\nBelum ada di daftar: {len(pending)} nama."
                         + (" Pilih di pesan berikut." if decides else " Owner/Admin akan memilih."))
        replies = [Reply(chat_id, "\n".join(lines))]
        if decides:
            suppliers = tx.suppliers()
            for name_id, written, receipts in pending[:QUESTION_LIMIT]:
                text = question_text(written) + f"\n({receipts} surat jalan)"
                replies.append(Reply(chat_id, text, question_buttons(name_id, similar(written, suppliers))))
            if len(pending) > QUESTION_LIMIT:
                replies.append(Reply(chat_id, f"... dan {len(pending) - QUESTION_LIMIT} nama lain. "
                                              "Pilih yang di atas dulu, lalu ketik supplier lagi."))
        return replies
