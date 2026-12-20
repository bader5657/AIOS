"""Keuangan: bukti transfer dari foto (docs/business/keuangan.md, bagian "Bukti transfer dari foto").

The Owner sends a photo of a transfer receipt (money in or out) with the
caption `bukti transfer`. The photo is read by the local AI on this server
only (Ollama; never Claude, AI Router or any other outside service: Owner
decisions 2026-12-11 and 2026-12-15). This module turns that reading into a
recommendation with the buttons Ya / Ubah / Batal:

- money in from a sender that matches a registered customer: a payment of
  that customer's order that still has an amount owed (`bayar P-7 ...`);
- money out to a recipient that matches a registered supplier: keluar,
  category bahan baku;
- any other money out: the bot asks, offering the business costs and
  lain-lain;
- nothing matches, or the direction is unclear: the bot asks and offers the
  choices. It never guesses.

Nothing is saved before a button is pressed. A press runs the existing typed
command (`masuk`, `keluar` or `bayar P-...`) through the existing Finance or
Sales service, so permissions, warnings, the Admin-to-Owner notice and
`batal uang K-...` stay exactly as for a typed command. Names and amounts
read from the photo stay on this server: they are shown to the person who
sent the photo and never written to the journal.

Memori pilihan for names (docs/business/memori_pilihan.md, Owner decisions
2026-12-16): the same table as Admin usaha (migration 0031, kinds pelanggan
and supplier). When the sender of money in is remembered as a pelanggan, or
the recipient of money out as a supplier, the bot first asks "Saya ingat:
<nama> adalah pelanggan. Pakai ini?" with [Ya] [Ubah]; Ya uses the memory
for the recommendation, Ubah keeps the reading as read. After a transfer is
recorded as a customer payment or penjualan (pelanggan) or as bahan baku
(supplier), and the name was not already a registered name, the Owner is
asked whether to remember it; only a Ya press stores it. Only the name is
stored: never the amount, account number or address.
"""
from dataclasses import dataclass, field, replace as _replace
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
import re
import secrets
import time

from core.app.business_members import DENIED, Reply, _private
from core.app.choice_memory import NAME_KINDS, key as memory_key, refusal as memory_refusal
from core.app.finance import MAX_AMOUNT, OTHER, WIB, Wallet, _key, rupiah
from core.app.goods_receipt import _access
from core.app.goods_receipt_photo import MAX_UNCLEAR, _date, _text
from core.app.sales import order_code, owed
from core.app.supplier_match import core_name

NOT_READY = "Keuangan belum dipasang di server (migrasi 0028)."
ONLY_DECIDERS = "Bukti transfer dicatat oleh Owner atau Admin."
PREVIEW_SECONDS = 60 * 60
MAX_PREVIEWS = 30
MAX_ORDERS = 20  # open orders offered as buttons; more are named so they can be typed
NOTE = "bukti transfer"
HOW = ("Bukti transfer dari foto:\n"
       "- Kirim foto bukti transfer (masuk atau keluar) dengan keterangan: bukti transfer\n"
       "  atau balas foto yang sudah terkirim dengan: bukti transfer\n"
       "- Keterangan pemasukan atau pengeluaran: bot mengikuti arah itu, tidak menebak.\n"
       "- Foto dibaca AI lokal di server saja (tidak dikirim ke AI luar). Bisa sampai 10 menit.\n"
       "- Bot memberi usulan: pemasukan atau pengeluaran, dengan kategorinya.\n"
       "- Tekan Ya untuk mencatat, Ubah untuk memilih yang lain, atau Batal.\n"
       "- Tidak ada yang dicatat sebelum tombol ditekan. Salah catat: batal uang K-<nomor>.")

# y / u / w / b / <index>: a recommendation; m / k: a remembered name, used (Ya) or kept as read (Ubah).
_CALLBACK = re.compile(r"fbt:(?P<token>[0-9a-f]{12}):(?P<action>y|u|w|b|m|k|[0-9]{1,2})")
_REQUESTS = ("bukti transfer", "bukti tf", "catat transfer")
# Owner 2026-12-14: the caption may say the direction itself; the bot then follows it and never guesses it.
_DIRECTED = {"pemasukan": "IN", "pengeluaran": "OUT"}
_COMPANY = re.compile(r"\b(?:pt|cv|ud|tb|toko|bpk|bapak|ibu|sdr|sdri)\b\.?", re.IGNORECASE)
_IN_WORDS = ("masuk", "diterima", "terima", "kredit", "credit", "cr", "in")
_OUT_WORDS = ("keluar", "dikirim", "kirim", "debit", "db", "out")

