"""Memori pilihan Owner (rencana M2, docs/business/memori_pilihan.md).

The bot remembers the Owner's choice for a spelling or a name read from a
photo, e.g. "Batlle EF" read as "Battle EF". Owner decisions 2026-12-16:

- A memory is made only when the Owner presses Ya. The bot offers one after
  the Owner corrects a photo reading and sends it back, or when the Owner
  types `ingat <kata> = <arti>`. It never remembers by itself.
- Kept: the word as read, the chosen meaning, the kind (ejaan, supplier,
  pelanggan, bahan), the day it was made and how often it was used. Never
  kept: money amounts, account numbers, addresses, phone numbers
  (`refusal`; the database refuses long numbers too).
- Before a photo reading of a surat jalan, nota or PO becomes a preview,
  every remembered word in it is shown first: "Saya ingat: ... Pakai ini?"
  with [Ya] [Ubah]. Ya uses the memories; Ubah keeps the reading as read.
- `ingatan` lists the memories (Owner and Admin); `lupa <kata>` removes one
  (Owner only). The 🧠 Ingatan menu (rencana M1b-3): bare `lupa` / `hapus
  ingatan` and `ubah ingatan` show the memories as buttons; Hapus asks Ya /
  Batal, Ubah sends the `ingat ... = ...` command to copy and change.

Keuangan uses the same table (migration 0031) for names on transfers
(`core.app.transfer_proof`): the sender of money in as pelanggan, the
recipient of money out as supplier. Only the name is kept, never the amount
or account. `offer_name` asks the Owner after a transfer was recorded.
"""
from dataclasses import dataclass
from datetime import timedelta, timezone
import difflib
import re
import secrets
import time

from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import _access, operator_reference

WIB = timezone(timedelta(hours=7))
KINDS = ("ejaan", "supplier", "pelanggan", "bahan")
NAME_KINDS = ("pelanggan", "supplier")  # names on bank transfers (Keuangan)
TEXT_LIMIT = 60
LIST_LIMIT = 60
OFFER_LIMIT = 5  # proposals after one corrected reading
PENDING_LIMIT = 200
PENDING_SECONDS = 24 * 3600
SIMILAR = 0.6  # a spelling fix, not another word
NOT_READY = "Memori pilihan belum dipasang di server (migrasi 0031)."
OWNER_ONLY = "Hanya Owner yang bisa menambah atau menghapus ingatan. Admin bisa melihat: ketik ingatan."
STALE = "Tombol ini sudah tidak berlaku. Ketik ingatan untuk melihat daftar."
HOW = ("Cara menambah ingatan (hanya Owner):\n"
       "ingat <kata hasil baca> = <arti yang benar>\n"
       "Contoh: ingat Batlle EF = Battle EF\n"
       "Jenis bisa ditulis di depan: ingat supplier ..., ingat pelanggan ..., ingat bahan ...\n"
       "Menghapus: lupa <kata>. Melihat daftar: ingatan.")
# Callback data: mi:y / mi:n for a proposal (Ya / Tidak), at most 64 bytes.
PROPOSAL = re.compile(r"mi:([yn]):([0-9a-f]{24})")
# 🧠 Ingatan menu (rencana M1b-3): mi:f / mi:u pick a memory to forget / change; mi:c / mi:x: Ya / Batal.
EDIT = re.compile(r"mi:([fucx]):([1-9][0-9]{0,9})")
PICK_LIMIT = 30

_SPACES = re.compile(r"\s+")
# Five or more digits in a row, also with . , space or - between them:
# 1.000.000, 0812-3456-7890, 1234567890. Same rule as the database check.
_NUMBER = re.compile(r"[0-9](?:[.,\s-]?[0-9]){4}")
# Amounts also in words: "dua puluh ribu", "1,5 juta", "seratus rupiah".
_MONEY = re.compile(r"\brp\.?(?:\s*[0-9]|\b)|\b(?:[0-9][0-9.,]*\s*)?(?:rb|ribu|jt|juta|miliar|milyar|triliun|"
                    r"rupiah|perak)\b", re.IGNORECASE)
