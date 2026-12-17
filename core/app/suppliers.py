"""Daftar supplier (rencana no 4, docs/business/daftar_supplier.md).

`supplier` shows every supplier with its number of delivery notes, and the
written names that are not on the list yet. The Owner and Admins choose for
each such name: a new supplier, or the same as an existing one (Owner
decision 2026-12-05: only the Owner and Admins add suppliers). A Karyawan
may look at the list.

Tahap 4b: the Owner and Admins rename a supplier (`ganti nama supplier A
menjadi B`) and merge two suppliers that are the same (`gabung supplier A ke
B`, or the button offered for similar names). Delivery notes are never
rewritten; a merge moves every spelling, and both are kept as events. When
an Admin does either, the Owner is told.

Uses the goods-receipt transactions (same role, same lock); one transaction
per request, replies sent after it commits.
"""
import re

from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import ROLE_NAMES, _access, operator_reference
from core.app.supplier_match import question_buttons, question_text, similar

COMMANDS = {"supplier", "daftar supplier"}
# Bare commands of the 🏢 Supplier menu (rencana M1b-3): pick a supplier from buttons.
PICKERS = {"ubah supplier": "ubah", "hapus supplier": "pilih", "gabung supplier": "pilih"}
PICK_TEXT = {"ubah": "Pilih supplier yang mau diganti namanya.",
             "pilih": ("Pilih supplier yang mau dihapus. Surat jalannya tidak ikut hilang: supplier digabung ke "
                       "supplier lain yang benar, lalu namanya tidak tampil lagi di daftar.")}
RENAME = re.compile(r"ganti nama supplier (.+?) menjadi (.+)", re.IGNORECASE)
MERGE = re.compile(r"gabung supplier (.+)", re.IGNORECASE)
CALLBACK = re.compile(r"sp:(baru|sama|gabung|ubah|pilih):([1-9][0-9]{0,17})(?::([1-9][0-9]{0,17}))?")
SINGLE = {"baru", "ubah", "pilih"}  # actions on one number; the others take two
# The bot's own question; a reply to it carries the new name (stateless).
RENAME_PROMPT = "Ketik nama baru untuk supplier {name} (no. {supplier_id}), lalu kirim sebagai balasan pesan ini."
# The whole message must be the prompt: a supplier name quoted in another
# bot message (a notice, the list) can never pass for one. Greedy, so the id
# is the one the bot's own sentence ends with.
RENAME_PROMPT_ID = re.compile(r"Ketik nama baru untuk supplier .+ \(no\. ([1-9][0-9]{0,17})\), "
                              r"lalu kirim sebagai balasan pesan ini\.")
BUTTON_ROWS = 30
LIST_REPLY_LIMIT = 3900
QUESTION_LIMIT = 10
MERGE_SUGGESTION_LIMIT = 5
NAME_LIMIT = 128
DECIDERS = {"owner", "admin"}
HOW_TO = ("Ganti nama atau gabung: pakai tombol di pesan berikut. Bisa juga diketik:\n"
          "- ganti nama supplier NAMA LAMA menjadi NAMA BARU\n"
          "- gabung supplier NAMA ke NAMA YANG DIPAKAI")
NOT_FOUND = "Supplier tidak ditemukan (mungkin sudah digabung). Ketik supplier untuk melihat daftar."


def _text(text):
    return " ".join(text.split()) if type(text) is str else None


def command_kind(text):
    text = _text(text)
    if text is None:
        return None
    if text.casefold() in COMMANDS:
        return "list"
    if text.casefold() in PICKERS:
        return "pick"
    if RENAME.fullmatch(text):
        return "rename"
    if MERGE.fullmatch(text):
        return "merge"
    return None


