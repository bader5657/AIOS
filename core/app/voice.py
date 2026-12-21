"""Perintah suara (Masukan I3, docs/business/perintah_suara.md).

A voice message from the Owner or an Admin is turned into text on this server (Whisper, local AI only: the
sound never leaves the server) and then runs exactly like the same sentence typed. One way only: the answer
stays written. Nothing is saved by hearing alone; every saving command still shows its preview with Simpan.
"""
import re
import threading

from core.app.business_members import DENIED, _private
from core.app.goods_receipt import _access

MAX_SECONDS = 120
MAX_BYTES = 10 * 1024 * 1024
MAX_TEXT = 500
DECIDERS = {"owner", "admin"}
# Words of this business, so Whisper writes "stok kardus", not "Stock Cardus".
HINT = ("Perintah usaha kardus: catat pengeluaran, catat pemasukan, stok, stok kardus, barang masuk, catat po, "
        "sisa po, pesanan, nota, bayar, piutang, supplier, pelanggan, lembar, ukuran, kodi, ikat.")

LISTENING = "🎤 Mendengarkan pesan suara… (beberapa detik, tidak perlu kirim ulang)"
HEARD = "🎤 Terdengar: «{text}»"
NOTHING = "🎤 Tidak ada kata yang terdengar. Rekam lagi lebih dekat ke HP, atau ketik perintahnya."
TOO_LONG = "🎤 Pesan suara paling lama 2 menit. Ucapkan satu perintah saja, lalu kirim."
TOO_LARGE = "🎤 Berkas suara lebih dari 10 MB. Rekam yang lebih pendek."
UNREADABLE = ("🎤 Suara tidak bisa dibuka. Rekam lagi, atau kirim berkas suara .ogg, .m4a, .mp3, .webm, "
              "atau .wav.")
NOT_INSTALLED = "🎤 Perintah suara belum dipasang di server. Untuk sekarang ketik perintahnya."
ONLY_DECIDERS = "🎤 Perintah suara hanya untuk Owner dan Admin."
NOT_UNDERSTOOD = ("🎤 Perintah itu belum dimengerti. Ucapkan seperti perintah ketik, mis. \"stok\", "
                  "\"sisa po\", atau \"catat pengeluaran 50 ribu bensin\".")

_SPACE = re.compile(r"\s+")


class VoiceError(Exception):
    """The sound could not be heard; the message is the answer for the person."""


def clean(text):
    """Whisper's text as a typed line: one line, no closing full stop (commands like "stok." read as "stok")."""
    line = _SPACE.sub(" ", str(text or "")).strip()
    line = re.sub(r"[.!。]+$", "", line).strip()
    return line[:MAX_TEXT]


class Voice:
    """`engine(data)` is the speech-to-text model: bytes of a sound file -> text (raises VoiceError)."""

    def __init__(self, transactions, engine):
        self._transactions, self._engine = transactions, engine
        # One voice at a time: the model runs on the server's CPU.
        self._lock = threading.Lock()

    def allowed(self, actor):
        """None when this person may speak commands, else the refusal text."""
        if not _private(actor):
            return DENIED
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
        if access is None:
            return DENIED
        if access[0] not in DECIDERS:
            return ONLY_DECIDERS
        return None

    def hear(self, data):
        """The spoken sentence as text ("" when nothing was said); VoiceError with the answer otherwise."""
        if not data:
            raise VoiceError(UNREADABLE)
        if len(data) > MAX_BYTES:
            raise VoiceError(TOO_LARGE)
        with self._lock:
            return clean(self._engine(bytes(data)))
