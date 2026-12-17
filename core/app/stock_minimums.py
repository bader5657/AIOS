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
HOW_COMMANDS = ("atur batas", "atur batas stok", "batas stok:", "batas:")
FORM_HEADINGS = ("batas stok:", "batas:")
MAX_LINES = 30
COMMAND = re.compile(r"batas\b", re.IGNORECASE)
TEXT_LIMIT = 300
LIST_BUDGET = 3500
DECIDERS = {"owner", "admin"}
ONLY_DECIDERS = "Hanya Owner dan Admin yang bisa mengubah batas stok."
# Cara and form are two messages: the form alone is easy to copy (Owner 2026-12-17).
HOW = "Atur batas stok bahan. Kirim form di bawah; satu bahan per baris."
TEMPLATE = ("Batas stok:\n"
            "SH EF 600x1000: 500")
LIST_TAIL = "Atur batas: ketik atur batas. Hapus batas: tulis jumlah 0."
INVALID = ("Perintah batas tidak bisa dibaca. Tulis: batas <nama bahan>: <jumlah>, misalnya "
           "\"batas SH EF 600x1000: 500\". Jumlah lembar harus bulat; 0 untuk menghapus.")
NOT_FOUND = "Bahan \"{}\" tidak ada di stok. Tulis namanya persis seperti di daftar stok (ketik stok)."
TWO_UNITS = "Bahan \"{}\" ada dalam beberapa satuan. Tulis satuannya, misalnya \"batas {}: 50 kg\"."


def _key(name):
    return " ".join(str(name).split()).casefold()


def command_kind(text):
    """'list', 'how', 'form', 'set' or None."""
    if type(text) is not str:
        return None
    lines = [line for line in text.splitlines() if line.strip()]
    if len(lines) > 1 and " ".join(lines[0].split()).casefold() in FORM_HEADINGS:
        return "form"
    plain = " ".join(text.split())
    if plain.casefold() in LIST_COMMANDS:
        return "list"
    if plain.casefold() in HOW_COMMANDS:
        return "how"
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
                return [Reply(actor.chat_id, part) for part in self._list(tx.minimums(), access[0] in DECIDERS)]
            if access[0] not in DECIDERS:
                return [Reply(actor.chat_id, ONLY_DECIDERS)]
            if kind == "how":
                return [Reply(actor.chat_id, HOW), Reply(actor.chat_id, TEMPLATE)]
            if kind == "form":
                return self._form(tx, actor, text, access)
            return self._set(tx, actor, text, access)

    @staticmethod
    def _list(rows, decider):
        """The list; with no rows a decider also gets the cara and the form, each its own message."""
        tail = "\n\n" + LIST_TAIL if decider else ""
        if not rows:
            return ["Belum ada batas stok.\n\n" + HOW, TEMPLATE] if decider else ["Belum ada batas stok."]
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
        return ["\n".join(lines) + tail]

    @staticmethod
    def _set(tx, actor, text, access):
        try:
            material, minimum = parse_setting(text, tx.active_materials())
        except LookupError as error:
            return [Reply(actor.chat_id, str(error))]
        except ValueError:
            return [Reply(actor.chat_id, INVALID)]
        done = StockMinimums._apply(tx, actor, material, minimum)
        if done is None:
            return [Reply(actor.chat_id, f"{material[1]} belum punya batas stok.")]
        return StockMinimums._done(actor, access, done)

    @staticmethod
    def _form(tx, actor, text, access):
        """`Batas stok:` then one `<nama bahan>: <jumlah>` per line. Nothing is saved unless every line reads."""
        body = [line for line in text.splitlines() if line.strip()][1:]
        if len(body) > MAX_LINES:
            return [Reply(actor.chat_id, f"Paling banyak {MAX_LINES} bahan sekali kirim.")]
        materials, settings, seen = tx.active_materials(), [], set()
        for line in body:
            try:
                material, minimum = parse_setting("batas " + line.strip(), materials)
            except LookupError as error:
                return [Reply(actor.chat_id, str(error)), Reply(actor.chat_id, TEMPLATE)]
            except ValueError:
                return [Reply(actor.chat_id, f"Baris \"{' '.join(line.split())}\" tidak bisa dibaca. "
                                             "Tulis <nama bahan>: <jumlah>; jumlah lembar harus bulat, "
                                             "0 untuk menghapus."), Reply(actor.chat_id, TEMPLATE)]
            if material[0] in seen:
                return [Reply(actor.chat_id, f"Bahan \"{material[1]}\" ditulis dua kali.")]
            seen.add(material[0])
            settings.append((material, minimum))
        done = "\n".join(StockMinimums._apply(tx, actor, material, minimum) or f"{material[1]} belum punya batas stok."
                          for material, minimum in settings)
        return StockMinimums._done(actor, access, done)

    @staticmethod
    def _apply(tx, actor, material, minimum):
        """The saved line; None when a minimum to remove was not there."""
        material_id, name, unit, stock = material
        if minimum == 0:
            if not tx.clear_minimum(material_id):
                return None
            return f"Batas stok {name} dihapus."
        tx.set_minimum(material_id, minimum, operator_reference(actor.user_id))
        done = f"Batas stok {name}: {quantity_text(minimum, unit)}. Stok sekarang {quantity_text(stock, unit)}."
        if stock <= minimum:
            done += "\n⚠️ Stok sudah menipis: pesan bahan ini."
        return done

    @staticmethod
    def _done(actor, access, done):
        replies = [Reply(actor.chat_id, done + "\nKetik batas stok untuk melihat semua batas.")]
        role, member, owner_id = access
        if role != "owner":
            replies.append(Reply(owner_id, f"ℹ️ {member} ({ROLE_NAMES[role]}) mengubah batas stok.\n{done}"))
        return replies
