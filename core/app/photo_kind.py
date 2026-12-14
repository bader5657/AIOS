"""Pengenal jenis foto (rencana Q1a, docs/business/pengenal_jenis_foto.md).

A photo sent WITHOUT a caption is looked at to guess what paper it is:
surat jalan, nota, PO, bukti transfer, mutasi, or tidak jelas. The guess is
shown with [Ya] / [Ubah]; when the model is unsure the bot asks with the list
of kinds instead of guessing. A guess never stores anything and never changes
stock, money or orders.

Rekomendasi (rencana Q2): once the kind is confirmed ([Ya] or a choice from
the list), the bot recommends what to do with the photo. When one existing
command fits (surat jalan -> barang masuk, PO -> catat po) it is shown like
the Otak's "Maksud Anda" with [Jalankan] / [Batal]; when more than one could
be meant it asks with at most 4 choices (never guesses). [Jalankan] runs the
existing command as a reply to the photo, so the existing reader answers with
its own preview and [Simpan] / [Batal]: no command changes its behaviour.
Bukti transfer and mutasi get no [Jalankan]: no reader exists for them, and
the photo never goes to an outside AI from here.

Hard rule (Owner 2026-12-15): the kind is not known before reading, and the
photo may be a bukti transfer, so EVERY photo is looked at only by the local
AI on this server (Ollama). Never Claude, never AI Router. The reader given to
`PhotoKinds` is the local one only (see the Telegram adapter).
"""
from dataclasses import dataclass
import re
import secrets
import threading
import time
from typing import NamedTuple

from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import _access

DECIDERS = {"owner", "admin"}
KEEP_SECONDS = 600
MAX_PENDING = 50

KINDS = ("surat_jalan", "nota", "po", "bukti_transfer", "mutasi", "tidak_jelas")
LABELS = {
    "surat_jalan": "Surat jalan",
    "nota": "Nota penjualan",
    "po": "PO (pesanan pembelian)",
    "bukti_transfer": "Bukti transfer",
    "mutasi": "Mutasi bank",
    "tidak_jelas": "Tidak jelas",
}
# What reads the photo after [Ya]. Q1a only points the way; Q1b connects it.
NEXT = {
    "surat_jalan": "Untuk membaca isinya, balas (reply) foto itu dengan: barang masuk",
    "nota": ("Untuk membaca isinya, balas (reply) foto itu dengan: baca nota (pesanan) "
             "atau jual langsung (nota tunai)"),
    "po": "Untuk membaca isinya, balas (reply) foto itu dengan: catat po",
    "bukti_transfer": ("Pembaca bukti transfer belum ada. Foto tetap di arsip, tidak ada yang dicatat. "
                       "Catat sendiri bila perlu, mis. bayar P-12 <jumlah> transfer."),
    "mutasi": ("Pembaca mutasi bank dari foto belum ada. Foto tetap di arsip, tidak ada yang dicatat. "
               "Untuk e-Statement BCA, kirim file PDF-nya."),
    "tidak_jelas": "Foto tetap di arsip, tidak ada yang dicatat.",
}

LOOKING = "🔎 Saya kenali dulu jenis fotonya (AI lokal di server, bisa sampai 10 menit). Tunggu saja."
BUSY = "🔎 Masih mengenali foto sebelumnya. Tunggu jawabannya dulu."
FAILED = ("🔎 Jenis foto belum bisa dikenali (AI lokal tidak menjawab). Foto tetap di arsip. "
          "Kirim ulang dengan keterangan, mis. barang masuk, baca nota, atau catat po.")
ASK = "🔎 Saya belum yakin ini foto apa. Pilih jenisnya:"
STALE = "Tombol ini sudah tidak berlaku (lebih dari 10 menit atau sudah dipakai). Kirim fotonya lagi."
NOTHING_SAVED = "Dari tebakan ini tidak ada yang disimpan."
CANCELLED = "Dibatalkan. Foto tetap di arsip, tidak ada yang dicatat."
PREVIEW_NOTE = "Hasil bacaan tetap lewat pratinjau dengan tombol Simpan / Batal."
MAX_CHOICES = 4  # buttons in a question, Batal included (Owner brief Q2)

# Rekomendasi (rencana Q2): existing commands that read a photo of each kind,
# as (command, what it does). One entry: a clear recommendation. Several: ask.
RECOMMEND = {
    "surat_jalan": (("barang masuk", "baca foto ini sebagai surat jalan (barang masuk)"),),
    "po": (("catat po", "baca foto ini sebagai PO"),),
    "nota": (("baca nota", "Pesanan (baca nota)"), ("jual langsung", "Nota tunai (jual langsung)")),
    "bukti_transfer": (),
    "mutasi": (),
    "tidak_jelas": (("barang masuk", "Surat jalan (barang masuk)"), ("baca nota", "Nota pesanan (baca nota)"),
                    ("catat po", "PO (catat po)")),
}
COMMANDS = {command for options in RECOMMEND.values() for command, _ in options}

