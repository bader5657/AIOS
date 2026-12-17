"""Riwayat, ubah dan hapus catatan produksi / beli jadi (rencana M1b, docs/business/menu_tombol.md).

Owner 2026-12-17: "Semua menu beri input update delete". The 🏭 Produksi and
🛍️ Beli jadi menus run these commands:

- `riwayat produksi` / `riwayat beli jadi`: the newest records still standing.
- `hapus produksi` / `hapus beli jadi`: pick a record, see what happens to the
  stock, then Ya. The record is kept; a cancellation takes its quantity back
  (migration 0033), as koreksi barang masuk does for delivery notes.
- `ubah produksi` / `ubah beli jadi`: the same cancellation, then the usual
  form to record the right numbers again.

A record whose quantity is no longer in stock (already sold, or counted
lower) is not cancelled: the stock is set right with update stok. The Owner
and Admins cancel; the Owner is told when an Admin does. Anyone who may record
production may read the history.

Uses the goods-receipt transactions (same role, same lock); one transaction
per request, replies sent after it commits.
"""
from datetime import timedelta, timezone
import re
from uuid import UUID

from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import ROLE_NAMES, _access, operator_reference
from core.app.goods_receipt_form import rupiah
from core.app.product_stock import NOT_READY, TITLES, ProductStock, _kodi, pieces_text
from core.app.product_units import units_text

KINDS = {"produksi": "PRODUCTION", "beli jadi": "PURCHASE"}
COMMAND = re.compile(r"(riwayat|hapus|ubah) (produksi|beli jadi)")
PICK = re.compile(r"sr:([hu]):([0-9a-f]{32})")
CONFIRM = re.compile(r"src:([hu]):([0-9a-f]{32})")
KEEP = "srn"
HISTORY_LIMIT = 15
LIST_LIMIT = 10
DECIDERS = {"owner", "admin"}
WIB = timezone(timedelta(hours=7))
CANCEL_NOT_READY = "Hapus dan ubah catatan belum dipasang di server (migrasi 0033)."
ONLY_DECIDERS = "Hanya Owner dan Admin yang bisa mengubah atau menghapus catatan {title}."
NOT_FOUND = "Catatan tidak ditemukan. Buka lagi dari menu."
ALREADY = "Catatan ini sudah dihapus sebelumnya; tidak ada yang berubah."
SHORT = ("Stok {name} sekarang {stock}, kurang dari jumlah catatan ini (mungkin sudah terjual atau sudah "
         "dihitung ulang). Catatan tidak dihapus; betulkan stoknya dengan update stok.")
ACTION_TEXT = {"h": "hapus", "u": "ubah"}


def _text(text):
    return " ".join(text.split()).casefold() if type(text) is str else None


def command_kind(text):
    """(action, kind) for riwayat / hapus / ubah produksi or beli jadi, else None."""
    match = COMMAND.fullmatch(_text(text) or "")
    return None if match is None else (match.group(1), KINDS[match.group(2)])


def _day(value):
    return value.astimezone(WIB).strftime("%d-%m-%Y")


def _amount(row, kodi):
    movement_id, kind, product_id, name, quantity, price, unit, size, occurred_at, bundle, cancelled = row
    text = pieces_text(quantity, bundle, product_id in kodi)
    if price is not None:
        per = units_text(1, unit, size).removeprefix("1 ") if unit not in (None, "pcs") else "pcs"
        text += f" · harga {rupiah(price)}/{per}"
    return text


def _label(row, kodi):
    return f"{_day(row[8])} · {row[3]} · +{_amount(row, kodi)}"


