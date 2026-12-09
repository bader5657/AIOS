"""Stok menipis: a minimum stock per material (rencana F1).

Owner approved F1 on 2026-12-09; the details below are the proposed
defaults in docs/business/stok_menipis.md, open to the Owner's changes:
- The Owner and Admins set a minimum per material; everyone who may use
  goods receipt sees the list. The Owner is told when an Admin changes one.
- Stock at or below the minimum is only a warning: in `stok`, after sisa
  bahan and in the daily recap. Nothing is blocked.

`batas stok` (or `batas`) lists the minimums with today's stock;
`batas <nama bahan>: <jumlah>` sets one, `batas <nama bahan>: 0` removes it.
A material with the same name in two units is named with its unit, e.g.
`batas Lem: 50 kg`.

Uses the goods-receipt transactions (same role, same lock); one transaction
per request, replies sent after it commits.
"""
import re

from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import ROLE_NAMES, _access, operator_reference
from core.app.goods_receipt_form import UNITS, quantity_text
from core.app.stock_count import _number

LIST_COMMANDS = ("batas", "batas stok")
COMMAND = re.compile(r"batas\b", re.IGNORECASE)
TEXT_LIMIT = 300
LIST_BUDGET = 3500
DECIDERS = {"owner", "admin"}
ONLY_DECIDERS = "Hanya Owner dan Admin yang bisa mengubah batas stok."
HOW = ("Atur batas: batas <nama bahan>: <jumlah>, misalnya \"batas SH EF 600x1000: 500\".\n"
       "Hapus batas: batas <nama bahan>: 0")
INVALID = ("Perintah batas tidak bisa dibaca. Tulis: batas <nama bahan>: <jumlah>, misalnya "
           "\"batas SH EF 600x1000: 500\". Jumlah lembar harus bulat; 0 untuk menghapus.")
NOT_FOUND = "Bahan \"{}\" tidak ada di stok. Tulis namanya persis seperti di daftar stok (ketik stok)."
TWO_UNITS = "Bahan \"{}\" ada dalam beberapa satuan. Tulis satuannya, misalnya \"batas {}: 50 kg\"."


def _key(name):
    return " ".join(str(name).split()).casefold()


def command_kind(text):
    """'list', 'set' or None."""
    if type(text) is not str:
        return None
    plain = " ".join(text.split())
    if plain.casefold() in LIST_COMMANDS:
        return "list"
    if COMMAND.match(plain) and ":" in plain:
        return "set"
    return None


def parse_setting(text, materials):
    """(material row, minimum) from `batas <nama>: <jumlah>`; minimum 0 removes it.

    materials: (id, name, unit, stock). Raises LookupError with the reply for an
    unknown or ambiguous name, ValueError for anything else unreadable.
    """
    plain = " ".join(text.split())
    if len(plain) > TEXT_LIMIT:
        raise ValueError("too long")
    name, _, value = plain[len("batas"):].rpartition(":")
    name, value = name.strip(), value.strip()
    if not name or not value:
        raise ValueError("name and quantity required")
    number, _, unit_word = value.partition(" ")
    found = [m for m in materials if _key(m[1]) == _key(name)]
    if unit_word:
        unit = UNITS.get(unit_word.casefold())
        if unit is None:
            raise ValueError("unknown unit")
        found = [m for m in found if m[2] == unit]
    if not found:
        raise LookupError(NOT_FOUND.format(name))
    if len(found) > 1:
        raise LookupError(TWO_UNITS.format(name, name))
    material = found[0]
    minimum = _number(number, material[2])
    if material[2] == "sheet" and minimum != minimum.to_integral_value():
        raise ValueError("sheets are whole")
    return material, minimum


class StockMinimums:
    def __init__(self, transactions):
        self._transactions = transactions

    def handle(self, actor, text):
        """Replies for the batas commands; None for any other text."""
        kind = command_kind(text)
        if kind is None:
            return None
        if not _private(actor):
            chat = getattr(actor, "chat_id", None)
            return [Reply(chat, DENIED)] if type(chat) is int else []
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None:
                return [Reply(actor.chat_id, DENIED)]
            if kind == "list":
                return [Reply(actor.chat_id, self._list(tx.minimums(), access[0] in DECIDERS))]
            if access[0] not in DECIDERS:
                return [Reply(actor.chat_id, ONLY_DECIDERS)]
            return self._set(tx, actor, text, access)

    @staticmethod
    def _list(rows, decider):
        tail = "\n\n" + HOW if decider else ""
        if not rows:
            return "Belum ada batas stok." + tail
        lines, size = ["Batas stok minimum:"], 0
        for shown, (_, name, unit, stock, minimum) in enumerate(rows):
            line = f"- {name}: batas {quantity_text(minimum, unit)}, stok {quantity_text(stock, unit)}"
            if stock <= minimum:
                line += " ⚠️ menipis"
            if size + 1 + len(line) > LIST_BUDGET:
                lines.append(f"... dan {len(rows) - shown} bahan lain")
                break
            lines.append(line)
            size += 1 + len(line)
        return "\n".join(lines) + tail

    @staticmethod
    def _set(tx, actor, text, access):
        try:
            material, minimum = parse_setting(text, tx.active_materials())
        except LookupError as error:
            return [Reply(actor.chat_id, str(error))]
        except ValueError:
            return [Reply(actor.chat_id, INVALID)]
        material_id, name, unit, stock = material
        if minimum == 0:
            if not tx.clear_minimum(material_id):
                return [Reply(actor.chat_id, f"{name} belum punya batas stok.")]
            done = f"Batas stok {name} dihapus."
        else:
            tx.set_minimum(material_id, minimum, operator_reference(actor.user_id))
            done = f"Batas stok {name}: {quantity_text(minimum, unit)}. Stok sekarang {quantity_text(stock, unit)}."
            if stock <= minimum:
                done += "\n⚠️ Stok sudah menipis: pesan bahan ini."
        replies = [Reply(actor.chat_id, done + "\nKetik batas stok untuk melihat semua batas.")]
        role, member, owner_id = access
        if role != "owner":
            replies.append(Reply(owner_id, f"ℹ️ {member} ({ROLE_NAMES[role]}) mengubah batas stok.\n{done}"))
        return replies
