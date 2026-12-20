"""Pengenal jenis foto (rencana Q1, docs/business/pengenal_jenis_foto.md).

A photo sent WITHOUT a caption is looked at by the local AI on this server
(Ollama) only: its kind is not known yet, and it may be a bank transfer or a
bank statement, which must never leave the server (Owner 2026-12-15). The
model only names the kind from the title and the shape of the paper. The bot
then shows its guess with Ya / Ubah / Batal (Owner decision 1). After Ya the
photo goes to the reader that already exists for that kind, as if it had
been sent with that caption, so the reading still ends in a preview with
Simpan / Batal. Nothing is saved because of a guess.

When the model is not sure, or answers "other", the bot asks and offers the
kinds as choices (Owner decision 3); it never guesses. Guesses are not
recorded to improve the classifier (not approved).

Maksud Anda (rencana Q2, docs/business/rekomendasi_tindakan.md): after Ya or
a chosen kind, a surat jalan, nota or PO is not read at once. When one
existing command fits (surat jalan -> barang masuk, PO -> catat po) the bot
shows it as the Otak's "Maksud Anda" with [Jalankan] / [Batal]; when more
than one could be meant (nota: pesanan or nota tunai) it asks with at most 4
buttons, Batal included, and never guesses. Those buttons last 10 minutes,
are used once, work only for the person who sent the photo, and the role is
checked again when pressed. [Jalankan] hands back the existing caption, so
the photo goes down the same path as before. Bukti transfer and mutasi bank
get no [Jalankan]: they keep their Q1 path.
"""
from dataclasses import dataclass
import re
import secrets
import threading
import time

from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import _access
from core.app.goods_receipt_photo import _text

PREVIEW_SECONDS = 60 * 60
MAX_PENDING = 30

# code: (name shown, caption that starts the existing reader, or None)
KINDS = {
    "sj": ("surat jalan (barang masuk)", "barang masuk"),
    "nota": ("nota penjualan (pesanan)", "baca nota"),
    "po": ("PO (pesanan ke supplier)", "catat po"),
    "tf": ("bukti transfer", "bukti transfer"),
    "mutasi": ("mutasi bank", None),
}
_MODEL_KINDS = {"surat_jalan": "sj", "nota_penjualan": "nota", "po": "po", "bukti_transfer": "tf",
                "mutasi_bank": "mutasi", "lainnya": None}
STATEMENT_ANSWER = ("Mutasi bank tidak dibaca dari foto. Untuk riwayat rekening: ketik impor bank, lalu kirim PDF "
                    "e-Statement-nya. Foto ini tidak disimpan dan tidak dicatat.")
_CALLBACK = re.compile(r"fq:(?P<token>[0-9a-f]{12}):(?P<action>y|u|b|sj|nota|po|tf|mutasi)")

# Maksud Anda (rencana Q2): kind -> ((caption of the existing command, what it does), ...).
# One entry: a clear intent with Jalankan / Batal. Several: a question. Kinds not here
# (bukti transfer, mutasi bank) get no Jalankan.
INTENTS = {
    "sj": (("barang masuk", "catat barang masuk dari surat jalan ini (stok bahan bertambah)"),),
    "po": (("catat po", "catat PO pembelian dari foto ini"),),
    "nota": (("baca nota", "🧾 Pesanan (baca nota)"), ("jual langsung", "💵 Nota tunai (jual langsung)")),
}
INTENT_SECONDS = 10 * 60
MAX_CHOICES = 4  # buttons in a Maksud question, Batal included (Owner)
_INTENT = re.compile(r"fm:(?P<token>[0-9a-f]{16}):(?P<choice>[0-9]|x)")
INTENT_STALE = "Tombol ini sudah tidak berlaku (lebih dari 10 menit atau sudah dipakai). Kirim lagi fotonya."
INTENT_CANCELLED = "Dibatalkan. Foto tidak dibaca dan tidak dicatat."

PHOTO_KIND_SCHEMA = {
    "type": "object",
    "properties": {
        "kind": {"type": "string", "enum": list(_MODEL_KINDS)},
        "title_text": {"type": "string"},
        "sure": {"type": "boolean"},
    },
    "required": ["kind", "title_text", "sure"],
    "additionalProperties": False,
}