class StockRecords:
    def __init__(self, transactions):
        self._transactions = transactions

    def handle(self, actor, text):
        """Replies for riwayat / hapus / ubah produksi or beli jadi; None for any other text."""
        command = command_kind(text)
        if command is None:
            return None
        if not _private(actor):
            chat = getattr(actor, "chat_id", None)
            return [Reply(chat, DENIED)] if type(chat) is int else []
        action, kind = command
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None:
                return [Reply(actor.chat_id, DENIED)]
            if not tx.product_stock_ready():
                return [Reply(actor.chat_id, NOT_READY)]
            if action == "riwayat":
                return [Reply(actor.chat_id, self._history(tx, kind))]
            if access[0] not in DECIDERS:
                return [Reply(actor.chat_id, ONLY_DECIDERS.format(title=TITLES[kind].lower()))]
            if not tx.stock_cancel_ready():
                return [Reply(actor.chat_id, CANCEL_NOT_READY)]
            return self._pick(tx, actor, kind, "h" if action == "hapus" else "u")

    def press(self, actor, data):
        """Replies for a stock-record button; None if the data is not ours."""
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
                return [Reply(actor.chat_id, "Tidak ada yang dihapus.")]
            if not tx.product_stock_ready() or not tx.stock_cancel_ready():
                return [Reply(actor.chat_id, CANCEL_NOT_READY)]
            mode, hex_id = (pick or confirm).groups()
            row = tx.stock_record(UUID(hex_id))
            if row is None or row[1] not in TITLES:
                return [Reply(actor.chat_id, NOT_FOUND)]
            if pick is not None:
                return self._preview(tx, actor, row, mode)
            return self._cancel(tx, actor, access, row, mode)

    @staticmethod
    def _history(tx, kind):
        rows = tx.stock_records(kind, HISTORY_LIMIT)
        title = TITLES[kind]
        if not rows:
            return f"Belum ada catatan {title.lower()}."
        kodi = _kodi(tx)
        lines = [f"Riwayat {title.lower()} ({len(rows)} terbaru):"] + ["- " + _label(row, kodi) for row in rows]
        lines.append(f"Salah catat: menu {title} → ✏️ Ubah atau 🗑️ Hapus.")
        return "\n".join(lines)

    @staticmethod
    def _pick(tx, actor, kind, mode):
        rows = tx.stock_records(kind, LIST_LIMIT)
        title = TITLES[kind].lower()
        if not rows:
            return [Reply(actor.chat_id, f"Belum ada catatan {title} yang bisa di{ACTION_TEXT[mode]}.")]
        kodi = _kodi(tx)
        text = (f"Pilih catatan {title} yang mau di{ACTION_TEXT[mode]} (terbaru di atas)."
                + (" Setelah dibatalkan, bot mengirim form untuk mencatat yang benar." if mode == "u" else ""))
        buttons = tuple(((_label(row, kodi)[:60], f"sr:{mode}:{row[0].hex}"),) for row in rows)
        return [Reply(actor.chat_id, text, buttons)]

    @staticmethod
    def _preview(tx, actor, row, mode):
        if row[10]:
            return [Reply(actor.chat_id, ALREADY)]
        kind, name, quantity, bundle = row[1], row[3], row[4], row[9]
        stock = next((r[3] for r in tx.product_stock() if r[0] == row[2]), None)
        kodi = _kodi(tx)
        shown = lambda pieces: pieces_text(pieces, bundle, row[2] in kodi)
        if stock is None or stock < quantity:
            return [Reply(actor.chat_id, SHORT.format(name=name, stock=shown(stock or 0)))]
        title = TITLES[kind].lower()
        head = (f"Hapus catatan {title} ini?" if mode == "h"
                else f"Ubah catatan {title} ini? Catatan lama dibatalkan, lalu bot mengirim form untuk yang benar.")
        text = f"{head}\n{_label(row, kodi)}\nStok {name}: {shown(stock)} → {shown(stock - quantity)}"
        yes = "🗑️ Ya, hapus" if mode == "h" else "✏️ Ya, batalkan lalu catat ulang"
        return [Reply(actor.chat_id, text, ((yes, f"src:{mode}:{row[0].hex}"), ("❌ Batal", KEEP)))]

    @staticmethod
    def _cancel(tx, actor, access, row, mode):
        kind, name, bundle = row[1], row[3], row[9]
        kodi = _kodi(tx)
        result = tx.cancel_stock_record(row[0], operator_reference(actor.user_id))
        if result[0] == "missing":
            return [Reply(actor.chat_id, NOT_FOUND)]
        if result[0] == "cancelled":
            return [Reply(actor.chat_id, ALREADY)]
        shown = lambda pieces: pieces_text(pieces, bundle, row[2] in kodi)
        if result[0] == "short":
            return [Reply(actor.chat_id, SHORT.format(name=name, stock=shown(result[1])))]
        _, before, after = result
        title = TITLES[kind].lower()
        body = f"{_label(row, kodi)}\nStok {name}: {shown(before)} → {shown(after)}"
        replies = [Reply(actor.chat_id, f"✅ Catatan {title} dihapus:\n{body}")]
        if mode == "u":
            replies[0] = Reply(actor.chat_id, f"✅ Catatan {title} lama dibatalkan:\n{body}\n"
                                              "Sekarang catat yang benar dengan form berikut.")
            replies += ProductStock._form(tx, actor, kind)
        role, member, owner_id = access
        if role != "owner":
            replies.append(Reply(owner_id, f"ℹ️ {member} ({ROLE_NAMES[role]}) "
                                           f"{'mengubah' if mode == 'u' else 'menghapus'} catatan {title}:\n{body}"))
        return replies