DATA = re.compile(r"fj:(ya|ubah|pilih|jalan|batal):([0-9a-f]{16})(?::([a-z_]{2,14}|[0-9]))?")

KIND_SCHEMA = {
    "type": "object",
    "properties": {
        "judul": {"type": "string"},
        "jenis": {"type": "string", "enum": list(KINDS)},
        "yakin": {"type": "boolean"},
    },
    "required": ["judul", "jenis", "yakin"],
}

KIND_INSTRUCTIONS = (
    "Lihat foto kertas atau layar ini. Jangan menyalin angka, nama orang, atau nomor rekening.\n"
    "judul: salin hanya judul besar yang tercetak di bagian atas (mis. 'SURAT JALAN', 'NOTA', "
    "'PURCHASE ORDER', 'Transfer Berhasil', 'Mutasi Rekening'); teks kosong bila tidak ada judul.\n"
    "jenis: pilih satu:\n"
    "- surat_jalan: surat jalan / delivery order dari supplier, daftar barang dan jumlah lembar\n"
    "- nota: nota penjualan atau faktur ke pelanggan, sering tulisan tangan, ada harga dan total\n"
    "- po: purchase order / pesanan pembelian ke supplier\n"
    "- bukti_transfer: bukti transfer atau struk transaksi bank / m-banking (satu transaksi)\n"
    "- mutasi: mutasi rekening / rekening koran, daftar banyak transaksi bank\n"
    "- tidak_jelas: bukan salah satu di atas, atau foto buram\n"
    "yakin: true hanya bila jenisnya jelas terlihat; false bila ragu.\n"
    "Jawab hanya JSON: {\"judul\": \"...\", \"jenis\": \"...\", \"yakin\": true}"
)

# Printed titles that name a kind. A title that names another kind than the
# model's answer makes the guess unsure (ask, never guess).
_TITLES = (
    ("surat_jalan", re.compile(r"surat\s*jalan|delivery\s*(?:order|note)", re.IGNORECASE)),
    ("po", re.compile(r"purchase\s*order|pesanan\s*pembelian|\bp\.?\s?o\b", re.IGNORECASE)),
    ("mutasi", re.compile(r"mutasi|rekening\s*koran|e-?statement", re.IGNORECASE)),
    ("bukti_transfer", re.compile(r"transfer|transaksi\s*berhasil|bukti\s*(?:bayar|pembayaran)", re.IGNORECASE)),
    ("nota", re.compile(r"\bnota\b|faktur|invoice|kwitansi|kuitansi", re.IGNORECASE)),
)


def title_kinds(title):
    """The kinds a printed title names (several when it names more than one)."""
    if type(title) is not str:
        return set()
    title = title[:120]
    return {kind for kind, pattern in _TITLES if pattern.search(title)}


def decide(reading):
    """(kind, sure) from the model's answer; unsure is asked with the list, never guessed."""
    if not isinstance(reading, dict):
        return "tidak_jelas", False
    kind = reading.get("jenis")
    if kind not in KINDS or kind == "tidak_jelas":
        return "tidak_jelas", False
    named = title_kinds(reading.get("judul"))
    if named and kind not in named:
        return kind, False  # The printed title says something else.
    if len(named) > 1:
        return kind, False
    return kind, reading.get("yakin") is True


def kind_buttons(token):
    rows, row = [], []
    for kind in KINDS:
        row.append((LABELS[kind], f"fj:pilih:{token}:{kind}"))
        if len(row) == 2:
            rows.append(tuple(row))
            row = []
    return tuple(rows)


def recommendation(kind, token):
    """(text, buttons) after the kind is known: Maksud Anda, a question, or only a note."""
    options = RECOMMEND[kind]
    if not options:
        return f"{LABELS[kind]}. {NEXT[kind]}", ()
    if len(options) == 1:
        command, meaning = options[0]
        return (f"🧠 Maksud Anda:\n{command} : {meaning}\n\n{PREVIEW_NOTE} Tekan Jalankan bila benar, "
                "atau Batal. (berlaku 10 menit)",
                (("✅ Jalankan", f"fj:jalan:{token}:0"), ("❌ Batal", f"fj:batal:{token}")))
    buttons = tuple(((meaning, f"fj:jalan:{token}:{number}"),) for number, (_, meaning) in enumerate(options))
    buttons += ((("❌ Batal", f"fj:batal:{token}"),),)
    assert len(buttons) <= MAX_CHOICES
    return f"🧠 {LABELS[kind]}. Maksud Anda yang mana?\n{PREVIEW_NOTE}", buttons


class _Kept(NamedTuple):
    user_id: int
    chat_id: int
    kind: object  # None while the kind is not known (unsure guess)
    until: float
    photo: object
    step: str = "guess"


