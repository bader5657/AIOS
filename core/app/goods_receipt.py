"""Goods-receipt ("barang masuk") workflow; transactions injected.

One transaction per message; reply only after the transaction commits.
Simpan records the supplier delivery note and posts stock in the same
transaction (Owner decision 2026-12-05). Posted stock is never edited here.

Used by the Owner and by active Admin / Karyawan (docs/business/sistem_peran.md,
tahap 3b). Each person has their own drafts. When an Admin or Karyawan saves,
the Owner gets a notice (Owner decision 2026-12-05).

With the supplier list on (rencana no 4, docs/business/daftar_supplier.md),
Simpan also files the written supplier name: a known spelling counts for its
supplier; a new one is added by the Owner / an Admin, or, when similar names
exist or a Karyawan wrote it, is asked of them with buttons. The delivery
note itself is always saved as written.

Rencana no 6a (Owner decisions 2026-12-06): the preview warns, without
refusing, about a delivery note already recorded (same supplier and number),
a price more than 20% away from the material's last price, and a quantity
far above the material's largest earlier receipt.

With minimums on (rencana F1, docs/business/stok_menipis.md), `stok` starts
with the materials at or below their minimum.

With orders on (rencana 8d, core/app/order_receipts.py) and migration 0021
with its grants applied, the preview shows which PO each sheet goes to and
warns about a sheet without a PO; Simpan stores the matches with the note.
The 🔁 Ganti PO button lets the person pick another PO, or none, per sheet;
a sheet without a price takes its PO line's price (8d lanjutan).
"""
from datetime import timedelta, timezone
from decimal import Decimal
import hashlib
import json
import re
import secrets
from uuid import UUID

from core.app.business_members import Reply, web_only
from core.app.customer_registration import Actor
from core.app import order_receipts
from core.app.goods_receipt_form import (
    HELP, TEMPLATE, colly_text, input_kind, line_total, parse_form, quantity_text, rupiah,
)
from core.app.supplier_match import question_buttons, question_text, similar

TOKEN = re.compile(r"[0-9a-f]{48}")
PICKS = "po_choice"  # snapshot key of the Ganti PO picks: {item index: PO line ref or "none"}
CHOICE_BUTTONS = 40
PRICE_CHANGE = Decimal("0.20")
QUANTITY_FACTOR = 3
WRITTEN_SHOWN = 40  # characters of a written sheet name shown in the preview
PREVIEW_LIMIT = 3900  # Telegram allows 4096 characters; the token line is included.
WIB = timezone(timedelta(hours=7))
CONFIRM_COMMAND = "konfirmasi_barang"
STOCK_REPLY_LIMIT = 3900
LOW_STOCK_BUDGET = 1200
LOW_STOCK_HEADING = "⚠️ Stok menipis (di bawah atau sama dengan batas):"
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
    """A reply, plus messages (Reply) to send after it, in order.

    choose: the preview may offer the Ganti PO button. buttons: rows of
    (label, command) for a list of choices.
    """
    notices = ()
    choose = False
    buttons = ()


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


def low_stock(minimums, material_ids=None):
    """Rows (id, name, unit, stock, minimum) at or below their minimum, optionally only `material_ids`."""
    return [row for row in minimums
            if row[3] <= row[4] and (material_ids is None or str(row[0]) in material_ids)]


def low_stock_lines(rows, budget=LOW_STOCK_BUDGET):
    """'- name: stok X (batas Y)' per row, cut to `budget` characters."""
    lines, size = [], 0
    for shown, (_, name, unit, stock, minimum) in enumerate(rows):
        line = f"- {name}: stok {quantity_text(stock, unit)} (batas {quantity_text(minimum, unit)})"
        if size + 1 + len(line) > budget:
            lines.append(f"... dan {len(rows) - shown} bahan lain")
            break
        lines.append(line)
        size += 1 + len(line)
    return lines


def operator_reference(telegram_user_id):
    """Stable `operator:<uuid4-shaped>` reference required by migration 0005."""
    digest = hashlib.sha256(b"aios-business-owner:" + str(telegram_user_id).encode()).digest()
    return "operator:" + str(UUID(bytes=digest[:16], version=4))