_PHONE = re.compile(r"(?:\+62|\b62\s?8|\b08)[0-9]", re.IGNORECASE)
_ADDRESS = re.compile(r"\b(?:jl|jln|jalan|gg|gang|rt|rw|blok|kec|kecamatan|kel|kelurahan|kab|kabupaten|desa|"
                      r"dusun|kp|kmp|kampung|perum|perumahan|komplek|kompleks|no\.?\s*[0-9]|alamat)\b\.?",
                      re.IGNORECASE)
_ACCOUNT = re.compile(r"\b(?:rek|rekening|norek|no\.?\s*rek|a/n|an\.)\b", re.IGNORECASE)
_LABEL = re.compile(r"^\s*([A-Za-z][A-Za-z. ]{0,24}):(.*)$")
_TEACH = re.compile(r"ingat\s+(?:(?P<kind>ejaan|supplier|pelanggan|bahan)\s+)?(?P<read>[^=]+?)\s*=\s*(?P<chosen>.+)",
                    re.IGNORECASE | re.DOTALL)
_FORGET = re.compile(r"lupa\s+(?:(?P<kind>ejaan|supplier|pelanggan|bahan)\s+)?(?P<read>.+)",
                     re.IGNORECASE | re.DOTALL)
# Which kinds of memory may change a line of a form: the value of a Supplier: or
# Pelanggan: line, or an item line. Other labelled lines (Tanggal, No. PO, ...)
# are never touched.
_LINE_KINDS = {"supplier": ("supplier", "ejaan"), "pelanggan": ("pelanggan", "ejaan"), None: ("bahan", "ejaan")}


def key(text):
    """The lookup key: spaces collapsed, case folded."""
    return _SPACES.sub(" ", str(text)).strip().casefold()


def clean(text):
    return _SPACES.sub(" ", str(text)).strip()


def refusal(text):
    """Why a text may not become a memory, else None."""
    text = clean(text)
    if not text:
        return "kosong"
    if len(text) > TEXT_LIMIT:
        return f"lebih dari {TEXT_LIMIT} huruf"
    if any(not character.isprintable() for character in text):
        return "ada huruf yang tidak bisa dipakai"
    if _NUMBER.search(text) or _MONEY.search(text):
        return "berisi nominal atau nomor panjang"
    if _PHONE.search(text):
        return "berisi nomor telepon"
    if _ACCOUNT.search(text):
        return "berisi nomor rekening"
    if _ADDRESS.search(text):
        return "berisi alamat"
    return None


def command_kind(text):
    """'list', 'forget', 'teach' or None."""
    if type(text) is not str or "\n" in text.strip():
        return None
    command = key(text)
    if command in ("ingatan", "daftar ingatan"):
        return "list"
    if command in ("lupa", "hapus ingatan"):
        return "forget_pick"
    if command == "ubah ingatan":
        return "change_pick"
    if command.startswith("lupa "):
        return "forget"
    if command == "ingat" or (command.startswith("ingat ") and "=" in command):
        return "teach"
    return None


def _label(line):
    """(label key or None, value) of one form line."""
    match = _LABEL.match(line)
    if match is None:
        return None, line
    return key(match.group(1)), match.group(2)


def _pattern(read_keys):
    words = sorted(read_keys, key=len, reverse=True)
    alternatives = "|".join(r"\s+".join(re.escape(part) for part in word.split(" ")) for word in words)
    return re.compile(r"(?<!\w)(?:" + alternatives + r")(?!\w)", re.IGNORECASE)


@dataclass(frozen=True)
class Found:
    memory_id: int
    read_text: str
    chosen_text: str
    kind: str


def find(form, memories):
    """The memories (rows from the database) whose word is in the form, in order of the form."""
    found, seen = [], set()
    for line in form.split("\n"):
        label, value = _label(line)
        kinds = _LINE_KINDS.get(label)
        if kinds is None or not value.strip():
            continue
        by_key = {}
        for row in memories:
            if row[4] in kinds and (row[2] not in by_key or row[4] == kinds[0]):
                by_key[row[2]] = row  # the line's own kind wins over ejaan
        if not by_key:
            continue
        for match in _pattern(by_key).finditer(value):
            row = by_key.get(key(match.group(0)))
            if row is None or row[0] in seen or key(row[3]) == key(match.group(0)):
                continue
            seen.add(row[0])
            found.append(Found(row[0], row[1], row[3], row[4]))
    return found