@dataclass(frozen=True)
class Outcome:
    """replies: send these; run: then put this command through the normal handlers
    as a reply to `photo` (the photo message the adapter kept)."""
    replies: tuple = ()
    run: str = None
    photo: object = None


class PhotoKinds:
    def __init__(self, transactions, reader, clock=time.monotonic):
        """reader.read(image) -> the model's JSON answer; it must be the LOCAL AI."""
        self._transactions = transactions
        self._reader = reader
        self._clock = clock
        self._pending = {}
        self._lock = threading.Lock()
        # One photo at a time: the model runs on the server's CPU.
        self._looking = threading.Lock()

    def allowed(self, actor):
        """None if this person may use the recognizer (Owner and Admin), else the refusal text."""
        if not _private(actor):
            return DENIED
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
        if access is None or access[0] not in DECIDERS:
            return DENIED
        return None

    def recognize(self, actor, image, photo=None):
        """Outcome for an uncaptioned photo (call `allowed` first). Stores nothing.

        photo: the adapter's photo message, kept with the buttons (never read here).
        """
        if not self._looking.acquire(blocking=False):
            return Outcome((Reply(actor.chat_id, BUSY),))
        started = self._clock()
        try:
            reading = self._reader.read(image)
        except Exception as error:
            # The kind of error only: never the photo or an address.
            print(f"Photo kind: local AI failed ({type(error).__name__}) after {self._clock() - started:.0f} s",
                  flush=True)
            return Outcome((Reply(actor.chat_id, FAILED),))
        finally:
            self._looking.release()
        print(f"Photo kind: answered in {self._clock() - started:.0f} s", flush=True)
        kind, sure = decide(reading)
        token = self._keep(actor, kind if sure else None, photo)
        if not sure:
            return Outcome((Reply(actor.chat_id, ASK, kind_buttons(token)),))
        return Outcome((Reply(
            actor.chat_id,
            f"🔎 Ini {LABELS[kind].lower()}. Benar?\n{NOTHING_SAVED}",
            (("✅ Ya", f"fj:ya:{token}"), ("✏️ Ubah", f"fj:ubah:{token}"))),))

    def _keep(self, actor, kind, photo=None):
        now = self._clock()
        with self._lock:
            for key in [k for k, v in self._pending.items() if v.until <= now]:
                del self._pending[key]
            while len(self._pending) >= MAX_PENDING:
                del self._pending[min(self._pending, key=lambda k: self._pending[k].until)]
            token = secrets.token_hex(8)
            self._pending[token] = _Kept(actor.user_id, actor.chat_id, kind, now + KEEP_SECONDS, photo)
        return token

    def press(self, actor, data):
        """Outcome for [Ya] / [Ubah] / a kind from the list / [Jalankan] / [Batal]; None for other buttons."""
        match = DATA.fullmatch(data) if type(data) is str else None
        if match is None:
            return None
        action, token, extra = match.groups()
        if ((action == "pilih" and extra not in KINDS) or (action == "jalan" and not (extra or "").isdigit())
                or (action not in ("pilih", "jalan") and extra is not None)):
            return None
        # Which buttons each step shows: a guess (Ya / Ubah, or the list when unsure),
        # the list after Ubah, then the recommendation (Jalankan / a choice / Batal).
        allowed = {"guess": ("ya", "ubah", "pilih"), "recommend": ("jalan", "batal")}
        with self._lock:
            kept = self._pending.get(token)
            if (kept is None or kept.until <= self._clock() or kept.user_id != actor.user_id
                    or kept.chat_id != actor.chat_id or action not in allowed[kept.step]
                    or (action == "ya" and kept.kind is None)
                    or (action == "jalan" and int(extra) >= len(RECOMMEND[kept.kind]))):
                return Outcome((Reply(actor.chat_id, STALE),))
            if action in ("ya", "pilih", "jalan", "batal"):
                del self._pending[token]  # Used once.
        if action == "batal":
            return Outcome((Reply(actor.chat_id, CANCELLED),))
        refusal = self.allowed(actor)
        if refusal is not None:
            return Outcome((Reply(actor.chat_id, refusal),))
        if action == "ubah":
            return Outcome((Reply(actor.chat_id, "Pilih jenis yang benar:", kind_buttons(token)),))
        if action == "jalan":
            return Outcome(run=RECOMMEND[kept.kind][int(extra)][0], photo=kept.photo)
        kind = kept.kind if action == "ya" else extra
        next_token = self._keep(actor, kind, kept.photo)
        text, buttons = recommendation(kind, next_token)
        if not buttons:
            with self._lock:
                self._pending.pop(next_token, None)
        else:
            with self._lock:
                if next_token in self._pending:
                    self._pending[next_token] = self._pending[next_token]._replace(step="recommend")
        return Outcome((Reply(actor.chat_id, text, buttons),))