def owner_chat(transactions):
    """The active Owner's Telegram ID for system notices, else None."""
    with transactions() as tx:
        owner = tx.owner()
    return owner[0] if owner is not None and owner[1] is True else None


class GoodsReceipt:
    def __init__(self, transactions, suppliers=False, minimums=False, orders=False):
        self._transactions = transactions
        # Surat jalan ke PO (8d) needs migrations 0019-0021 and their grants first.
        self._orders = orders is True
        self._suppliers = suppliers is True
        # Stok menipis (F1) needs migration 0017 and its grants first.
        self._minimums = minimums is True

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
                return self._stock(tx.stock(), low_stock(tx.minimums()) if self._minimums else ())
            if kind == "start":
                # Cara first, then the form alone in its own message (easy to copy).
                answer = Answer(HELP)
                answer.notices = (Reply(actor.chat_id, TEMPLATE),)
                return answer
            if kind == "cancel":
                if message_id > tx.last_message_id(actor.user_id):
                    tx.supersede_pending(actor.user_id)
                return "Draft barang masuk dibatalkan."
            if kind == "form":
                return self._prepare(tx, actor, message_id, text, access)
            if kind == "choose":
                return self._choose(tx, actor, message_id, *text.split(" ")[1:3])
            if kind == "pick":
                return self._pick(tx, actor, message_id, text.split(" ")[1:], access)
            return self._confirm(tx, actor, message_id, text.partition(" ")[2], access)

    def authorized(self, actor, message_id):
        """Access check before slow work such as reading a photo."""
        if not _admitted(actor, message_id):
            return False
        with self._transactions() as tx:
            return _access(tx, actor.user_id) is not None

    def owner_chat(self):
        """The active Owner's Telegram ID for system notices, else None."""
        return owner_chat(self._transactions)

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

    def _prepare(self, tx, actor, message_id, text, access):
        previous = tx.by_message(actor.user_id, message_id)
        if message_id <= tx.last_message_id(actor.user_id):
            if previous is not None:
                try:
                    stored = {key: value for key, value in previous["snapshot"].items() if key != PICKS}
                    same = stored == self._uniform(tx, parse_form(text))
                except ValueError:
                    same = False
                if same and previous["state"] == "consumed":
                    return self._receipt(tx, previous)
                if same and previous["state"] == "pending" and tx.clock() < previous["expires_at"]:
                    return self._preview(tx, previous, access)
            return "Draft lama tidak berlaku; kirim form barang masuk baru."
        # A newer message, even an invalid one, replaces the pending draft.
        tx.supersede_pending(actor.user_id)
        try:
            snapshot = self._uniform(tx, parse_form(text))
            # What was written is kept for the record, not counted against the size.
            bare = dict(snapshot, items=[{k: v for k, v in item.items() if k != "written"}
                                         for item in snapshot["items"]])
            if len(json.dumps(bare, ensure_ascii=False)) > 3000:
                raise ValueError("preview too large")
        except ValueError as error:
            hint = getattr(error, "hint", None)
            return ("" if hint is None else "Yang perlu dibetulkan: " + hint + ".\n\n") + INVALID + TEMPLATE
        for item in snapshot["items"]:
            if tx.material_state(item["name"], item["unit"]) is False:
                return (f"Bahan {json.dumps(item['name'], ensure_ascii=False)} sudah dinonaktifkan "
                        "di daftar stok, jadi stoknya tidak bisa ditambah. Kirim ulang form tanpa bahan itu.")
        now = tx.clock()
        row = dict(token=secrets.token_hex(24), owner_id=actor.user_id, chat_id=actor.chat_id,
                   message_id=message_id, snapshot=snapshot, created_at=now,
                   expires_at=now + timedelta(minutes=10), state="pending", receipt_id=None)
        tx.add_confirmation(row)
        return self._preview(tx, row, access)

    @staticmethod
    def _uniform(tx, snapshot):
        """Sheets named one way (Owner 2026-12-10): "Sheet E Flute 700x565 ..." is
        stored as the sheet already in stock, else as "SH EF 700x565 ..."."""
        return dict(snapshot, items=order_receipts.uniform_names(snapshot["items"], tx.stock()))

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
        # Matched again now: another note may have been saved since the preview.
        matches = self._matches(tx, row["snapshot"])
        if matches is None:
            receipt_id = tx.post_receipt(row, reference)
        else:
            # A sheet without a price on the note takes its PO's price (8d lanjutan).
            items = order_receipts.priced(row["snapshot"]["items"], matches)
            receipt_id = tx.post_receipt(dict(row, snapshot=dict(row["snapshot"], items=items)), reference, matches)
        tx.consume(token, receipt_id)
        row = dict(row, state="consumed", receipt_id=receipt_id)
        answer = Answer(self._receipt(tx, row))
        role, name, owner_id = access
        notices = []
        if role != "owner":
            # Only a new posting is announced; a repeated press is not.
            items = row["snapshot"]["items"]
            notices.append(Reply(owner_id, (
                f"ℹ️ {name} ({ROLE_NAMES[role]}) mencatat barang masuk.\n"
                f"Supplier: {row['snapshot']['supplier']} — {len(items)} barang.\n"
                f"No. catatan: {str(receipt_id)[:8]}\n"
                "Ketik stok untuk melihat stok.")))
        if self._suppliers:
            notices.extend(self._file_supplier(tx, row["snapshot"]["supplier"], actor, access, reference))
        answer.notices = tuple(notices)
        return answer

    def _file_supplier(self, tx, written, actor, access, reference):
        """Link the written supplier name; questions for whoever must choose."""
        found = tx.supplier_by_name(written)
        if found is not None and found["supplier_id"] is not None:
            return []
        role, name, owner_id = access
        if role != "karyawan":
            candidates = similar(written, tx.suppliers())
            if not candidates:
                tx.register_supplier(written, reference)
                return []
            name_id = tx.pending_name(written)
            return [Reply(actor.chat_id, question_text(written), question_buttons(name_id, candidates))]
        # A Karyawan does not add suppliers: the Owner and every Admin choose.
        name_id = tx.pending_name(written)
        buttons = question_buttons(name_id, similar(written, tx.suppliers()))
        text = question_text(written, f"{name} (Karyawan)")
        # Admins added on the web (W4) have no Telegram to ask.
        return [Reply(chat, text, buttons) for chat in [owner_id] + [admin for admin in tx.active_admins()
                                                                     if not web_only(admin)]]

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
            if "written" in item:
                # Cut in the preview only (the whole text is kept): 20 long written
                # names must still fit one Telegram message.
                text += " [tertulis: " + _shown(item["written"]) + "]"
            lines.append(text)
        if total:
            lines.append("Total: " + rupiah(total) + ("" if priced else " (sebagian tanpa harga)"))
        return lines

    def _supplier_note(self, tx, written, role):
        if not self._suppliers:
            return ""
        found = tx.supplier_by_name(written)
        if found is not None and found["supplier_id"] is not None:
            if found["supplier_name"] == " ".join(written.split()):
                return ""
            return " [terdaftar sebagai " + json.dumps(found["supplier_name"], ensure_ascii=False) + "]"
        if role == "karyawan":
            return " [belum ada di daftar supplier; Owner/Admin akan memilih]"
        if similar(written, tx.suppliers()):
            return " [belum ada di daftar supplier; setelah Simpan Anda diminta memilih]"
        return " [supplier baru, masuk daftar saat Simpan]"

    def _matches(self, tx, snapshot):
        """Per item, the PO line it goes to or None; None when matching is off."""
        if not self._orders or not tx.order_matching_ready():
            return None
        if not any(order_receipts.is_sheet(item) for item in snapshot["items"]):
            return [None] * len(snapshot["items"])
        lines = tx.open_order_lines(order_receipts.TOLERANCE, snapshot["supplier"], self._suppliers)
        return order_receipts.plan(snapshot["items"], lines, snapshot.get(PICKS))

    def _draft(self, tx, actor, message_id, row):
        """None if the pressed draft may be changed, else the reason."""
        if row is None or row["state"] != "pending":
            return "Pratinjau ini tidak berlaku lagi; kirim form barang masuk baru."
        if (row["owner_id"], row["chat_id"]) != (actor.user_id, actor.chat_id) or message_id <= row["message_id"]:
            return "Akses ditolak."
        if tx.clock() >= row["expires_at"]:
            return "Konfirmasi kedaluwarsa; kirim form barang masuk baru."
        if not self._orders or not tx.order_matching_ready():
            return "Pencocokan PO belum aktif."
        return None

    def _choose(self, tx, actor, message_id, token="", start="0"):
        """The PO lines each sheet could go to, one button each, plus Tanpa PO.

        Sheets from item `start` on; when the buttons run out, a last button
        shows the next sheets.
        """
        row = tx.by_token(token) if TOKEN.fullmatch(token) else None
        if row is not None and not (start.isdigit() and int(start) < len(row["snapshot"]["items"])):
            row = None
        problem = self._draft(tx, actor, message_id, row)
        if problem is not None:
            return problem
        snapshot = row["snapshot"]
        lines = tx.open_order_lines(order_receipts.TOLERANCE, snapshot["supplier"], self._suppliers)
        now = order_receipts.plan(snapshot["items"], lines, snapshot.get(PICKS))
        text, buttons = ["Pilih PO untuk tiap lembaran (✅ = yang dipakai sekarang):"], []
        for index, item in enumerate(snapshot["items"]):
            options = order_receipts.candidates(item, lines)
            if index < int(start) or not options:
                continue
            if buttons and len(buttons) + min(len(options), CHOICE_BUTTONS - 2) + 1 > CHOICE_BUTTONS - 1:
                buttons.append((f"➡️ Lembaran berikutnya ({index + 1} dst.)", f"ganti_po {token} {index}"))
                break
            text.append(f"{index + 1}. {json.dumps(item['name'], ensure_ascii=False)} — "
                        f"{quantity_text(item['qty'], item['unit'])}")
            if len(options) > CHOICE_BUTTONS - 2:
                text.append(f"   ({len(options) - CHOICE_BUTTONS + 2} PO terbaru tidak muat di tombol)")
            current = None if now[index] is None else order_receipts.line_ref(now[index])
            for line in options[:CHOICE_BUTTONS - 2]:
                ref = order_receipts.line_ref(line)
                mark = "✅ " if ref == current else ""
                buttons.append(((mark + order_receipts.choice_label(index + 1, line))[:60],
                                f"pilih_po {index} {ref}"))
            buttons.append((("✅ " if current is None else "") + f"{index + 1}. Tanpa PO",
                            f"pilih_po {index} {order_receipts.NONE}"))
        if not buttons:
            return "Tidak ada PO lain untuk lembaran di surat jalan ini."
        answer = Answer("\n".join(text + ["Setelah memilih, pratinjau baru dikirim."]))
        answer.buttons = tuple(((label, command),) for label, command in buttons)
        return answer

    def _pick(self, tx, actor, message_id, words, access):
        """Store a sheet's PO pick on the person's pending draft and preview it again."""
        row = tx.pending_confirmation(actor.user_id)
        problem = self._draft(tx, actor, message_id, row)
        if problem is not None:
            return problem
        snapshot = row["snapshot"]
        if len(words) != 2 or not words[0].isdigit() or not 0 <= int(words[0]) < len(snapshot["items"]):
            return "Pilihan PO tidak valid."
        index, ref = int(words[0]), words[1]
        lines = tx.open_order_lines(order_receipts.TOLERANCE, snapshot["supplier"], self._suppliers)
        refs = {order_receipts.line_ref(line) for line in order_receipts.candidates(snapshot["items"][index], lines)}
        if ref != order_receipts.NONE and ref not in refs:
            return "PO itu tidak bisa dipilih lagi; tekan Ganti PO di pratinjau untuk melihat pilihan terbaru."
        snapshot = dict(snapshot, **{PICKS: dict(snapshot.get(PICKS) or {}, **{str(index): ref})})
        tx.set_snapshot(row["token"], snapshot)
        return self._preview(tx, dict(row, snapshot=snapshot), access)

    def _preview(self, tx, row, access):
        snapshot = row["snapshot"]
        matches = self._matches(tx, snapshot)
        date = snapshot["document_date"]
        header = [
            "Periksa barang masuk:",
            "Supplier: " + json.dumps(snapshot["supplier"], ensure_ascii=False)
            + self._supplier_note(tx, snapshot["supplier"], access[0]),
            "No. Surat Jalan: " + ("-" if snapshot["document_number"] is None
                                   else json.dumps(snapshot["document_number"], ensure_ascii=False)),
            "Tanggal: " + ("-" if date is None else "-".join(reversed(date.split("-")))),
        ]
        body = header + self._lines(tx, snapshot, True)
        notes = self._warnings(tx, snapshot)
        if matches is not None:
            notes += order_receipts.warnings(snapshot["items"], matches)
        tail = ["Berlaku 10 menit. Setelah Simpan, stok langsung bertambah dan tidak bisa diubah lewat bot.",
               "Kirim: " + CONFIRM_COMMAND + " " + row["token"]]
        room = PREVIEW_LIMIT - len("\n".join(body + tail)) - 1
        choose = False
        if matches is not None:
            # The PO block gets at most two thirds of the room; warnings the rest.
            block = _cut(order_receipts.preview_lines(snapshot["items"], matches), room * 2 // 3)
            body += block
            room -= len("\n".join(block)) + (1 if block else 0)
            choose = any(line is not None for line in matches) or bool(snapshot.get(PICKS))
        answer = Answer("\n".join(body + _fit(notes, room) + tail))
        answer.choose = choose
        return answer

    def _warnings(self, tx, snapshot):
        """Things worth a second look; Simpan still saves (Owner decision 2026-12-06)."""
        warnings = []
        if snapshot["document_number"] is not None:
            # Any supplier: a photo may read the same supplier's name differently.
            for document_date, received_at, written, same in tx.same_document(
                    snapshot["supplier"], snapshot["document_number"], self._suppliers)[:3]:
                day = (document_date or received_at.astimezone(WIB).date()).strftime('%d-%m-%Y')
                source = "dari supplier ini" if same else "dari " + json.dumps(written, ensure_ascii=False)
                warnings.append(f"⚠️ Surat jalan ganda? No. {snapshot['document_number']} {source} "
                                f"sudah tercatat (tanggal {day}).")
        totals = {}  # one material on several lines counts as one receipt quantity
        for item in snapshot["items"]:
            key = (" ".join(item["name"].split()).casefold(), item["unit"])
            totals[key] = totals.get(key, Decimal(0)) + Decimal(item["qty"])
        compared = set()
        for item in snapshot["items"]:
            name = json.dumps(item["name"], ensure_ascii=False)
            key = (" ".join(item["name"].split()).casefold(), item["unit"])
            last_price, largest = tx.material_history(item["name"], item["unit"])
            if item["price"] is not None and last_price:
                price = Decimal(item["price"])
                change = (price - last_price) / last_price
                if abs(change) > PRICE_CHANGE:
                    word = "naik" if change > 0 else "turun"
                    warnings.append(f"⚠️ {name}: harga {rupiah(price)}, terakhir {rupiah(last_price)} "
                                    f"({word} {abs(change) * 100:.0f}%).")
            if largest and key not in compared and totals[key] > QUANTITY_FACTOR * largest:
                compared.add(key)
                warnings.append(f"⚠️ {name}: {quantity_text(totals[key], item['unit'])}, paling banyak "
                                f"sebelumnya {quantity_text(largest, item['unit'])}.")
        warnings.extend(_lookalikes(tx, snapshot["items"]))
        return warnings

    @staticmethod
    def _receipt(tx, row):
        items = row["snapshot"]["items"]
        return ("Barang masuk tersimpan dan stok bertambah.\n"
                f"Supplier: {row['snapshot']['supplier']} — {len(items)} barang.\n"
                f"No. catatan: {str(row['receipt_id'])[:8]}\n"
                "Ketik stok untuk melihat stok.")

    @staticmethod
    def _stock(rows, low=()):
        if not rows:
            return "Stok masih kosong. Catat barang masuk dulu dengan: catat barang masuk"
        lines = [LOW_STOCK_HEADING, *low_stock_lines(low), ""] if low else []
        lines.append("Stok bahan:")
        size = sum(len(line) + 1 for line in lines)
        for shown, (name, quantity, unit) in enumerate(rows):
            line = f"- {name}: {quantity_text(quantity, unit)}"
            # Telegram rejects texts over 4096 characters; keep room for the tail.
            if size + 1 + len(line) > STOCK_REPLY_LIMIT:
                lines.append(f"... dan {len(rows) - shown} bahan lain")
                break
            lines.append(line)
            size += 1 + len(line)
        return "\n".join(lines)


def _shown(written):
    """The written name quoted, at most WRITTEN_SHOWN characters inside the quotes once escaped."""
    shown = json.dumps(written, ensure_ascii=False)
    while len(shown) > WRITTEN_SHOWN + 2:
        written = written[:-2 if written.endswith("…") else -1].rstrip("…") + "…"
        shown = json.dumps(written, ensure_ascii=False)
    return shown


_SHEET_SIZE = re.compile(r"(?<![0-9])([0-9]{2,5})x([0-9]{2,5})(?![0-9])")


def _plain(name):
    return " ".join(name.split()).casefold()


def _lookalikes(tx, items):
    """A new material that looks like a known one: size written the other way round,
    or the same size with another grammage (Owner request 2026-12-09)."""
    warnings, known = [], None
    for item in items:
        size = _SHEET_SIZE.search(_plain(item["name"]))
        if size is None or tx.material_state(item["name"], item["unit"]) is not None:
            continue
        if known is None:
            known = tx.stock()
        pair = sorted(size.groups())
        swapped = _plain(item["name"])
        swapped = swapped[:size.start()] + f"{size[2]}x{size[1]}" + swapped[size.end():]
        similar = []
        for other, _, unit in known:
            match = _SHEET_SIZE.search(_plain(other))
            if unit == item["unit"] and match is not None and sorted(match.groups()) == pair:
                similar.append(other)
        if not similar:
            continue
        name = json.dumps(item["name"], ensure_ascii=False)
        flipped = next((other for other in similar if _plain(other) == swapped), None)
        if flipped is not None:
            warnings.append(f"⚠️ {name} bahan baru, tetapi ukurannya terbalik dari "
                            f"{json.dumps(flipped, ensure_ascii=False)}. Kalau barangnya sama, tulis "
                            "seperti yang sudah ada supaya stoknya jadi satu.")
        else:
            shown = ", ".join(json.dumps(other, ensure_ascii=False) for other in similar[:2])
            warnings.append(f"⚠️ {name} bahan baru; ukuran ini sudah ada sebagai {shown}. "
                            "Periksa gramaturnya.")
    return warnings


def _cut(lines, room):
    """The first lines that fit in `room` characters, with a count of the rest."""
    kept = []
    for shown, line in enumerate(lines):
        more = f"... dan {len(lines) - shown} lainnya"
        rest = len(more) + 1 if shown < len(lines) - 1 else 0
        if len("\n".join(kept + [line])) + rest > room:
            return kept + [more] if len(kept) > 2 else []
        kept.append(line)
    return kept


def _fit(warnings, room):
    """The warnings with their heading, cut to `room` characters."""
    if not warnings:
        return []
    lines = ["Perhatian, periksa lagi (kalau memang benar, tetap tekan Simpan):"]
    size = len(lines[0])
    for shown, warning in enumerate(warnings):
        more = f"... dan {len(warnings) - shown} catatan lain"
        need = len(warning) + 1 + (len(more) + 1 if shown < len(warnings) - 1 else 0)
        if size + need > room:
            lines.append(more)
            break
        lines.append(warning)
        size += len(warning) + 1
    return lines if len("\n".join(lines)) <= room else []
