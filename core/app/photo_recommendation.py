"""Rekomendasi tindakan untuk foto tanpa keterangan (rencana Q2, docs/business/rekomendasi_tindakan.md).

Owner 2026-12-14: for a surat jalan, nota or PO the bot has read but that
came without a caption, the bot recommends what to do:

1. The names on the paper (supplier, pelanggan, produk, bahan) are matched
   against the lists in the database, never against a file from the chat.
2. Surat jalan from a known supplier -> catat barang masuk (stock rises);
   nota for a known customer -> pesanan; PO from a known supplier -> catat
   PO; a name that is not on its list -> ask first and offer similar names.
3. The recommendation is shown with [Jalankan] [Batal]. Nothing is saved
   before a button is pressed: the questions here only change the form in
   memory, and Jalankan is the existing Simpan of that form's preview.
4. When the name is on both lists (supplier and customer), or the list does
   not fit the kind of paper, the bot asks first.
5. Existing commands keep their behaviour: only a photo without a caption
   comes here, after it has been archived as before.

The kind of paper is guessed by the local AI only (`classify`), so a bank
transfer or a bank statement never leaves the server (keuangan, rencana K1;
pengenal jenis foto Q1). Only a surat jalan, nota or PO is read further, by
the readers that already read those papers.
"""
from dataclasses import dataclass, field
import difflib
import re
import secrets
import threading
import time

from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import _access
from core.app.goods_receipt_form import parse_form
from core.app.order_receipts import uniform_names
from core.app.supplier_match import core_name, similar

SURAT_JALAN, NOTA, PO = "surat_jalan", "nota", "po"
PAPERS = (SURAT_JALAN, NOTA, PO)
OTHER_KINDS = ("bukti_transfer", "mutasi_bank", "lainnya")
KIND_TEXT = {SURAT_JALAN: "surat jalan", NOTA: "nota penjualan", PO: "PO pembelian",
             "bukti_transfer": "bukti transfer", "mutasi_bank": "mutasi bank", "lainnya": "bukan dokumen usaha"}
ACTION_TEXT = {SURAT_JALAN: "catat barang masuk (stok bahan bertambah)", NOTA: "catat pesanan dari nota",
               PO: "catat PO pembelian"}
ACTION_BUTTON = {SURAT_JALAN: "📦 Barang masuk", NOTA: "🧾 Pesanan", PO: "📝 Catat PO"}
PARTY_LABEL = {SURAT_JALAN: "Supplier", NOTA: "Pelanggan", PO: "Supplier"}
KEEP_SECONDS = 15 * 60
MAX_PENDING = 50
MAX_SIMILAR = 3
ITEM_RATIO = 0.75
RUN = re.compile(r"rk:([0-9a-f]{16}):([0-9]|x)")

CLASSIFY_SCHEMA = {
    "type": "object",
    "properties": {"jenis": {"type": "string", "enum": list(PAPERS + OTHER_KINDS)}},
    "required": ["jenis"],
    "additionalProperties": False,
}
CLASSIFY_INSTRUCTIONS = (
    "Lihat foto ini dan tentukan jenis kertasnya saja. Jangan menyalin isinya.\n"
    "Pilih satu jenis:\n"
    "- surat_jalan: surat jalan / delivery order dari pabrik atau supplier (barang datang ke kita)\n"
    "- nota: nota penjualan atau faktur ke pelanggan, sering tulisan tangan\n"
    "- po: purchase order / PO pembelian kita ke supplier\n"
    "- bukti_transfer: bukti transfer bank atau struk pembayaran\n"
    "- mutasi_bank: mutasi rekening atau e-Statement bank\n"
    "- lainnya: selain itu, atau tidak jelas\n"
    "Jawab JSON: {\"jenis\": \"...\"}."
)
CLASSIFY_REQUEST = "What kind of paper is this?"