_TEXT = {"type": "string"}
TRANSFER_READING_SCHEMA = {
    "type": "object",
    "properties": {
        "direction_text": _TEXT,
        "amount_text": _TEXT,
        "date_text": _TEXT,
        "sender_name": _TEXT,
        "recipient_name": _TEXT,
        "note_text": _TEXT,
        "status_text": _TEXT,
        "unclear": {"type": "array", "items": _TEXT},
    },
    "required": ["direction_text", "amount_text", "date_text", "sender_name", "recipient_name", "note_text",
                 "status_text"],
    "additionalProperties": False,
}

TRANSFER_READING_INSTRUCTIONS = (
    "This photo is an Indonesian bank transfer receipt or a bank notification (bukti transfer), for example "
    "from a mobile banking app; it may be a screenshot or a photo of a screen or paper. Copy text exactly as "
    "shown, character by character. Never calculate, convert or guess. "
    "direction_text: 'masuk' only when the paper itself says money came in (e.g. 'Dana Masuk', 'Transfer "
    "Masuk', 'CR', 'Kredit'); 'keluar' only when it says money went out (e.g. 'Transfer Keluar', 'DB', "
    "'Debit'); otherwise empty string. A plain 'Transfer Berhasil' is neither: empty string. "
    "amount_text: the transferred amount exactly as shown, e.g. 'Rp 1.250.000,00' or 'IDR 1,250,000.00'; "
    "never a balance (saldo) or a fee (biaya admin). "
    "date_text: the transaction date exactly as shown, e.g. '14 Des 2026' or '14/12/2026', else empty string. "
    "sender_name: the name of the sender account holder (Dari / Pengirim / Sumber), else empty string. "
    "recipient_name: the name of the recipient account holder (Ke / Penerima / Tujuan), else empty string. "
    "note_text: the transfer message (Berita / Keterangan / Catatan) exactly as shown, else empty string. "
    "status_text: the status shown, e.g. 'Berhasil', 'Gagal', 'Pending', else empty string. "
    "Never copy account numbers, card numbers, reference numbers, phone numbers or balances. "
    "unclear: short notes in Indonesian for text you could not read with certainty, e.g. "
    "'jumlah: 1.250.000 atau 1.350.000'; empty list when clear."
)


def is_photo_request(text):
    """Whether a caption (or a reply to a photo) asks to read a transfer receipt."""
    return type(text) is str and (_key(text) in _REQUESTS or _key(text) in _DIRECTED)


def caption_direction(text):
    """"IN" for `pemasukan`, "OUT" for `pengeluaran`, None for any other caption."""
    return _DIRECTED.get(_key(text)) if type(text) is str else None


def command_kind(text):
    """'help' for the bare command typed without a photo; None for other text. A bare `pemasukan` or
    `pengeluaran` without a photo is left to the other handlers, as before."""
    return "help" if (type(text) is str and (_key(text) in _REQUESTS or _key(text) == "cara bukti transfer")) \
        else None


def is_callback(data):
    return type(data) is str and _CALLBACK.fullmatch(data) is not None