PHOTO_KIND_INSTRUCTIONS = (
    "Look at this photo from a small Indonesian box and corrugated sheet business and say only what kind of "
    "paper or screen it is. Do not copy names, amounts, account numbers or any other content. "
    "kind: 'surat_jalan' for a printed delivery note (title like 'SURAT JALAN', columns Banyaknya and Nama "
    "Barang, from a supplier); 'nota_penjualan' for a sales nota, often handwritten (title like 'NOTA', "
    "'Kepada Yth', columns Banyaknya, Nama Barang, Harga, Jumlah); 'po' for a purchase order form (title like "
    "'PURCHASE ORDER' or 'PO'); 'bukti_transfer' for one bank transfer receipt or notification, often a phone "
    "screenshot (words like 'Transfer Berhasil', 'Dana Masuk', 'Penerima', 'Nominal'); 'mutasi_bank' for a "
    "list of many bank transactions with a balance column (words like 'Mutasi Rekening', 'Saldo', 'CR', "
    "'DB'); 'lainnya' for anything else. "
    "title_text: the main title word printed on it, at most 5 words, e.g. 'SURAT JALAN', else empty string. "
    "sure: true only when the title or layout clearly shows the kind; false when unsure."
)


def is_callback(data):
    return type(data) is str and (_CALLBACK.fullmatch(data) is not None or _INTENT.fullmatch(data) is not None)


def intent_reply(chat_id, kind, token):
    """The Maksud Anda message for a confirmed kind: Jalankan / Batal, or a question."""
    options = INTENTS[kind]
    if len(options) == 1:
        caption, meaning = options[0]
        text = (f"🧠 Maksud Anda:\n{caption}\n({meaning})\n\n"
                "Tekan Jalankan bila benar, atau Batal. Hasil bacaan tampil dulu sebagai pratinjau; "
                "belum ada yang dicatat. Tombol berlaku 10 menit.")
        return Reply(chat_id, text, ((("✅ Jalankan", f"fm:{token}:0"), ("❌ Batal", f"fm:{token}:x")),))
    rows = tuple(((meaning, f"fm:{token}:{number}"),)
                 for number, (_, meaning) in enumerate(options[:MAX_CHOICES - 1]))
    rows += ((("❌ Batal", f"fm:{token}:x"),),)
    text = (f"🧠 Ini {KINDS[kind][0].split(' (')[0]}. Maksud Anda yang mana?\n"
            "Belum ada yang dibaca atau dicatat. Tombol berlaku 10 menit.")
    return Reply(chat_id, text, rows)


@dataclass
class _Pending:
    user_id: int
    created: float
    guess: str  # a KINDS code, or None: the bot asks


@dataclass(frozen=True)
class _Intent:
    user_id: int
    chat_id: int
    deadline: float
    photo: str      # the Q1 token the adapter keeps the photo under
    captions: tuple