STALE = "Tombol ini sudah tidak berlaku (lebih dari 15 menit atau sudah dipakai). Kirim fotonya lagi."
CANCELLED = "Dibatalkan. Tidak ada yang disimpan."
NOT_A_PAPER = ("📷 Foto ini terbaca sebagai {kind}, jadi tidak ada rekomendasi. Foto sudah diarsipkan. "
               "Bila ini surat jalan, nota, atau PO, kirim ulang dengan keterangan: barang masuk, baca nota, "
               "atau catat po.")


def _key(text):
    return " ".join(str(text).split()).casefold()


def _quote(text):
    return "\"" + " ".join(str(text).split()) + "\""


# The form text: one "Label: value" line for the party, item lines "name; ..." under "Barang:".

def party_name(form, kind):
    label = PARTY_LABEL[kind].casefold() + ":"
    for line in form.splitlines():
        if _key(line).startswith(label):
            return line.partition(":")[2].strip()
    return ""


def with_party(form, kind, name):
    label = PARTY_LABEL[kind]
    lines = form.splitlines()
    for index, line in enumerate(lines):
        if _key(line).startswith(label.casefold() + ":"):
            lines[index] = f"{label}: {name}"
    return "\n".join(lines)


def item_lines(form):
    """[(line index, name)] of the item lines under 'Barang:'."""
    found, section = [], False
    for index, line in enumerate(form.splitlines()):
        if _key(line) == "barang:":
            section = True
            continue
        if section and line.strip():
            found.append((index, re.split(r"[;|]", line, maxsplit=1)[0].strip()))
    return found


def with_item(form, line_index, name):
    lines = form.splitlines()
    parts = re.split(r"([;|])", lines[line_index], maxsplit=1)
    lines[line_index] = name + "".join(parts[1:])
    return "\n".join(lines)


# Matching names against the database lists.

@dataclass(frozen=True)
class Match:
    exact: object = None  # the list's own name when found
    similar: tuple = ()   # up to MAX_SIMILAR names that look alike


def match_supplier(name, find, suppliers):
    """find(name) -> (id, name) or None (also known spellings); suppliers: (id, name)."""
    if not core_name(name):
        return Match()
    found = find(name)
    if found is not None:
        return Match(found[1])
    return Match(None, tuple(other for _, other in similar(name, suppliers, MAX_SIMILAR)))


def customer_label(customer):
    return f"{customer[1]} ({customer[2]})" if customer[2] else str(customer[1])


def match_customer(name, customers):
    """customers: (id, name, city). 'Nama' or 'Nama (Kota)'; two with one name are not exact."""
    written = _key(name)
    if not written:
        return Match()
    exact = [c for c in customers if _key(customer_label(c)) == written]
    if not exact:
        exact = [c for c in customers if _key(c[1]) == written]
    if len(exact) == 1:
        return Match(customer_label(exact[0]))
    if exact:  # same name in two towns: offer them
        return Match(None, tuple(customer_label(c) for c in exact[:MAX_SIMILAR]))
    # Scored by name; every customer with a close name is offered, one per town.
    close = _close(written, {_key(c[1]): _key(c[1]) for c in customers}, 0.6)
    labels = [customer_label(c) for key in close for c in customers if _key(c[1]) == key]
    return Match(None, tuple(labels[:MAX_SIMILAR]))


def match_product(name, products):
    """products: (id, name, ...)."""
    written = _key(name)
    names = {_key(p[1]): p[1] for p in products}
    if written in names:
        return Match(names[written])
    return Match(None, _close(written, names, 0.6))


def _close(written, names, cutoff):
    close = difflib.get_close_matches(written, list(names), n=MAX_SIMILAR, cutoff=cutoff)
    contained = [key for key in names if len(written) >= 4 and (written in key or key in written)]
    seen = []
    for key in close + contained:
        if names[key] not in seen:
            seen.append(names[key])
    return tuple(seen[:MAX_SIMILAR])


_SIZE = re.compile(r"(?<![0-9])([0-9]{2,5})\s*x\s*([0-9]{2,5})(?![0-9])")