def money(value):
    """Whole rupiah from 'Rp 1.250.000,00', 'IDR 1,250,000.00', 'Rp1.250.000' or '1250000'; None if unreadable.
    Cents are rounded half up to whole rupiah, as the e-Statement import does."""
    text = _text(value, 40).casefold().replace(" ", "")
    text = re.sub(r"^(?:rp\.?|idr)", "", text).rstrip("-").rstrip(",.")
    cents = Decimal(0)
    match = re.fullmatch(r"(?P<whole>[0-9][0-9.,]*?)[.,](?P<cents>[0-9]{2})", text)
    if match and re.fullmatch(r"[0-9]{1,3}(?:([.,])[0-9]{3})*|[0-9]+", match["whole"]):
        separator = re.search(r"[.,]", match["whole"])
        cut = text[len(match["whole"])]
        if separator is None or separator.group(0) != cut:
            text, cents = match["whole"], Decimal(match["cents"]) / 100
    if re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{3})+|[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+", text) is None:
        return None
    try:
        value = (Decimal(re.sub(r"[.,]", "", text)) + cents).quantize(Decimal(1), ROUND_HALF_UP)
    except InvalidOperation:
        return None
    return value if 0 < value <= MAX_AMOUNT else None


def _direction_word(value):
    words = set(_key(re.sub(r"[^0-9A-Za-z]+", " ", _text(value, 40))).split())
    found_in, found_out = bool(words & set(_IN_WORDS)), bool(words & set(_OUT_WORDS))
    if found_in == found_out:
        return None
    return "IN" if found_in else "OUT"


@dataclass(frozen=True)
class Proof:
    """What the local AI copied from the receipt, checked and cleaned."""
    amount: Decimal  # None when unreadable
    day: object  # date or None
    sender: str
    recipient: str
    note: str
    direction: str  # "IN", "OUT" or None: what the paper itself says
    failed: bool  # the receipt says Gagal / Pending
    unclear: tuple = ()


def proof_from_reading(reading):
    """A Proof from the reader's dict; ValueError when it is not a reading at all."""
    if type(reading) is not dict:
        raise ValueError("unexpected reading")
    when = _date(reading.get("date_text"))
    day = datetime.strptime(when, "%d-%m-%Y").date() if when else None
    status = _key(_text(reading.get("status_text"), 40))
    unclear = reading.get("unclear")
    unclear = [_text(note, 60) for note in unclear[:MAX_UNCLEAR]] if type(unclear) is list else []
    return Proof(money(reading.get("amount_text")), day, _text(reading.get("sender_name"), 80),
                 _text(reading.get("recipient_name"), 80), _text(reading.get("note_text"), 80),
                 _direction_word(reading.get("direction_text")),
                 any(word in status for word in ("gagal", "pending", "ditolak", "dibatalkan")),
                 tuple(note for note in unclear if note))


def _words(text):
    return f" {_key(re.sub(r'[^0-9A-Za-z]+', ' ', _COMPANY.sub(' ', text)))} "


def same_name(read, registered):
    """Whether a name read from a receipt is a registered name: the same letters without PT / CV / Bpk, or
    the registered name as whole words (at least four letters) in the read one. Banks often cut or
    upper-case names, so the read name may also be the start of the registered one."""
    if not read or not registered:
        return False
    read_core, known_core = core_name(_COMPANY.sub(" ", read)), core_name(_COMPANY.sub(" ", registered))
    if len(read_core) < 4 or len(known_core) < 4:
        return False
    if read_core == known_core:
        return True
    known, seen = _words(registered), _words(read)
    if len(known.strip().replace(" ", "")) >= 4 and known in seen:
        return True
    # "BUDI SANTOSO" read as "BUDI SANTOS" (cut by the bank): at least two whole words and a prefix.
    return len(seen.split()) >= 2 and len(read_core) >= 8 and known_core.startswith(read_core)


@dataclass(frozen=True)
class Option:
    label: str  # the button
    summary: str  # one line in the preview
    command: str  # the typed command run on Ya
    service: str  # "finance" or "sales"
    kind: str  # "IN" or "OUT"
    category: str = None  # finance options: the category written in the command
    party: str = None  # a registered customer (order payment) or supplier (bahan baku) this option is for


@dataclass(frozen=True)
class Recalled:
    """A remembered name found on a receipt (memori pilihan, kind pelanggan or supplier)."""
    memory_id: int
    read_text: str
    chosen_text: str
    kind: str  # "pelanggan" (the sender) or "supplier" (the recipient)


def _remembered(item):
    """'"NAMA" adalah pelanggan', or with the registered name the Owner chose: '... pelanggan "Nama"'."""
    same = memory_key(item.read_text) == memory_key(item.chosen_text)
    return f"\"{item.read_text}\" adalah {item.kind}" + ("" if same else f" \"{item.chosen_text}\"")


def recall_question(recalled):
    """"Saya ingat: <nama> adalah pelanggan. Pakai ini?" (Owner 2026-12-16)."""
    one = _remembered
    if len(recalled) == 1:
        return f"Saya ingat: {one(recalled[0])}. Pakai ini?"
    return "Saya ingat:\n" + "\n".join(f"- {one(item)}" for item in recalled) + "\nPakai ini?"


@dataclass
class _Recall:
    """A reading waiting for Ya / Ubah on its remembered names."""
    user_id: int
    created: float
    proof: Proof
    caption: str
    recalled: tuple


@dataclass
class _Preview:
    user_id: int
    created: float
    proof: Proof
    wallets: tuple  # Wallet names the person may record to, the chosen one first
    options: list = field(default_factory=list)
    recommended: int = None  # index in options, None: the bot asks
    reason: str = ""
    doubles: tuple = ()  # warnings: this transfer may already be recorded
    remembered: tuple = ()  # Recalled names the person chose to use (Ya)


class TransferProofs:
    def __init__(self, transactions, finance, sales=None, own_names=(), today=None, clock=time.monotonic,
                 memory=None):
        """finance / sales: the existing services whose typed commands a press runs.
        own_names: the Owner's own account holder names (runtime.env), never written in code.
        memory: the ChoiceMemory of `ingatan` / `lupa`, to offer remembering a name (optional)."""
        self._transactions = transactions
        self._finance = finance
        self._sales = sales
        self._own = tuple(name for name in own_names if _text(name, 80))
        self._today = today or (lambda: datetime.now(WIB).date())
        self._clock = clock
        self._previews = {}
        self._recalls = {}  # token -> _Recall
        self._memory = memory

    # Text.

    def handle(self, actor, text):
        if command_kind(text) is None:
            return None
        if not _private(actor):
            chat = getattr(actor, "chat_id", None)
            return [Reply(chat, DENIED)] if type(chat) is int else []
        return [Reply(actor.chat_id, HOW)]

    def authorized(self, actor):
        """None when the person may send a receipt to read, else the refusal; checked before any download."""
        if not _private(actor):
            return DENIED
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None:
                return DENIED
            if access[0] not in ("owner", "admin"):
                return ONLY_DECIDERS
            if not tx.finance_ready():
                return NOT_READY
        return None

    # Reading -> recommendation.

    def prepare(self, actor, reading, caption=None):
        """Replies for a reading: the recommendation with Ya / Ubah / Batal, or a question with choices.
        caption `pemasukan` / `pengeluaran` fixes the direction (Owner 2026-12-14)."""
        refusal = self.authorized(actor)
        if refusal:
            return [Reply(actor.chat_id, refusal)]
        proof = proof_from_reading(reading)
        if proof.amount is None:
            return [Reply(actor.chat_id, "Jumlah transfer tidak terbaca dari foto. Tidak ada yang dicatat.\n"
                                         "Foto ulang lebih jelas, atau ketik sendiri, mis. "
                                         "\"keluar 850rb listrik dari Bank\" atau \"bayar P-7 5.000.000 transfer\".")]
        recalled = self._recall(proof, caption_direction(caption))
        if recalled:
            self._forget_old()
            token = secrets.token_hex(6)
            self._recalls[token] = _Recall(actor.user_id, self._clock(), proof, caption, tuple(recalled))
            return [Reply(actor.chat_id, recall_question(recalled),
                          ((("✅ Ya", f"fbt:{token}:m"), ("✏️ Ubah", f"fbt:{token}:k")),))]
        return self._propose(actor, proof, caption)

    def _recall(self, proof, forced):
        """Remembered names on this receipt: the sender as pelanggan (money in), the recipient as supplier
        (money out). [] when none, before migration 0031, or when the memory cannot be read: a memory is a
        help, the reading goes on without it."""
        wanted = []
        if forced in (None, "IN") and proof.sender and not self._own_name(proof.sender):
            wanted.append((proof.sender, "pelanggan"))
        if forced in (None, "OUT") and proof.recipient and not self._own_name(proof.recipient):
            wanted.append((proof.recipient, "supplier"))
        if not wanted:
            return []
        try:
            with self._transactions() as tx:
                if not tx.choice_memory_ready():
                    return []
                rows = {(row[2], row[4]): row for row in tx.choice_memories() if row[4] in NAME_KINDS}
        except Exception:
            return []
        found = []
        for name, kind in wanted:
            row = rows.get((memory_key(name), kind))
            if row is not None:
                found.append(Recalled(row[0], row[1], row[3], kind))
        return found

    def _own_name(self, name):
        return any(same_name(name, own) for own in self._own)

    def _propose(self, actor, proof, caption, remembered=()):
        """The recommendation for a reading (access already checked); remembered: names chosen with Ya."""
        match_proof = proof
        for item in remembered:
            if item.kind == "pelanggan":
                match_proof = _replace(match_proof, sender=item.chosen_text)
            else:
                match_proof = _replace(match_proof, recipient=item.chosen_text)
        kinds = {item.kind for item in remembered}
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            owner = access[0] == "owner"
            wallets = [Wallet(*row) for row in tx.finance_wallets()]
            if not owner:
                wallets = [w for w in wallets if w.kind == "usaha"]
            categories = [name for _, name, side in tx.finance_categories() if side == "usaha"]
            sales = self._sales is not None and tx.sales_ready()
            customers = [(row[0], row[1], row[2]) for row in tx.customers()] if sales else []
            suppliers = [name for _, name in tx.suppliers()]
            direction, reason, matched = self._direction(match_proof, customers, suppliers,
                                                         caption_direction(caption), kinds)
            orders = []
            if matched and direction == "IN":
                for customer_id, _, _ in matched:
                    orders += [s for s in tx.sales_summaries(customer_id) if owed(s) > 0]
                orders.sort(key=lambda s: (s["order_date"], s["number"]))
            doubles = self._doubles(tx, proof, direction)
        preview = _Preview(actor.user_id, self._clock(), proof, tuple(w.name for w in self._wallet_order(wallets)))
        preview.remembered = tuple(remembered)
        doubles += [f"foto dengan jumlah dan tanggal yang sama sedang menunggu jawaban (dikirim {how} menit lalu)"
                    for how in self._waiting_same(actor.user_id, proof)]
        preview.doubles = tuple(doubles)
        self._build(preview, direction, reason, matched, orders, categories, suppliers, kinds)
        if preview.doubles and preview.recommended is not None:
            # A possible double is never one tap away: the person picks it on purpose.
            preview.recommended = None
            preview.reason += "; mungkin sudah tercatat, periksa dulu"
        self._forget_old()
        if len(self._previews) >= MAX_PREVIEWS:
            oldest = min(self._previews, key=lambda t: self._previews[t].created)
            del self._previews[oldest]
        token = secrets.token_hex(6)
        self._previews[token] = preview
        return [self._render(actor, token, preview)]

    def _doubles(self, tx, proof, direction):
        """Warnings for records with the same direction, amount and date (typed, imported or order payments)."""
        day = proof.day or self._today()
        found = []
        for kind in ((direction,) if direction else ("IN", "OUT")):
            numbers = tx.finance_same_entries(kind, proof.amount, day)
            if numbers:
                found.append("sudah ada catatan "
                             + ", ".join(f"K-{n}" for n in numbers[:5])
                             + f" ({'masuk' if kind == 'IN' else 'keluar'}, jumlah dan tanggal sama)")
        if direction in (None, "IN") and self._sales is not None and tx.sales_ready():
            same = [row for row in tx.finance_sales_payments(day, day + timedelta(days=1))
                    if Decimal(row[1]) == proof.amount]
            if same:
                found.append(f"sudah ada {len(same)} pembayaran pesanan dengan jumlah dan tanggal sama")
        return found

    def _waiting_same(self, user_id, proof):
        """Minutes ago of previews still waiting with the same amount and date, from anyone (an Owner and an
        Admin may send the same receipt). An unreadable date counts as today, as in the preview."""
        self._forget_old()
        now, today = self._clock(), self._today()
        return [int((now - p.created) // 60) for p in self._previews.values()
                if p.proof.amount == proof.amount and (p.proof.day or today) == (proof.day or today)]

    def _direction(self, proof, customers, suppliers, forced=None, remembered=()):
        """(direction or None, why, matched customers or suppliers). forced: the caption's direction.
        remembered: "pelanggan" / "supplier" when the sender / recipient is a name the Owner chose to use."""
        if forced is not None:
            proof = _replace(proof, direction=forced)
            customers = customers if forced == "IN" else []
            suppliers = suppliers if forced == "OUT" else []
            remembered = {kind for kind in remembered if kind == ("pelanggan" if forced == "IN" else "supplier")}
            direction, reason, matched = self._direction(proof, customers, suppliers, None, remembered)
            return forced, reason if direction == forced else self._unmatched(proof, forced), \
                matched if direction == forced else []
        own_sender = any(same_name(proof.sender, name) for name in self._own)
        own_recipient = any(same_name(proof.recipient, name) for name in self._own)
        by_name = None
        if own_sender != own_recipient:
            by_name = "OUT" if own_sender else "IN"
        paying = [(cid, name, city) for cid, name, city in customers if same_name(proof.sender, name)]
        paid = [(None, name, None) for name in suppliers if same_name(proof.recipient, name)]
        known_in, known_out = bool(paying) or "pelanggan" in remembered, bool(paid) or "supplier" in remembered
        by_match = "IN" if known_in and not known_out else "OUT" if known_out and not known_in else None
        votes = {v for v in (proof.direction, by_name, by_match) if v is not None}
        if len(votes) > 1:
            return None, "arah transfer di foto tidak sama dengan nama pengirim / penerima", []
        direction = votes.pop() if votes else None
        if direction is None:
            return None, "arah transfer (masuk atau keluar) tidak terbaca", []
        if direction == "IN" and paying:
            return direction, "pengirim cocok dengan pelanggan " + ", ".join(
                f"{n} ({c})" if len(paying) > 1 else n for _, n, c in paying), paying
        if direction == "OUT" and paid:
            return direction, "penerima cocok dengan supplier " + ", ".join(n for _, n, _ in paid), paid
        if direction == "IN" and "pelanggan" in remembered:
            return direction, f"pengirim diingat sebagai pelanggan ({proof.sender}), belum ada di daftar pelanggan", []
        if direction == "OUT" and "supplier" in remembered:
            return direction, f"penerima diingat sebagai supplier ({proof.recipient})", []
        return direction, self._unmatched(proof, direction), []

    @staticmethod
    def _unmatched(proof, direction):
        who = proof.sender if direction == "IN" else proof.recipient
        role = "pelanggan" if direction == "IN" else "supplier"
        side = "pengirim" if direction == "IN" else "penerima"
        return f"{side} tidak cocok dengan {role} terdaftar" if who else f"nama {side} tidak terbaca"

    @staticmethod
    def _wallet_order(wallets):
        """A transfer lands in a bank account: the transfer wallet of order payments, else a campuran one."""
        def rank(wallet):
            return (wallet.sales_method != "transfer", wallet.kind != "campuran", wallet.wallet_id)
        return sorted(wallets, key=rank)

    def _build(self, preview, direction, reason, matched, orders, categories, suppliers, remembered=()):
        """Options for both directions (the read one first, so a misread direction can still be fixed with
        Ubah) and the recommendation, only when a registered customer or supplier matched."""
        preview.reason = reason
        incoming = self._order_options(preview, orders) + [
            self._entry("IN", name, preview) for name in ("penjualan", "modal", OTHER) if name in categories]
        costs = [name for name in categories if name not in ("penjualan", "modal", OTHER, "bahan baku")]
        outgoing = [self._entry("OUT", name, preview) for name in ["bahan baku"] + costs + [OTHER]
                    if name in categories]
        if direction == "OUT" and len(matched) == 1:
            outgoing = [_replace(o, party=matched[0][1]) if o is not None and o.category == "bahan baku" else o
                        for o in outgoing]
        options = outgoing + incoming if direction == "OUT" else incoming + outgoing
        preview.options = [option for option in options if option is not None]
        preview.recommended = None
        # Two customers with the same name (other towns) stay a question: the receipt does not say which.
        if (direction == "IN" and len(matched) == 1 and len(orders) == 1
                and preview.options and preview.options[0].service == "sales"):
            preview.recommended = 0
        elif direction == "OUT" and (matched or "supplier" in remembered):
            preview.recommended = next((i for i, o in enumerate(preview.options)
                                        if o.kind == "OUT" and o.category == "bahan baku"), None)
            if preview.recommended is None:
                preview.reason += "; kategori bahan baku belum ada atau belum ada dompet"
        elif direction == "IN" and not matched and "pelanggan" in remembered:
            # A remembered customer who is not registered (or has no order): money in from a sale.
            preview.recommended = next((i for i, o in enumerate(preview.options)
                                        if o.kind == "IN" and o.category == "penjualan"), None)
            if preview.recommended is None:
                preview.reason += "; kategori penjualan belum ada atau belum ada dompet"
        if direction == "IN" and len(matched) > 1:
            preview.reason += f"; ada {len(matched)} pelanggan dengan nama itu, pilih pesanan yang benar"
        elif direction == "IN" and matched and len(orders) != 1:
            preview.reason += ("; tidak ada pesanan yang masih punya sisa bayar" if not orders
                               else f"; ada {len(orders)} pesanan yang masih punya sisa bayar, pilih salah satu")
        if len(orders) > MAX_ORDERS:
            preview.reason += (f"; {len(orders) - MAX_ORDERS} pesanan lain tidak muncul sebagai tombol, ketik sendiri: "
                               "bayar P-<nomor> <jumlah> transfer")

    def _order_options(self, preview, orders):
        if self._sales is None:
            return []
        day = preview.proof.day or self._today()
        options = []
        towns = len({summary["customer_id"] for summary in orders}) > 1
        for summary in orders[:MAX_ORDERS]:
            code = order_code(summary["number"])
            options.append(Option(f"Bayar {code}" + (f" {summary['city']}" if towns else ""),
                                  f"PEMASUKAN · pembayaran pesanan {code} {summary['customer']} "
                                  + (f"({summary['city']}) " if towns else "") +
                                  f"(sisa {rupiah(owed(summary))})",
                                  f"bayar {code} {int(preview.proof.amount)} transfer {day:%d-%m-%Y}", "sales", "IN",
                                  party=summary["customer"]))
        return options

    def _entry(self, kind, category, preview):
        if not preview.wallets:
            return None
        wallet = preview.wallets[0]
        day = preview.proof.day or self._today()
        verb, word = ("masuk", "ke") if kind == "IN" else ("keluar", "dari")
        title = "PEMASUKAN" if kind == "IN" else "PENGELUARAN"
        return Option(category[:1].upper() + category[1:] if category != OTHER else "Lain-lain",
                      f"{title} · {category} · dompet {wallet}",
                      f"{verb} {int(preview.proof.amount)} {category} {NOTE} {word} {wallet} tgl {day:%d-%m-%Y}",
                      "finance", kind, category)

    def _render(self, actor, token, preview, choosing=False):
        proof = preview.proof
        lines = ["🧾 Bukti transfer (dibaca AI lokal di server; periksa dulu):",
                 f"Jumlah: {rupiah(proof.amount)}",
                 "Tanggal: " + (f"{proof.day:%d-%m-%Y}" if proof.day else
                                f"tidak terbaca, dipakai hari ini ({self._today():%d-%m-%Y})")]
        if proof.sender:
            lines.append(f"Pengirim: {proof.sender}")
        if proof.recipient:
            lines.append(f"Penerima: {proof.recipient}")
        if proof.note:
            lines.append(f"Berita: {proof.note}")
        for item in preview.remembered:
            lines.append(f"🧠 Diingat: {_remembered(item)}")
        warnings = []
        if proof.failed:
            warnings.append("Status di foto: gagal / tertunda. Pastikan transfernya berhasil sebelum dicatat.")
        if proof.unclear:
            warnings.append("Kurang jelas di foto: " + "; ".join(proof.unclear) + ".")
        warnings += [f"Mungkin dobel: {double}." for double in preview.doubles]
        if not preview.wallets:
            warnings.append("Belum ada dompet untuk mencatat masuk / keluar; Owner membuatnya dengan buat dompet.")
        lines += [f"⚠️ {warning}" for warning in warnings]
        buttons = []
        if preview.recommended is not None and not choosing:
            option = preview.options[preview.recommended]
            lines += ["", f"Usulan: {option.summary}", f"Alasan: {preview.reason}.",
                      "Tekan Ya untuk mencatat, Ubah untuk memilih yang lain, atau Batal."]
            row = [("✅ Ya", f"fbt:{token}:y"), ("✏️ Ubah", f"fbt:{token}:u"), ("❌ Batal", f"fbt:{token}:b")]
            buttons.append(tuple(row))
        else:
            ask = "Pilih yang benar:" if choosing else f"Bot belum bisa mengusulkan: {preview.reason}. Ini apa?"
            lines += ["", ask]
            ins = [(i, o) for i, o in enumerate(preview.options) if o.kind == "IN"]
            outs = [(i, o) for i, o in enumerate(preview.options) if o.kind == "OUT"]
            groups = [("Pemasukan", ins), ("Pengeluaran", outs)]
            if preview.options and preview.options[0].kind == "OUT":
                groups.reverse()  # the direction read from the photo first
            for title, group in groups:
                if group:
                    lines.append(f"- {title}: " + ", ".join(o.label for _, o in group))
            for _, group in groups:
                row = []
                for index, option in group:
                    row.append((("⬇️ " if option.kind == "IN" else "⬆️ ") + option.label, f"fbt:{token}:{index}"))
                    if len(row) == 3:
                        buttons.append(tuple(row))
                        row = []
                if row:
                    buttons.append(tuple(row))
            last = [("❌ Batal", f"fbt:{token}:b")]
            if len(preview.wallets) > 1:
                last.insert(0, ("🔁 Dompet lain", f"fbt:{token}:w"))
                lines.append(f"Dompet: {preview.wallets[0]} (ganti dengan Dompet lain).")
            buttons.append(tuple(last))
            lines.append("⬇️ pemasukan, ⬆️ pengeluaran. Tidak ada yang dicatat sebelum dipilih.")
        return Reply(actor.chat_id, "\n".join(lines), tuple(buttons))

    # Buttons.

    def _forget_old(self):
        now = self._clock()
        for token in [t for t, p in self._previews.items() if now - p.created > PREVIEW_SECONDS]:
            del self._previews[token]
        for token in [t for t, p in self._recalls.items() if now - p.created > PREVIEW_SECONDS]:
            del self._recalls[token]
        while len(self._recalls) > MAX_PREVIEWS:
            del self._recalls[min(self._recalls, key=lambda t: self._recalls[t].created)]

    def press(self, actor, data):
        match = _CALLBACK.fullmatch(data) if type(data) is str else None
        if match is None or not _private(actor):
            return [Reply(actor.chat_id, DENIED)] if type(getattr(actor, "chat_id", None)) is int else []
        self._forget_old()
        token, action = match["token"], match["action"]
        if action in ("m", "k"):
            return self._press_recall(actor, token, action == "m")
        preview = self._previews.get(token)
        if preview is None or preview.user_id != actor.user_id:
            return [Reply(actor.chat_id, "Usulan ini sudah tidak berlaku (lewat 1 jam, bot dimulai ulang, atau "
                                         "sudah dipilih). Kirim lagi fotonya.")]
        if action == "b":
            del self._previews[token]
            return [Reply(actor.chat_id, "Dibatalkan. Tidak ada yang dicatat.")]
        if action == "u":
            return [self._render(actor, token, preview, choosing=True)]
        if action == "w":
            preview.wallets = preview.wallets[1:] + preview.wallets[:1]
            preview.options = [self._rewallet(option, preview) for option in preview.options]
            return [self._render(actor, token, preview, choosing=True)]
        index = preview.recommended if action == "y" else int(action)
        if index is None or not 0 <= index < len(preview.options):
            return [Reply(actor.chat_id, "Pilihan itu tidak ada. Tekan Ubah untuk melihat pilihannya.")]
        option = preview.options[index]
        del self._previews[token]
        service = self._sales if option.service == "sales" else self._finance
        try:
            replies = list(service.handle(actor, option.command) or [])
        except Exception:
            self._previews[token] = preview  # nothing was saved: the buttons still work
            raise
        # A typed command that saved answers with ✅ first; any other answer (a refusal, a cancelled order)
        # saved nothing, so the choices stay usable and nothing is called recorded.
        if replies and replies[0].text.startswith("✅"):
            return [Reply(actor.chat_id, f"Dicatat dengan perintah: {option.command}")] + replies + \
                self._offer_name(actor, preview, option)
        self._previews[token] = preview
        return [Reply(actor.chat_id, f"Belum tercatat. Perintah yang dicoba: {option.command}")] + replies + [
            self._render(actor, token, preview, choosing=True)]

    def _rewallet(self, option, preview):
        if option.service != "finance":
            return option
        entry = self._entry(option.kind, option.category, preview)
        return entry if entry is None else _replace(entry, party=option.party)

    def _press_recall(self, actor, token, use):
        """Ya: the remembered names are used for the recommendation (and counted); Ubah: the reading as read."""
        pending = self._recalls.get(token)
        if pending is None or pending.user_id != actor.user_id:
            return [Reply(actor.chat_id, "Usulan ini sudah tidak berlaku (lewat 1 jam, bot dimulai ulang, atau "
                                         "sudah dipilih). Kirim lagi fotonya.")]
        del self._recalls[token]
        try:
            refusal = self.authorized(actor)
            if refusal:
                return [Reply(actor.chat_id, refusal)]
            if not use:
                return [Reply(actor.chat_id, "Baik, ingatan tidak dipakai; nama tetap seperti terbaca.")] + \
                    self._propose(actor, pending.proof, pending.caption)
            replies = self._propose(actor, pending.proof, pending.caption, pending.recalled)
        except Exception:
            self._recalls[token] = pending  # nothing was saved: Ya / Ubah still work
            raise
        try:
            with self._transactions() as tx:
                if tx.choice_memory_ready():
                    tx.use_choice_memories([item.memory_id for item in pending.recalled])
        except Exception:
            pass  # only the count; the recommendation goes on
        return replies

    def _offer_name(self, actor, preview, option):
        """After a recorded transfer: ask the Owner whether to remember the sender as pelanggan (order payment
        or penjualan) or the recipient as supplier (bahan baku). Not when the name already matched a
        registered name by itself, nor when the same memory was just used. Only the name, never the amount."""
        if self._memory is None:
            return []
        if option.kind == "IN" and (option.service == "sales" or option.category == "penjualan"):
            read, kind = preview.proof.sender, "pelanggan"
        elif option.kind == "OUT" and option.category == "bahan baku":
            read, kind = preview.proof.recipient, "supplier"
        else:
            return []
        if not read or self._own_name(read) or memory_refusal(read):
            return []
        if option.party and same_name(read, option.party):
            return []  # the registered name was found without help
        used = next((item for item in preview.remembered if item.kind == kind), None)
        chosen = option.party or (used.chosen_text if used else read)
        if used is not None and memory_key(used.chosen_text) == memory_key(chosen):
            return []  # just used as remembered
        try:
            return list(self._memory.offer_name(actor, read, chosen, kind))
        except Exception:
            return []  # the transfer itself is recorded; the offer is a help