class PhotoKinds:
    def __init__(self, transactions, clock=time.monotonic):
        self._transactions = transactions
        self._clock = clock
        self._pending = {}
        self._intents, self._lock = {}, threading.Lock()

    def authorized(self, actor):
        """Whether the person may have a photo looked at: the Owner or an active member, in a private chat.
        Others keep today's behaviour (the photo is archived)."""
        if not _private(actor):
            return False
        with self._transactions() as tx:
            return _access(tx, actor.user_id) is not None

    def guess(self, actor, reading):
        """(token, reply) for a reading of the model; reading None: the model failed, so the bot asks."""
        kind, sure, title = None, False, ""
        if type(reading) is dict:
            kind = _MODEL_KINDS.get(reading.get("kind"))
            sure = reading.get("sure") is True
            title = _text(reading.get("title_text"), 40)
        self._forget_old()
        if len(self._pending) >= MAX_PENDING:
            del self._pending[min(self._pending, key=lambda t: self._pending[t].created)]
        token = secrets.token_hex(6)
        guess = kind if sure else None
        self._pending[token] = _Pending(actor.user_id, self._clock(), guess)
        if guess is not None:
            name = KINDS[guess][0]
            text = (f"📷 Foto ini sepertinya {name}"
                    + (f" (tertulis \"{title}\")" if title else "") + ".\n"
                    + self._what(guess) + "\nTekan Ya, Ubah untuk memilih jenis lain, atau Batal.")
            buttons = ((("✅ Ya", f"fq:{token}:y"), ("✏️ Ubah", f"fq:{token}:u"), ("❌ Batal", f"fq:{token}:b")),)
            return token, Reply(actor.chat_id, text, buttons)
        why = ("Jenis foto ini belum jelas" if reading is not None else "Jenis foto belum bisa dikenali")
        hint = f" (sepertinya {KINDS[kind][0]}, tapi belum yakin)" if kind else ""
        return token, self._choices(actor, token, f"📷 {why}{hint}. Maksud Anda foto ini apa?")

    @staticmethod
    def _what(kind):
        caption = KINDS[kind][1]
        if caption is None:
            return "Mutasi bank tidak dibaca dari foto; Ya memberi cara impor PDF-nya."
        if kind in INTENTS:
            return "Ya: bot menulis Maksud Anda dulu, lalu Anda memilih Jalankan atau Batal."
        return f"Ya: dibaca seperti foto dengan keterangan \"{caption}\", lalu ada pratinjau sebelum disimpan."

    @staticmethod
    def _choices(actor, token, text):
        codes = list(KINDS)
        rows = [tuple((KINDS[code][0].split(" (")[0].capitalize(), f"fq:{token}:{code}") for code in codes[:3]),
                tuple((KINDS[code][0].capitalize(), f"fq:{token}:{code}") for code in codes[3:])
                + (("❌ Batal / bukan semua", f"fq:{token}:b"),)]
        return Reply(actor.chat_id, text + "\nPilih salah satu. Tidak ada yang dibaca atau dicatat sebelum dipilih.",
                     tuple(rows))

    def _forget_old(self):
        now = self._clock()
        for token in [t for t, p in self._pending.items() if now - p.created > PREVIEW_SECONDS]:
            del self._pending[token]

    def press(self, actor, data):
        """(replies, token, caption to run or None). A caption means: read the stored photo with it.

        token: the photo kept under it is no longer needed (or is used now); None keeps it.
        """
        if type(data) is str and _INTENT.fullmatch(data):
            return self._press_intent(actor, _INTENT.fullmatch(data))
        match = _CALLBACK.fullmatch(data) if type(data) is str else None
        if match is None or not _private(actor):
            return ([Reply(actor.chat_id, DENIED)] if type(getattr(actor, "chat_id", None)) is int else []), None, None
        self._forget_old()
        token, action = match["token"], match["action"]
        pending = self._pending.get(token)
        if pending is None or pending.user_id != actor.user_id:
            return [Reply(actor.chat_id, "Pilihan ini sudah tidak berlaku (lewat 1 jam, bot dimulai ulang, atau "
                                         "sudah dipilih). Kirim lagi fotonya.")], None, None
        if action == "u":
            return [self._choices(actor, token, "Pilih jenis foto yang benar:")], None, None
        kind = pending.guess if action == "y" else action
        if kind is None:
            return [self._choices(actor, token, "Pilih jenisnya dulu:")], None, None
        del self._pending[token]
        if action == "b":
            return [Reply(actor.chat_id, "Dibatalkan. Foto tidak dibaca dan tidak dicatat.")], token, None
        caption = KINDS[kind][1]
        if caption is None:
            return [Reply(actor.chat_id, STATEMENT_ANSWER)], token, None
        if kind in INTENTS:
            # The photo stays kept under this token until Jalankan or Batal.
            return [intent_reply(actor.chat_id, kind, self._keep_intent(actor, kind, token))], None, None
        return [], token, caption

    def _keep_intent(self, actor, kind, photo):
        intent = secrets.token_hex(8)
        with self._lock:
            now = self._clock()
            self._intents = {key: value for key, value in self._intents.items() if value.deadline > now}
            while len(self._intents) >= MAX_PENDING:
                del self._intents[min(self._intents, key=lambda key: self._intents[key].deadline)]
            self._intents[intent] = _Intent(actor.user_id, actor.chat_id, now + INTENT_SECONDS, photo,
                                            tuple(caption for caption, _ in INTENTS[kind][:MAX_CHOICES - 1]))
        return intent

    def _press_intent(self, actor, match):
        """Jalankan / a choice / Batal on a Maksud Anda message."""
        token, choice = match["token"], match["choice"]
        with self._lock:
            intent = self._intents.get(token)
            if (intent is None or intent.deadline <= self._clock() or intent.user_id != actor.user_id
                    or intent.chat_id != actor.chat_id
                    or (choice != "x" and int(choice) >= len(intent.captions))):
                return [Reply(actor.chat_id, INTENT_STALE)], None, None
            del self._intents[token]  # used once: a double tap never runs twice
        if choice == "x":
            return [Reply(actor.chat_id, INTENT_CANCELLED)], intent.photo, None
        # The role is checked again now; the reader then checks it once more, as for a typed caption.
        if not self.authorized(actor):
            return [Reply(actor.chat_id, DENIED)], intent.photo, None
        return [], intent.photo, intent.captions[int(choice)]