def material_matches(form, stock):
    """[(line index, written name, Match)] for the goods items; stock: (name, quantity, unit).

    A sheet is first named the way it is kept in stock (as the goods receipt
    does), so 'Sheet E Flute 700x565' is the stocked 'SH EF 700x565 ...'.
    """
    try:
        items = uniform_names(parse_form(form)["items"], stock)
    except ValueError:
        return []  # the goods preview names what to fix
    lines = item_lines(form)
    if len(lines) != len(items):
        return []
    found = []
    for (index, written), item in zip(lines, items):
        same_unit = [name for name, _, unit in stock if unit == item["unit"]]
        if any(_key(name) == _key(item["name"]) for name in same_unit):
            found.append((index, written, Match(item["name"])))
            continue
        size = _SIZE.search(_key(item["name"]))
        alike = []
        if size is not None:
            pair = sorted(size.groups())
            alike = [name for name in same_unit
                     if (other := _SIZE.search(_key(name))) is not None and sorted(other.groups()) == pair]
        alike += [name for name in _close(_key(item["name"]), {_key(n): n for n in same_unit}, 0.85)
                  if name not in alike]
        found.append((index, written, Match(None, tuple(alike[:MAX_SIMILAR]))))
    return found


# One recommendation at a time per person, kept in memory only.

@dataclass
class Ready:
    """Show the existing preview of `form` with [Jalankan] [Batal]."""
    kind: str
    form: str
    extra: object
    header: str


@dataclass
class Step:
    replies: list = field(default_factory=list)
    ready: Ready = None
    reread: str = None    # read the photo again as this kind, then call start(..., forced=True)
    extra: object = None