def _label(name, limit=22):
    return name if len(name) <= limit else name[:limit - 1] + "…"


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
        kind = command_kind(text)
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None:
                return [Reply(actor.chat_id, DENIED)]
            if kind == "list":
                return self._list(tx, actor.chat_id, access[0] in DECIDERS)
            if access[0] not in DECIDERS:
                return [Reply(actor.chat_id, "Hanya Owner dan Admin yang bisa mengganti nama atau "
                                             "menggabungkan supplier.")]
            if kind == "pick":
                return self._pick(tx, actor, PICKERS[_text(text).casefold()])
            if kind == "rename":
                old, new = RENAME.fullmatch(_text(text)).groups()
                return self._rename(tx, actor, access, old, new)
            return self._merge_text(tx, actor, access, MERGE.fullmatch(_text(text)).group(1))

    def decide(self, actor, data):
        """Replies for a supplier button; None if the data is not ours."""
        match = CALLBACK.fullmatch(data) if type(data) is str else None
        if match is None or (match.group(1) in SINGLE) != (match.group(3) is None):
            return None
        action, name_id = match.group(1), int(match.group(2))
        supplier_id = None if match.group(3) is None else int(match.group(3))
        if not _private(actor):
            return [Reply(actor.chat_id, DENIED)] if type(getattr(actor, "chat_id", None)) is int else []
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None or access[0] not in DECIDERS:
                return [Reply(actor.chat_id, DENIED)]
            if action == "gabung":
                return self._merge(tx, actor, access, name_id, supplier_id)
            if action == "ubah":
                current = tx.supplier(name_id)
                if current is None:
                    return [Reply(actor.chat_id, NOT_FOUND)]
                return [Reply(actor.chat_id, RENAME_PROMPT.format(name=current, supplier_id=name_id),
                              force_reply=True)]
            if action == "pilih":
                return self._merge_choices(tx, actor, name_id)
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
    def _told(actor, access, replies, text):
        """The Owner is told what an Admin changed."""
        role, name, owner_id = access
        if role != "owner":
            replies.append(Reply(owner_id, f"ℹ️ {name} ({ROLE_NAMES[role]}) {text}"))
        return replies

    def rename_reply(self, actor, prompt, text):
        """The new name sent as a reply to the bot's rename question; None if not one."""
        found = RENAME_PROMPT_ID.fullmatch(prompt) if type(prompt) is str else None
        if found is None or type(text) is not str or not text.strip():
            return None
        supplier_id = int(found.group(1))
        if not _private(actor):
            return [Reply(actor.chat_id, DENIED)] if type(getattr(actor, "chat_id", None)) is int else []
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None or access[0] not in DECIDERS:
                return [Reply(actor.chat_id, DENIED)]
            current = tx.supplier(supplier_id)
            if current is None:
                return [Reply(actor.chat_id, NOT_FOUND)]
            return self._renamed(tx, actor, access, (supplier_id, current), text)

    @staticmethod
    def _pick(tx, actor, action):
        suppliers = tx.suppliers()
        if not suppliers:
            return [Reply(actor.chat_id, "Daftar supplier masih kosong. Supplier masuk daftar saat "
                                         "barang masuk disimpan.")]
        if action == "pilih" and len(suppliers) < 2:
            return [Reply(actor.chat_id, "Baru ada satu supplier, jadi belum ada yang bisa dihapus (digabung).")]
        text = PICK_TEXT[action]
        if len(suppliers) > BUTTON_ROWS:
            text += f" (Hanya {BUTTON_ROWS} yang ditampilkan; yang lain lewat daftar: ketik supplier.)"
        rows = tuple(((_label(name, 40), f"sp:{action}:{supplier_id}"),)
                     for supplier_id, name in suppliers[:BUTTON_ROWS])
        return [Reply(actor.chat_id, text, rows)]

    def _merge_choices(self, tx, actor, source_id):
        source = tx.supplier(source_id)
        if source is None:
            return [Reply(actor.chat_id, NOT_FOUND)]
        others = [(other_id, name) for other_id, name in tx.suppliers() if other_id != source_id]
        if not others:
            return [Reply(actor.chat_id, "Belum ada supplier lain untuk digabung.")]
        rows = tuple((("→ " + _label(name, 40), f"sp:gabung:{source_id}:{other_id}"),)
                     for other_id, name in others[:BUTTON_ROWS])
        text = (f"Gabungkan supplier {source} ke supplier mana? Semua surat jalannya akan dihitung "
                "untuk supplier yang dipilih.")
        if len(others) > BUTTON_ROWS:
            text += f" (Hanya {BUTTON_ROWS} yang ditampilkan; untuk yang lain ketik: gabung supplier … ke …)"
        return [Reply(actor.chat_id, text, rows)]

    def _rename(self, tx, actor, access, old, new):
        found = tx.find_supplier(old)
        if found is None:
            return [Reply(actor.chat_id, f"Supplier {old} tidak ada di daftar. Ketik supplier untuk melihat daftar.")]
        return self._renamed(tx, actor, access, found, new)

    def _renamed(self, tx, actor, access, found, new):
        supplier_id, current = found
        new = " ".join(new.split())
        if len(new) > NAME_LIMIT or "\x00" in new:
            return [Reply(actor.chat_id, f"Nama supplier paling panjang {NAME_LIMIT} huruf.")]
        if new == current:
            return [Reply(actor.chat_id, f"Supplier {current} sudah bernama itu. Tidak ada yang diubah.")]
        taken = tx.find_supplier(new)
        if taken is not None and taken[0] != supplier_id:
            return [Reply(actor.chat_id, f"Nama {new} sudah dipakai supplier {taken[1]}. Kalau keduanya "
                                         f"supplier yang sama, kirim: gabung supplier {current} ke {taken[1]}")]
        renamed = tx.rename_supplier(supplier_id, new, operator_reference(actor.user_id))
        return self._told(actor, access, [Reply(actor.chat_id, f"Supplier {current} sekarang bernama {renamed}.")],
                          f"mengganti nama supplier {current} menjadi {renamed}.")

    def _merge_text(self, tx, actor, access, rest):
        # A name may itself contain " ke "; use the split where both are
        # suppliers, and ask again if more than one split works.
        words = rest.split(" ")
        pairs = set()
        for cut in range(1, len(words) - 1):
            if words[cut].casefold() != "ke":
                continue
            source = tx.find_supplier(" ".join(words[:cut]))
            target = tx.find_supplier(" ".join(words[cut + 1:]))
            if source is not None and target is not None:
                pairs.add((source[0], target[0]))
        if len(pairs) == 1:
            return self._merge(tx, actor, access, *pairs.pop())
        if pairs:
            return [Reply(actor.chat_id, "Perintah ini bisa dibaca lebih dari satu cara karena ada nama "
                                         "supplier yang memuat kata \"ke\". Tidak ada yang diubah. Ganti "
                                         "dulu nama salah satu supplier, atau pakai tombol di daftar supplier.")]
        return [Reply(actor.chat_id, "Kedua supplier harus ada di daftar. Contoh: gabung supplier "
                                     "Maju-Jaya ke PT Maju Jaya. Ketik supplier untuk melihat daftar.")]

    def _merge(self, tx, actor, access, source_id, target_id):
        source, target = tx.supplier(source_id), tx.supplier(target_id)
        if source is None or target is None:
            return [Reply(actor.chat_id, NOT_FOUND)]
        if source_id == target_id:
            return [Reply(actor.chat_id, f"Itu supplier yang sama ({target}). Tidak ada yang diubah.")]
        tx.merge_suppliers(source_id, target_id, operator_reference(actor.user_id))
        return self._told(actor, access, [Reply(actor.chat_id, f"Supplier {source} digabung ke {target}. "
                                                               f"Semua surat jalannya sekarang dihitung untuk {target}.")],
                          f"menggabungkan supplier {source} ke {target}.")

    @staticmethod
    def _list(tx, chat_id, decides):
        counts = tx.supplier_counts()
        pending = tx.pending_names()
        if not counts and not pending:
            return [Reply(chat_id, "Daftar supplier masih kosong. Supplier masuk daftar saat "
                                   "barang masuk disimpan.")]
        lines = [f"Daftar supplier ({len(counts)}):"]
        size = len(lines[0])
        for shown, (_, name, receipts) in enumerate(counts):
            line = f"- {name} — {receipts} surat jalan"
            if size + 1 + len(line) > LIST_REPLY_LIMIT:
                lines.append(f"... dan {len(counts) - shown} supplier lain")
                break
            lines.append(line)
            size += 1 + len(line)
        if pending:
            lines.append(f"\nBelum ada di daftar: {len(pending)} nama."
                         + (" Pilih di pesan berikut." if decides else " Owner/Admin akan memilih."))
        if decides and counts:
            lines.append("\n" + HOW_TO)
        replies = [Reply(chat_id, "\n".join(lines))]
        if decides:
            suppliers = tx.suppliers()
            for name_id, written, receipts in pending[:QUESTION_LIMIT]:
                text = question_text(written) + f"\n({receipts} surat jalan)"
                replies.append(Reply(chat_id, text, question_buttons(name_id, similar(written, suppliers))))
            if len(pending) > QUESTION_LIMIT:
                replies.append(Reply(chat_id, f"... dan {len(pending) - QUESTION_LIMIT} nama lain. "
                                              "Pilih yang di atas dulu, lalu ketik supplier lagi."))
            if counts:
                rows = tuple((("✏️ " + _label(name, 30), f"sp:ubah:{supplier_id}"),
                              ("🔗 Gabung", f"sp:pilih:{supplier_id}"))
                             for supplier_id, name, _ in counts[:BUTTON_ROWS])
                replies.insert(1, Reply(chat_id, "Atur supplier: ✏️ ganti nama, 🔗 gabung ke supplier lain.", rows))
            replies.extend(Suppliers._merge_suggestions(chat_id, counts))
        return replies

    @staticmethod
    def _merge_suggestions(chat_id, counts):
        """Suppliers on the list that look alike; the Owner / Admin picks the name to keep."""
        receipts = {supplier_id: number for supplier_id, _, number in counts}
        names = [(supplier_id, name) for supplier_id, name, _ in counts]
        seen, replies = set(), []
        for supplier_id, name in names:
            others = [(other_id, other) for other_id, other in names if other_id != supplier_id]
            for other_id, other in similar(name, others):
                pair = frozenset((supplier_id, other_id))
                if pair in seen:
                    continue
                seen.add(pair)
                if len(replies) == MERGE_SUGGESTION_LIMIT:
                    return replies
                replies.append(Reply(chat_id, (
                    f"Supplier {name} ({receipts[supplier_id]} surat jalan) dan {other} "
                    f"({receipts[other_id]} surat jalan) mirip. Kalau supplier yang sama, pilih nama "
                    "yang dipakai. Kalau berbeda, abaikan pesan ini."), (
                    ("🔗 " + _label(name), f"sp:gabung:{other_id}:{supplier_id}"),
                    ("🔗 " + _label(other), f"sp:gabung:{supplier_id}:{other_id}"))))
        return replies
