"""Riwayat harga bahan (rencana F3).

Owner approved F3 on 2026-12-09; the details below are the proposed defaults
in docs/business/riwayat_harga.md, open to the Owner's changes:
- `harga` lists the last price of every material; `harga <bahan>` shows that
  material's prices from delivery note to delivery note, newest first, with
  the change from the note before. A note listing the material on several
  lines counts once, at its quantity-weighted average price.
- Purchase prices are for the Owner and Admins; a Karyawan is refused.
- Cancelled delivery notes are left out; lines without a price too.

A name may be written in part ("harga 600x1000"): one match is shown, several
are listed so the person can write the full name.

Read only. Uses the goods-receipt transactions (same role); one transaction
per request.
"""
from decimal import Decimal
import re

from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import _access
from core.app.goods_receipt_form import UNIT_LABELS, UNITS, quantity_text, rupiah

COMMAND = re.compile(r"harga(?: (.+))?", re.IGNORECASE | re.DOTALL)
DECIDERS = {"owner", "admin"}
HISTORY_LIMIT = 20
MATCH_LIMIT = 10
NAME_LIMIT = 120
REPLY_BUDGET = 3700
ONLY_DECIDERS = "Riwayat harga hanya untuk Owner dan Admin."
HOW = "Riwayat satu bahan: harga <nama bahan>, misalnya \"harga SH EF 600x1000\"."


def _key(name):
    return " ".join(str(name).split()).casefold()


def command_kind(text):
    """The written material ('' for the list), or None for any other text."""
    if type(text) is not str:
        return None
    match = COMMAND.fullmatch(" ".join(text.split()))
    if match is None:
        return None
    return match.group(1) or ""


def _day(value):
    return value.strftime("%d-%m-%Y")


def _change(price, before):
    if before is None:
        return ""
    if price == before:
        return " (sama)"
    if before == 0:
        return ""
    percent = (Decimal(price) - Decimal(before)) / Decimal(before) * 100
    word = "naik" if percent > 0 else "turun"
    return f" ({word} {abs(percent):.0f}%)"


def find(materials, written):
    """Materials matching the written name: exact first, else every name containing it.

    materials: (id, name, unit). A unit word at the end narrows the match.
    """
    query = _key(written)
    unit = None
    head, _, last = query.rpartition(" ")
    if head and last in UNITS:
        query, unit = head, UNITS[last]
    pool = [m for m in materials if unit is None or m[2] == unit]
    exact = [m for m in pool if _key(m[1]) == query]
    return exact or [m for m in pool if query in _key(m[1])]


class PriceHistory:
    def __init__(self, transactions):
        self._transactions = transactions

    def handle(self, actor, text):
        """Replies for `harga`; None for any other text."""
        written = command_kind(text)
        if written is None:
            return None
        if not _private(actor):
            chat = getattr(actor, "chat_id", None)
            return [Reply(chat, DENIED)] if type(chat) is int else []
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None:
                return [Reply(actor.chat_id, DENIED)]
            if access[0] not in DECIDERS:
                return [Reply(actor.chat_id, ONLY_DECIDERS)]
            if not written:
                return [Reply(actor.chat_id, _overview(tx.last_prices()))]
            if len(written) > NAME_LIMIT:
                return [Reply(actor.chat_id, "Nama bahan terlalu panjang. " + HOW)]
            found = find(tx.all_materials(), written)
            if not found:
                return [Reply(actor.chat_id, f"Bahan \"{written}\" tidak ditemukan. Ketik stok untuk melihat "
                                             "nama bahan.")]
            if len(found) > 1 and len({_key(m[1]) for m in found}) > 1:
                names = [f"- {m[1]} ({UNIT_LABELS[m[2]]})" for m in found[:MATCH_LIMIT]]
                if len(found) > MATCH_LIMIT:
                    names.append(f"... dan {len(found) - MATCH_LIMIT} bahan lain")
                return [Reply(actor.chat_id, f"Ada {len(found)} bahan dengan nama \"{written}\":\n"
                                             + "\n".join(names) + "\nTulis nama lengkapnya: harga <nama bahan>.")]
            # The same name in several units: one history per unit (at most five units exist).
            return [Reply(actor.chat_id, _history(m, tx.price_history(m[0], HISTORY_LIMIT + 1)))
                    for m in found]


def _overview(rows):
    if not rows:
        return "Belum ada harga tercatat. Harga diisi di form barang masuk."
    lines, size = ["Harga terakhir per bahan:"], 0
    for shown, (name, unit, price, day, supplier) in enumerate(rows):
        line = f"- {name}: {rupiah(price)}/{UNIT_LABELS[unit]} ({_day(day)}, {supplier})"
        if size + 1 + len(line) > REPLY_BUDGET:
            lines.append(f"... dan {len(rows) - shown} bahan lain")
            break
        lines.append(line)
        size += 1 + len(line)
    return "\n".join(lines) + "\n\n" + HOW


def _history(material, rows):
    _, name, unit = material
    if not rows:
        return f"Belum ada harga tercatat untuk {name} ({UNIT_LABELS[unit]})."
    more = len(rows) > HISTORY_LIMIT
    shown = rows[:HISTORY_LIMIT]
    lines, size = [f"Riwayat harga {name} (per {UNIT_LABELS[unit]}), terbaru di atas:"], 0
    for index, (day, supplier, number, price, qty) in enumerate(shown):
        before = rows[index + 1][3] if index + 1 < len(rows) else None
        line = (f"- {_day(day)} · {supplier} · {number or 'tanpa no.'}: {rupiah(price)}"
                f"{_change(price, before)}, {quantity_text(qty, unit)}")
        if size + 1 + len(line) > REPLY_BUDGET:
            lines.append(f"... dan {len(shown) - index} surat jalan lain")
            break
        lines.append(line)
        size += 1 + len(line)
    prices = [row[3] for row in shown]
    lines.append(f"Terendah {rupiah(min(prices))}, tertinggi {rupiah(max(prices))}"
                 + (f" dari {len(shown)} surat jalan terakhir." if more else f" dari {len(shown)} surat jalan."))
    return "\n".join(lines)