class Recommender:
    def __init__(self, transactions, clock=time.monotonic):
        self._transactions = transactions
        self._pending, self._lock, self._clock = {}, threading.Lock(), clock

    def authorized(self, actor):
        """Owner, Admin or Karyawan in a private chat; checked before any reading."""
        if not _private(actor):
            return False
        with self._transactions() as tx:
            return _access(tx, actor.user_id) is not None

    def not_a_paper(self, actor, kind):
        return Step([Reply(actor.chat_id, NOT_A_PAPER.format(kind=KIND_TEXT.get(kind, KIND_TEXT["lainnya"])))])

    def start(self, actor, kind, form, extra=None, forced=False):
        """The next step for a paper read from a photo: a question, or a ready recommendation."""
        if kind not in PAPERS:
            return self.not_a_paper(actor, kind)
        if not _private(actor):
            return Step([Reply(actor.chat_id, DENIED)] if type(getattr(actor, "chat_id", None)) is int else [])
        self.forget(actor)  # a new photo ends any question still open for an older one
        state = dict(user=actor.user_id, chat=actor.chat_id, kind=kind, form=form, extra=extra,
                     forced=forced, kept=set(), options=[])
        return self._next(actor, state)

    def forget(self, actor):
        """Drop this person's open question, so an older photo's button no longer works."""
        with self._lock:
            self._pending = {key: value for key, value in self._pending.items()
                             if value["user"] != getattr(actor, "user_id", None)}

    def press(self, actor, data):
        """A button on a question; None if the data is not ours."""
        match = RUN.fullmatch(data) if type(data) is str else None
        if match is None:
            return None
        if not _private(actor):
            return Step([Reply(actor.chat_id, DENIED)] if type(getattr(actor, "chat_id", None)) is int else [])
        token, choice = match.groups()
        with self._lock:
            state = self._pending.get(token)
            if (state is None or (state["user"], state["chat"]) != (actor.user_id, actor.chat_id)
                    or state["deadline"] <= self._clock()):
                self._pending.pop(token, None)
                return Step([Reply(actor.chat_id, STALE)])
            del self._pending[token]  # pressed once: a double tap never runs twice
        if choice == "x":
            return Step([Reply(actor.chat_id, CANCELLED)])
        options = state["options"]
        if int(choice) >= len(options):
            return Step([Reply(actor.chat_id, STALE)])
        what = options[int(choice)]
        if what[0] == "kind":
            return Step([Reply(actor.chat_id, f"Baik, foto dibaca ulang sebagai {KIND_TEXT[what[1]]}…")],
                        reread=what[1], extra=state["extra"])
        if what[0] == "keep_kind":
            state["forced"] = True
        elif what[0] == "party":
            state["form"] = with_party(state["form"], state["kind"], what[1])
        elif what[0] == "keep_party":
            state["kept"].add(("party",))
        elif what[0] == "item":
            state["form"] = with_item(state["form"], what[1], what[2])
        elif what[0] == "keep_item":
            state["kept"].add(("item", what[1]))
        return self._next(actor, state)

    # The checks, in order: the party's list, then each item.

    def _next(self, actor, state):
        # Every look at the lists (also a supplier's known spellings) inside one transaction.
        with self._transactions() as tx:
            if _access(tx, actor.user_id) is None:
                return Step([Reply(actor.chat_id, DENIED)])
            return self._decide(actor, state, self._lists(tx, state["kind"]))

    def _decide(self, actor, state, lists):
        kind, form = state["kind"], state["form"]
        party = party_name(form, kind)
        if not party:
            notes = [f"{PARTY_LABEL[kind]} tidak terbaca di foto; periksa di pratinjau."]
            return self._items(actor, state, lists, None, notes)
        # A customer may be written 'Nama (Kota)'; the town is no part of a supplier name.
        bare = re.sub(r"\s*\([^()]*\)\s*$", "", party) or party
        supplier = match_supplier(bare, lists["find_supplier"], lists["suppliers"])
        customer = match_customer(party, lists["customers"]) if lists["customers"] is not None else Match()
        own, other = (customer, supplier) if kind == NOTA else (supplier, customer)
        if other.exact is not None and not state["forced"]:
            return self._ask_kind(actor, state, party, own, other)
        if own.exact is None and ("party",) not in state["kept"]:
            return self._ask_party(actor, state, party, own)
        notes = []
        if own.exact is not None:
            notes.append(f"{PARTY_LABEL[kind]} {own.exact} cocok dengan daftar {PARTY_LABEL[kind].lower()}.")
            if _key(own.exact) != _key(party) and kind == NOTA:
                state["form"] = with_party(form, kind, own.exact)
        else:
            notes.append(f"{PARTY_LABEL[kind]} {_quote(party)} dicatat sebagai supplier baru; "
                         "bot menanyakannya lagi saat menyimpan.")
        return self._items(actor, state, lists, own.exact, notes)

    def _items(self, actor, state, lists, party, notes):
        kind, form = state["kind"], state["form"]
        if kind == NOTA:
            for index, written in item_lines(form):
                found = match_product(written, lists["products"])
                if found.exact is not None:
                    if found.exact != written:
                        state["form"] = form = with_item(form, index, found.exact)
                    continue
                return self._ask_item(actor, state, index, written, found, keep=False)
            notes.append("Semua produk cocok dengan daftar produk.")
        elif kind == SURAT_JALAN:
            new = []
            for index, written, found in material_matches(form, lists["stock"]):
                if found.exact is not None or ("item", index) in state["kept"]:
                    if found.exact is None:
                        new.append(written)
                    continue
                if found.similar:
                    return self._ask_item(actor, state, index, written, found, keep=True)
                new.append(written)
            if new:
                notes.append("Bahan baru (belum ada di stok): " + ", ".join(_quote(n) for n in new) + ".")
            else:
                notes.append("Semua bahan cocok dengan daftar stok.")
        header = "\n".join([f"💡 Rekomendasi: {ACTION_TEXT[kind]}."] + notes
                           + ["Periksa di bawah. Tekan Jalankan untuk mencatat, atau Batal. "
                              "Belum ada yang tersimpan."])
        return Step(ready=Ready(kind, state["form"], state["extra"], header))

    @staticmethod
    def _lists(tx, kind):
        sales = tx.sales_ready()
        lists = {
            "customers": tx.customers() if sales else None,
            "products": tx.products() if kind == NOTA else [],
            "stock": tx.stock() if kind == SURAT_JALAN else [],
        }
        # Last: before migration 0013 there is no supplier list yet (the failed read ends the work here).
        try:
            lists.update(suppliers=tx.suppliers(), find_supplier=tx.find_supplier)
        except Exception:
            lists.update(suppliers=[], find_supplier=lambda _name: None)
        return lists

    # Questions.

    def _ask(self, actor, state, text, options):
        """Keep the state under a new token; buttons are the options, then Batal."""
        token = secrets.token_hex(8)
        state = dict(state, options=[what for _, what in options])
        with self._lock:
            now = self._clock()
            self._pending = {key: value for key, value in self._pending.items()
                             if value["deadline"] > now and value["user"] != actor.user_id}
            if len(self._pending) >= MAX_PENDING:
                oldest = min(self._pending, key=lambda key: self._pending[key]["deadline"])
                del self._pending[oldest]
            self._pending[token] = dict(state, deadline=now + KEEP_SECONDS)
        buttons = tuple((label[:40], f"rk:{token}:{number}") for number, (label, _) in enumerate(options))
        rows = tuple((button,) for button in buttons) + ((("❌ Batal", f"rk:{token}:x"),),)
        return Step([Reply(actor.chat_id, text, rows)])

    def _ask_kind(self, actor, state, party, own, other):
        kind = state["kind"]
        other_kind = SURAT_JALAN if kind == NOTA else NOTA
        both = own.exact is not None
        text = (f"❓ Foto terbaca sebagai {KIND_TEXT[kind]}. Nama {_quote(party)} "
                + (f"ada di daftar {PARTY_LABEL[kind].lower()} dan juga di daftar "
                   f"{PARTY_LABEL[other_kind].lower()}." if both else
                   f"tidak ada di daftar {PARTY_LABEL[kind].lower()}, tetapi ada di daftar "
                   f"{PARTY_LABEL[other_kind].lower()} ({other.exact}).")
                + "\nMau dicatat sebagai apa? Belum ada yang tersimpan.")
        # The first button keeps this kind (the name is then checked on its own list),
        # the second reads the photo again as the other kind.
        options = [(ACTION_BUTTON[kind], ("keep_kind",)), (ACTION_BUTTON[other_kind], ("kind", other_kind))]
        return self._ask(actor, state, text, options)

    def _ask_party(self, actor, state, party, found):
        kind = state["kind"]
        label = PARTY_LABEL[kind].lower()
        lines = [f"❓ {PARTY_LABEL[kind]} {_quote(party)} tidak ada di daftar {label}."]
        options = [("= " + name, ("party", name)) for name in found.similar]
        if found.similar:
            lines.append("Nama yang mirip: " + ", ".join(found.similar) + ". Pilih yang benar.")
        if kind == NOTA:
            lines.append("Pelanggan harus terdaftar dulu. Bila belum ada, tekan Batal lalu ketik: catat pelanggan.")
        else:
            options.append(("➕ Supplier baru", ("keep_party",)))
            lines.append("Atau tetap catat sebagai supplier baru.")
        lines.append("Belum ada yang tersimpan.")
        return self._ask(actor, state, "\n".join(lines), options)

    def _ask_item(self, actor, state, index, written, found, keep):
        kind = state["kind"]
        what = "produk" if kind == NOTA else "bahan"
        listed = "daftar produk" if kind == NOTA else "stok"
        lines = [f"❓ {what.capitalize()} {_quote(written)} tidak ada di {listed}."]
        options = [("= " + name, ("item", index, name)) for name in found.similar]
        if found.similar:
            lines.append("Nama yang mirip: " + ", ".join(found.similar) + ". Pilih yang benar.")
        if keep:
            options.append(("➕ Bahan baru", ("keep_item", index)))
            lines.append("Atau tetap catat sebagai bahan baru.")
        else:
            lines.append("Bila produknya belum ada, tekan Batal lalu daftarkan dulu (ketik: produk).")
        lines.append("Belum ada yang tersimpan.")
        return self._ask(actor, state, "\n".join(lines), options)