def apply(form, found):
    """The form with every found word replaced by its chosen meaning (labels and other lines untouched)."""
    if not found:
        return form
    lines = []
    for line in form.split("\n"):
        label, value = _label(line)
        kinds = _LINE_KINDS.get(label) or ()
        words = {}
        # Kept apart by kind: the same word may mean one supplier and one material.
        for item in found:
            if item.kind in kinds and (key(item.read_text) not in words or item.kind == kinds[0]):
                words[key(item.read_text)] = item
        if words and value.strip():
            new = _pattern(words).sub(lambda match: words[key(match.group(0))].chosen_text, value)
            line = line[:len(line) - len(value)] + new
        lines.append(line)
    return "\n".join(lines)


def find_in_sentence(text, memories):
    """The memories whose word is in a free sentence (Specialist Router, rencana R1b), in order of the sentence.

    Any kind may match; when a word has several meanings the first by kind order wins."""
    if type(text) is not str or not text.strip() or not memories:
        return []
    by_key = {}
    for row in sorted(memories, key=lambda row: KINDS.index(row[4]) if row[4] in KINDS else len(KINDS)):
        by_key.setdefault(row[2], row)
    found, seen = [], set()
    for match in _pattern(by_key).finditer(text):
        row = by_key.get(key(match.group(0)))
        if row is None or row[0] in seen or key(row[3]) == key(match.group(0)):
            continue
        seen.add(row[0])
        found.append(Found(row[0], row[1], row[3], row[4]))
    return found


def apply_to_sentence(text, found):
    """The sentence with every found word replaced by its chosen meaning."""
    if not found:
        return text
    words = {key(item.read_text): item for item in found}
    return _pattern(words).sub(lambda match: words[key(match.group(0))].chosen_text, text)


def question(found):
    """The 'Saya ingat' text shown before the preview."""
    if len(found) == 1:
        item = found[0]
        return f"Saya ingat: \"{item.read_text}\" dibaca sebagai \"{item.chosen_text}\". Pakai ini?"
    return ("Saya ingat:\n" + "\n".join(f"- \"{item.read_text}\" dibaca sebagai \"{item.chosen_text}\""
                                         for item in found) + "\nPakai ini?")


def _flow_kind(form):
    """bahan for a surat jalan or PO item line, ejaan for a nota."""
    first = key(form.split("\n", 1)[0])
    return "ejaan" if first.startswith(("pesanan", "jual langsung")) else "bahan"


def _name(line):
    """The goods name of an item line: the part before the first ';'."""
    return line.split(";", 1)[0]


def differences(read_form, typed_form):
    """(read, chosen, kind) for each spelling or name the person changed in a photo reading."""
    read_lines = [line.strip() for line in read_form.split("\n") if line.strip()]
    typed_lines = [line.strip() for line in typed_form.split("\n") if line.strip()]
    if difflib.SequenceMatcher(None, key(read_form), key(typed_form)).ratio() < SIMILAR:
        return []  # another form, not a corrected copy
    item_kind = _flow_kind(read_form)
    pairs = []
    matcher = difflib.SequenceMatcher(None, [key(line) for line in read_lines], [key(line) for line in typed_lines])
    for tag, a1, a2, b1, b2 in matcher.get_opcodes():
        if tag == "replace" and a2 - a1 == b2 - b1:
            pairs.extend(zip(read_lines[a1:a2], typed_lines[b1:b2]))
    found = []
    for read_line, typed_line in pairs:
        read_label, read_value = _label(read_line)
        typed_label, typed_value = _label(typed_line)
        if read_label != typed_label:
            continue
        if read_label in ("supplier", "pelanggan"):
            before, after = clean(read_value), clean(typed_value)
            if before and after and key(before) != key(after):
                found.append((before, after, read_label))
            continue
        if read_label is not None:
            continue  # Tanggal, No. PO, ...: never remembered
        before_words, after_words = _name(read_value).split(), _name(typed_value).split()
        words = difflib.SequenceMatcher(None, [word.casefold() for word in before_words],
                                        [word.casefold() for word in after_words])
        for tag, a1, a2, b1, b2 in words.get_opcodes():
            if tag != "replace":
                continue
            before, after = " ".join(before_words[a1:a2]), " ".join(after_words[b1:b2])
            if any(character.isdigit() for character in before + after):
                continue  # sizes, amounts: never remembered from a correction
            if difflib.SequenceMatcher(None, before.casefold(), after.casefold()).ratio() >= SIMILAR:
                found.append((before, after, item_kind))
    unique, seen = [], set()
    for before, after, kind in found:
        if (key(before), kind) in seen or refusal(before) or refusal(after):
            continue
        seen.add((key(before), kind))
        unique.append((before, after, kind))
    return unique[:OFFER_LIMIT]


