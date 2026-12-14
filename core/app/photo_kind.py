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
"""
from dataclasses import dataclass
import re
import secrets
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
STATEMENT_ANSWER = ("Mutasi bank tidak dibaca dari foto. Untuk riwayat rekening: ketik impor bca, lalu kirim PDF "
                    "e-Statement-nya. Foto ini tidak disimpan dan tidak dicatat.")
_CALLBACK = re.compile(r"fq:(?P<token>[0-9a-f]{12}):(?P<action>y|u|b|sj|nota|po|tf|mutasi)")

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
    return type(data) is str and _CALLBACK.fullmatch(data) is not None


@dataclass
class _Pending:
    user_id: int
    created: float
    guess: str  # a KINDS code, or None: the bot asks


class PhotoKinds:
    def __init__(self, transactions, clock=time.monotonic):
        self._transactions = transactions
        self._clock = clock
        self._pending = {}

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
        """(replies, token, caption to run or None). A caption means: read the stored photo with it."""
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
        return [], token, caption