def _quote(text):
    return f"\"{text}\""


def describe(read, chosen, kind):
    """One memory in words: a name kept as it is "is" a pelanggan or supplier; else it is read as chosen."""
    if kind in NAME_KINDS and key(read) == key(chosen):
        return f"{_quote(read)} adalah {kind}"
    return f"{_quote(read)} dibaca sebagai {_quote(chosen)} ({kind})"


class ChoiceMemory:
    """Owner's choices, one transaction per request; replies are sent after commit."""

    def __init__(self, transactions, clock=time.monotonic):
        self._transactions = transactions
        self._clock = clock
        self._pending = {}  # token -> (owner user id, read, chosen, kind, created)

    # Who may do what.

    @staticmethod
    def _role(tx, actor):
        if not _private(actor):
            return None
        access = _access(tx, actor.user_id)
        return None if access is None else access[0]

    def _keep(self, owner_id, read, chosen, kind):
        now = self._clock()
        for token, pending in list(self._pending.items()):
            if now - pending[4] > PENDING_SECONDS:
                del self._pending[token]
        while len(self._pending) >= PENDING_LIMIT:
            del self._pending[next(iter(self._pending))]
        token = secrets.token_hex(12)
        self._pending[token] = (owner_id, read, chosen, kind, now)
        return token

    def _ask(self, actor, read, chosen, kind, lead):
        token = self._keep(actor.user_id, read, chosen, kind)
        return Reply(actor.chat_id, f"{lead}{_quote(read)} dibaca sebagai {_quote(chosen)} ({kind}). Ingat ini?",
                     (("✅ Ya, ingat", f"mi:y:{token}"), ("❌ Tidak", f"mi:n:{token}")))

    # Commands.

    def handle(self, actor, text):
        kind = command_kind(text)
        if kind is None:
            return []
        with self._transactions() as tx:
            role = self._role(tx, actor)
            if role is None:
                return [Reply(actor.chat_id, DENIED)]
            if not tx.choice_memory_ready():
                return [Reply(actor.chat_id, NOT_READY)]
            if kind == "list":
                if role not in ("owner", "admin"):
                    return [Reply(actor.chat_id, "Daftar ingatan hanya untuk Owner dan Admin.")]
                return [Reply(actor.chat_id, self._list(tx.choice_memories(), role))]
            if role != "owner":
                return [Reply(actor.chat_id, OWNER_ONLY)]
            if kind == "forget":
                return [Reply(actor.chat_id, self._forget(tx, text))]
            if kind in ("forget_pick", "change_pick"):
                return [self._pick(actor, tx.choice_memories(), "f" if kind == "forget_pick" else "u")]
        return [self._teach(actor, text)]

    @staticmethod
    def _list(rows, role):
        if not rows:
            return ("Belum ada ingatan. Bot mengingat ejaan atau nama hanya setelah Owner menekan Ya.\n\n"
                    + (HOW if role == "owner" else "Owner bisa menambah ingatan."))
        lines = [f"🧠 Ingatan bot ({len(rows)}):"]
        for number, (_, read, _, chosen, kind, created, used) in enumerate(rows[:LIST_LIMIT], 1):
            what = (f"{_quote(read)} adalah {kind}" if kind in NAME_KINDS and key(read) == key(chosen)
                    else f"{_quote(read)} → {_quote(chosen)} · {kind}")
            lines.append(f"{number}. {what} · "
                         f"{created.astimezone(WIB):%d-%m-%Y} · dipakai {used}x")
        if len(rows) > LIST_LIMIT:
            lines.append(f"... dan {len(rows) - LIST_LIMIT} lainnya")
        lines.append("\nMenghapus satu (Owner): lupa <kata>" if role == "owner"
                     else "\nHanya Owner yang bisa mengubah.")
        return "\n".join(lines)

    @staticmethod
    def _pick(actor, rows, action):
        if not rows:
            return Reply(actor.chat_id, "Belum ada ingatan.\n\n" + HOW)
        text = ("Pilih ingatan yang mau dihapus." if action == "f" else
                "Pilih ingatan yang mau diubah. Bot lalu mengirim perintahnya untuk disalin dan diganti artinya.")
        if len(rows) > PICK_LIMIT:
            text += f" (Hanya {PICK_LIMIT} yang ditampilkan; yang lain: lupa <kata>.)"
        buttons = tuple(((f"{row[1]} → {row[3]} · {row[4]}"[:60], f"mi:{action}:{row[0]}"),)
                        for row in rows[:PICK_LIMIT])
        return Reply(actor.chat_id, text, buttons)

    def _edit(self, actor, action, memory_id):
        """A memory picked from the 🧠 Ingatan buttons: Ya / Batal to forget, or the command to change it."""
        with self._transactions() as tx:
            if self._role(tx, actor) != "owner":
                return [Reply(actor.chat_id, OWNER_ONLY)]
            if not tx.choice_memory_ready():
                return [Reply(actor.chat_id, NOT_READY)]
            row = next((row for row in tx.choice_memories() if row[0] == memory_id), None)
            if row is None:
                return [Reply(actor.chat_id, STALE)]
            _, read, _, chosen, kind, _, _ = row
            if action == "u":
                return [Reply(actor.chat_id, f"Ubah ingatan {describe(read, chosen, kind)}: salin perintah berikut, "
                                             "ganti yang di belakang =, lalu kirim. Ingatan lama diganti."),
                        Reply(actor.chat_id, f"ingat {kind} {read} = {chosen}")]
            if action == "f":
                return [Reply(actor.chat_id, f"🗑️ Hapus ingatan {describe(read, chosen, kind)}?",
                              (("🗑️ Ya, hapus", f"mi:c:{memory_id}"), ("❌ Batal", f"mi:x:{memory_id}")))]
            tx.forget_choice_memory(memory_id)
        return [Reply(actor.chat_id, f"✅ Dilupakan: {_quote(read)} → {_quote(chosen)} ({kind}).")]

    @staticmethod
    def _forget(tx, text):
        match = _FORGET.fullmatch(clean(text))
        if match is None:
            return "Tulis: lupa <kata>, mis. lupa Batlle EF"
        read, kind = clean(match.group("read")), (match.group("kind") or "").casefold() or None
        rows = [row for row in tx.choice_memories_by_key(key(read)) if kind is None or row[4] == kind]
        if not rows and kind is not None:
            # "lupa bahan X" where "bahan X" itself is the word
            rows = tx.choice_memories_by_key(key(f"{match.group('kind')} {read}"))
        if not rows:
            return f"Tidak ada ingatan untuk {_quote(read)}. Ketik ingatan untuk melihat daftar."
        if len(rows) > 1:
            return (f"{_quote(read)} diingat untuk beberapa jenis: " + ", ".join(row[4] for row in rows)
                    + f". Tulis jenisnya, mis. lupa {rows[0][4]} {read}")
        row = rows[0]
        tx.forget_choice_memory(row[0])
        return f"✅ Dilupakan: {_quote(row[1])} → {_quote(row[3])} ({row[4]})."

    def _teach(self, actor, text):
        match = _TEACH.fullmatch(clean(text))
        if match is None:
            return Reply(actor.chat_id, HOW)
        read, chosen = clean(match.group("read")), clean(match.group("chosen"))
        kind = (match.group("kind") or "ejaan").casefold()
        for value in (read, chosen):
            problem = refusal(value)
            if problem is not None:
                return Reply(actor.chat_id, f"Tidak bisa diingat: {_quote(value)} {problem}. "
                             "Nominal, nomor rekening, alamat dan nomor telepon tidak pernah disimpan.")
        if key(read) == key(chosen):
            return Reply(actor.chat_id, "Kata dan artinya sama; tidak ada yang perlu diingat.")
        return self._ask(actor, read, chosen, kind, "")

    # Buttons.

    def press(self, actor, data):
        edit = EDIT.fullmatch(data) if type(data) is str else None
        if edit is not None:
            if not _private(actor):
                return [Reply(actor.chat_id, DENIED)]
            if edit.group(1) == "x":
                return [Reply(actor.chat_id, "Tidak ada yang dihapus.")]
            return self._edit(actor, edit.group(1), int(edit.group(2)))
        match = PROPOSAL.fullmatch(data) if type(data) is str else None
        if match is None:
            return []
        pending = self._pending.get(match.group(2))
        if pending is None or pending[0] != actor.user_id or self._clock() - pending[4] > PENDING_SECONDS:
            return [Reply(actor.chat_id, STALE)]
        _, read, chosen, kind, _ = pending
        if match.group(1) == "n":
            del self._pending[match.group(2)]
            return [Reply(actor.chat_id, f"Baik, {_quote(read)} tidak diingat.")]
        with self._transactions() as tx:
            if self._role(tx, actor) != "owner":
                return [Reply(actor.chat_id, OWNER_ONLY)]
            if not tx.choice_memory_ready():
                return [Reply(actor.chat_id, NOT_READY)]
            if refusal(read) or refusal(chosen):
                return [Reply(actor.chat_id, STALE)]
            old = tx.add_choice_memory(read, key(read), chosen, kind, operator_reference(actor.user_id))
        del self._pending[match.group(2)]
        note = "" if old is None or key(old) == key(chosen) else f" (sebelumnya {_quote(old)})"
        return [Reply(actor.chat_id, f"✅ Diingat: {describe(read, chosen, kind)}{note}. "
                      "Lain kali bot bertanya dulu sebelum memakainya. Hapus: lupa " + read)]

    # Photo readings (surat jalan, nota, PO).

    def recall(self, actor, form):
        """The memories found in a photo reading, for whoever sent the photo; [] when none or not installed."""
        with self._transactions() as tx:
            if self._role(tx, actor) is None or not tx.choice_memory_ready():
                return []
            return find(form, tx.choice_memories())

    def recall_sentence(self, actor, text):
        """The memories found in a free sentence, for the Specialist Router (R1b); [] when none or not installed."""
        with self._transactions() as tx:
            if self._role(tx, actor) is None or not tx.choice_memory_ready():
                return []
            return find_in_sentence(text, tx.choice_memories())

    def used(self, actor, found):
        """Count the memories the person chose to use (Ya)."""
        if not found:
            return
        with self._transactions() as tx:
            if self._role(tx, actor) is not None and tx.choice_memory_ready():
                tx.use_choice_memories([item.memory_id for item in found])

    def offer(self, actor, read_form, typed_form):
        """After the Owner corrected a photo reading: one Ya/Tidak question per changed word."""
        changes = differences(read_form, typed_form)
        if not changes:
            return []
        with self._transactions() as tx:
            if self._role(tx, actor) != "owner" or not tx.choice_memory_ready():
                return []
            known = {(row[2], row[4]): key(row[3]) for row in tx.choice_memories()}
        return [self._ask(actor, read, chosen, kind, "Anda memperbaiki hasil baca: ")
                for read, chosen, kind in changes if known.get((key(read), kind)) != key(chosen)]

    # Names on bank transfers (Keuangan).

    def offer_name(self, actor, read, chosen, kind):
        """After a transfer was recorded: ask the Owner once whether to remember the name with its kind.
        Only the name: never the amount, account or address (`refusal`). [] for anyone but the Owner, when
        the same memory exists already, or before migration 0031."""
        read, chosen = clean(read), clean(chosen)
        if kind not in NAME_KINDS or refusal(read) or refusal(chosen):
            return []
        with self._transactions() as tx:
            if self._role(tx, actor) != "owner" or not tx.choice_memory_ready():
                return []
            known = {(row[2], row[4]): key(row[3]) for row in tx.choice_memories()}
        if known.get((key(read), kind)) == key(chosen):
            return []
        token = self._keep(actor.user_id, read, chosen, kind)
        return [Reply(actor.chat_id, f"Ingat nama ini? {describe(read, chosen, kind)}. "
                      "Lain kali bot bertanya dulu sebelum memakainya. Hanya nama yang disimpan.",
                      (("✅ Ya, ingat", f"mi:y:{token}"), ("❌ Tidak", f"mi:n:{token}")))]
