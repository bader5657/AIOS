"""Otak Admin usaha (rencana O1, docs/business/otak_admin.md).

Owner decisions 2026-12-11: the first step of the Brain only knows Admin
usaha ("fokusnya menguasai admin usaha dulu jangan melebar"); a free local
model (Qwen3.5 4B on the server's Ollama); Owner and Admins only; a command
that changes data always waits for a [Jalankan] button.

The Brain only sees a sentence that no command understood. It asks the model
for one existing command, then checks that command here: only the commands in
`classify` pass, and only one line. A command that only reads is run at once
(and named, so the person learns it); one that changes data is shown with
[Jalankan] / [Batal], kept 10 minutes, used once and only by the person who
wrote the sentence. The command then goes through the normal handlers, which
check the role again. Nothing here touches the database except the role.

Owner decision 2026-12-11 (later the same day): with an Anthropic API key,
Claude Haiku 5.5 answers first and the local model is the fallback
(`ModelChain`); then the sentence leaves the server, the database does not.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
import re
import secrets
import threading
import time

from core.app import campaigns, content, decision_engine, knowledge, product_images, sales
from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import _access

WIB = timezone(timedelta(hours=7))
DECIDERS = {"owner", "admin"}
MAX_SENTENCE = 500
MAX_COMMAND = 200
KEEP_SECONDS = 600
MAX_PENDING = 50
RUN = re.compile(r"ob:(jalan|batal):([0-9a-f]{16})")

THINKING = "🧠 Sebentar, saya pahami dulu kalimatnya…"
BUSY = "🧠 Masih memahami kalimat sebelumnya. Tunggu jawabannya dulu, lalu kirim lagi."
FAILED = ("🧠 Otak sedang tidak bisa dipakai (AI tidak menjawab). Pakai perintah biasa dulu, "
          "mis. piutang atau laporan penjualan.")
UNKNOWN = ("🧠 Maaf, saya belum paham maksudnya. Saya baru mengerti urusan Admin usaha, mis.:\n"
           "- \"piutang siapa saja?\"\n- \"penjualan bulan lalu berapa?\"\n- \"stok bahan sekarang\"\n"
           "- \"tanggal pesanan P-1 harusnya 3 Desember\"\nAtau pakai perintah biasa.")
STALE = "Tombol ini sudah tidak berlaku (lebih dari 10 menit atau sudah dipakai). Kirim kalimatnya lagi."
CANCELLED = "Dibatalkan. Tidak ada yang diubah."
ONLY_DECIDERS = "Otak hanya untuk Owner dan Admin."

_SPACE = re.compile(r"\s+")
_MONTH = r"(?: (?:0?[1-9]|1[0-2])[-/][0-9]{4})?"
_READ = (
    re.compile(r"stok|stok barang|sisa po|produk|hpp|status", re.IGNORECASE),
    re.compile(r"laporan pembelian" + _MONTH, re.IGNORECASE),
    re.compile(r"pemakaian(?: bahan)?" + _MONTH, re.IGNORECASE),
    re.compile(r"ekspor(?: (?:stok|barang masuk|po|harga))?" + _MONTH, re.IGNORECASE),
    re.compile(r"harga(?: [^\n]{1,120})?", re.IGNORECASE),
    re.compile(r"rencana(?: pesanan)?(?: [^\n]{1,120})?", re.IGNORECASE),
)
SALES_READ = {"report", "receivables", "customers", "customer_show", "show", "customer", "pdf"}
SALES_WRITE = {"cancel", "pay", "note", "date_pay", "date_note", "date_order"}

# The commands the model may choose from, with what they do. Plain text, no
# business data: this is all the model is told besides the sentence and today.
CATALOG = """\
Perintah yang HANYA MELIHAT:
- stok : stok bahan (lembaran) sekarang
- stok barang : stok barang jadi (produk) sekarang
- piutang : siapa yang masih punya utang ke kita, per pelanggan
- pesanan : daftar pesanan yang masih berjalan
- pesanan P-12 : rincian satu pesanan
- pesanan Irfan : pesanan seorang pelanggan (tulis nama pelanggannya)
- pelanggan : daftar pelanggan
- ubah pelanggan Irfan : tampilkan data pelanggan untuk diubah
- laporan penjualan : penjualan bulan ini; laporan penjualan 11-{year} (bulan lain); laporan penjualan bulan lalu
- laporan pembelian : pembelian bulan ini; laporan pembelian 11-{year}
- pemakaian : pemakaian bahan bulan ini; pemakaian 11-{year}
- harga : harga beli terakhir semua bahan; harga SH EF 600x1000 (riwayat harga satu bahan)
- sisa po : PO yang barangnya belum lengkap datang
- rencana : langkah menyiapkan semua pesanan yang belum dikirim (berapa yang harus diproduksi, bahan yang kurang, PO yang perlu dibuat); rencana P-12 : satu pesanan; rencana 500 Produk Uji A : bila ada pesanan baru sebanyak itu
- nota pdf P-12 : kirim nota pesanan sebagai PDF
- ekspor : file Excel bulan ini; ekspor 11-{year}
- produk : daftar produk
- hpp : HPP perkiraan per produk
- status : keadaan AIOS
- konten : draf konten promosi terbaru
- buat konten Inner EF Pelangi untuk instagram santai : AI menulis draf promosi satu produk (instagram, facebook, tiktok, atau youtube; santai atau resmi; boleh ditambah catatan: ...)
- cari konten kardus : cari draf konten dengan kata itu
- gambar : daftar gambar produk yang pernah dibuat; gambar G-3 : kirim lagi satu gambar
- gambar Produk Uji A label : buat gambar siap posting dari foto produk terakhir
- buat kampanye bulan depan : rencana kampanye sebulan; kampanye : daftar rencana; kampanye K-3 : satu rencana
- ide video Produk Uji A : ide video pendek (adegan) untuk TikTok, Reels, YouTube Shorts
- tanya: gramatur yang cocok untuk kardus makanan : jawaban dari 📚 Pengetahuan (jurnal, literasi, data yang disimpan Owner)
- pengetahuan : daftar berkas di Pengetahuan; pengetahuan P-3 : satu berkas
Perintah yang MENGUBAH DATA:
- ubah tanggal P-12 03-12-{year} : ubah tanggal pesanan
- ubah tanggal N-5 03-12-{year} : ubah tanggal nota penjualan
- ubah tanggal bayar P-12 03-12-{year} : ubah tanggal pembayaran
- bayar P-12 1.500.000 transfer : catat pembayaran (tunai atau transfer), boleh diberi tanggal di belakang
- nota P-12 kirim : semua barang pesanan dikirim (atau ambil = diambil pelanggan), boleh diberi tanggal
- batal pesanan P-12 : batalkan pesanan
- pakai konten D-3 : tandai draf konten sudah diposting
- sembunyikan pengetahuan P-3 : berkas Pengetahuan tidak dipakai lagi untuk menjawab"""


# A small model follows examples better than rules (server test 2026-12-11:
# a change without an order number was not understood). {year} is this year,
# so a day written without a year is never pushed to a past one.
EXAMPLES = """\
Contoh:
- "siapa saja yang masih punya utang?" -> {"perintah": "piutang"}
- "penjualan bulan lalu berapa?" -> {"perintah": "laporan penjualan bulan lalu"}
- "apa yang harus disiapkan untuk pesanan minggu ini?" -> {"perintah": "rencana"}
- "tanggal pesanan P-1 harusnya 3 Desember" -> {"perintah": "ubah tanggal P-1 03-12-{year}"}
- "tanggal pesanan Irfan salah, harusnya 4 Desember" -> {"perintah": "pesanan Irfan"}
- "Irfan sudah bayar 2 juta transfer untuk P-3" -> {"perintah": "bayar P-3 2.000.000 transfer"}
- "cuaca hari ini bagaimana?" -> {"perintah": ""}"""

# A change aimed at a customer name instead of an order number: show that
# customer's orders, so the number can be picked (never guess one).
_BY_NAME = (
    re.compile(r"ubah tanggal (?:pesanan |nota |bayar |pembayaran )?(?P<name>[^\d].*?) [0-9]{1,2}[-/.][0-9]{1,2}"
               r"[-/.][0-9]{4}", re.IGNORECASE),
    re.compile(r"bayar (?P<name>[^\d].*?) (?:rp\.? ?)?[0-9][0-9.,]*(?: .*)?", re.IGNORECASE),
    re.compile(r"nota (?P<name>[^\d].*?) (?:kirim|dikirim|ambil|diambil)(?: .*)?", re.IGNORECASE),
    re.compile(r"batal(?:kan)? pesanan (?P<name>[^\d].*)", re.IGNORECASE),
)
_CODE = re.compile(r"[pn]-?\s*[0-9]+", re.IGNORECASE)
WHICH_ORDER = ("Nomor pesanannya belum disebut, jadi saya tampilkan pesanan {name} dulu. "
               "Kirim lagi kalimatnya dengan nomor pesanan, mis. P-1.")


def by_name(command):
    """'pesanan <name>' for a change written with a customer name instead of P-n, else None."""
    if type(command) is not str:
        return None
    command = _plain(command)
    for pattern in _BY_NAME:
        match = pattern.fullmatch(command)
        if match is None:
            continue
        name = match.group("name").strip(" ,.")
        if not name or _CODE.fullmatch(name) or len(name) > 60:
            return None
        shown = f"pesanan {name}"
        return shown if sales.command_kind(shown) == ("customer", name) else None
    return None


def instructions(today):
    """What the model is told; `today` turns '3 Desember' or 'kemarin' into a day."""
    return (
        "Kamu membantu admin usaha kecil di Telegram. Terjemahkan kalimat pengguna menjadi SATU perintah "
        "dari daftar di bawah, persis dengan bentuk yang ditulis. Jangan mengarang perintah lain.\n"
        f"Hari ini {today:%d-%m-%Y} (WIB). Tanggal selalu ditulis DD-MM-YYYY, bulan ditulis MM-YYYY.\n"
        "Nomor pesanan ditulis P-angka dan nomor nota N-angka. Bila kalimat ingin MENGUBAH sebuah pesanan "
        "tetapi tidak menyebut nomornya, jawab dengan perintah melihat \"pesanan <nama pelanggan>\".\n"
        "Bila kalimat bukan urusan admin usaha atau tidak jelas, isi perintah dengan teks kosong.\n\n"
        + CATALOG.replace("{year}", str(today.year))
        + "\n\n" + EXAMPLES.replace("{year}", str(today.year))
        + "\n\nJawab hanya JSON: {\"perintah\": \"...\"}"
    )


SCHEMA = {
    "type": "object",
    "properties": {"perintah": {"type": "string"}},
    "required": ["perintah"],
}


def _plain(text):
    return _SPACE.sub(" ", text).strip()


def classify(command):
    """'read', 'write', or None when the command is not one the Brain may give."""
    if type(command) is not str or "\n" in command:
        return None
    command = _plain(command)
    if not command or len(command) > MAX_COMMAND:
        return None
    kind = sales.command_kind(command)
    if kind is not None:
        if kind[0] in SALES_WRITE:
            return "write"
        if kind[0] in SALES_READ or kind == ("help", "list"):
            return "read"
        return None
    if any(pattern.fullmatch(command) for pattern in _READ):
        return "read"
    known = knowledge.command_kind(command)  # Pengetahuan I4: only hiding changes anything
    if known is not None:
        return "write" if known[0] == "hide" else "read"
    # Pembuat Konten (KT1): drafts only; no business record changes.
    if campaigns.command_kind(command) is not None:  # plans only; no business record changes
        return "read"
    picture = product_images.command_kind(command)
    if picture is not None:
        return "write" if picture[0] in ("make", "draft") else "read" if picture[0] in ("list", "send") else None
    found = content.command_kind(command)
    if found is not None and found[0] in ("use", "post"):
        return "write"
    if found not in (None, ("how",)):
        return "read"
    return None


def _raw(answer):
    if isinstance(answer, str):
        try:
            answer = json.loads(answer)
        except ValueError:
            return None
    if not isinstance(answer, dict) or type(answer.get("perintah")) is not str:
        return None
    return _plain(answer["perintah"].strip().strip("`\"'"))


def command_from(answer):
    """The checked one-line command from the model's answer, or None."""
    command = _raw(answer)
    return command if command is not None and classify(command) else None


class ModelChain:
    """Ask the first model; on any failure ask the next (Claude, then the local AI)."""

    def __init__(self, *models, keep_local=None):
        # keep_local(sentence): True when the sentence may not leave this server
        # (money talk, rencana K1-a); then only the last (local) model answers.
        self._models = models
        self._keep_local = keep_local

    def answer(self, instructions, sentence, schema):
        if self._keep_local is not None and self._keep_local(sentence):
            return self._models[-1].answer(instructions, sentence, schema)
        for model in self._models[:-1]:
            try:
                return model.answer(instructions, sentence, schema)
            except Exception as error:
                # The kind only: never the sentence, the key or an address.
                print(f"Admin brain: {getattr(model, 'name', 'model')} unavailable "
                      f"({getattr(error, 'status', None) or type(error).__name__}), trying the next model",
                      flush=True)
        return self._models[-1].answer(instructions, sentence, schema)

    def answer_local(self, instructions, sentence, schema):
        """The local (last) model only: for a sentence the caller already knows must stay on this server."""
        return self._models[-1].answer(instructions, sentence, schema)


@dataclass(frozen=True)
class Outcome:
    """replies: send these; run: then put this command through the normal handlers (read only)."""
    replies: tuple = ()
    run: str = None


class AdminBrain:
    def __init__(self, transactions, model, today=None, clock=time.monotonic):
        self._transactions = transactions
        self._model = model
        self._today = today or (lambda: datetime.now(WIB).date())
        self._clock = clock
        self._pending = {}
        self._lock = threading.Lock()
        # One sentence at a time: the model runs on the server's CPU.
        self._thinking = threading.Lock()

    def allowed(self, actor):
        """None if this person may use the Brain, else the refusal text."""
        if not _private(actor):
            return DENIED
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
        if access is None:
            return DENIED
        if access[0] not in DECIDERS:
            return ONLY_DECIDERS
        return None

    def think(self, actor, text):
        """Outcome for a sentence no command understood (call `allowed` first)."""
        sentence = _plain(text or "")[:MAX_SENTENCE]
        if not sentence:
            return Outcome((Reply(actor.chat_id, UNKNOWN),))
        if not self._thinking.acquire(blocking=False):
            return Outcome((Reply(actor.chat_id, BUSY),))
        started = self._clock()
        try:
            answer = self._model.answer(instructions(self._today()), sentence, SCHEMA)
        except Exception as error:
            # The kind only: never the sentence or an address.
            print(f"Admin brain: model failed ({type(error).__name__}) after {self._clock() - started:.0f} s",
                  flush=True)
            return Outcome((Reply(actor.chat_id, FAILED),))
        finally:
            self._thinking.release()
        print(f"Admin brain: answered in {self._clock() - started:.0f} s", flush=True)
        command = command_from(answer)
        if command is None:
            shown = by_name(_raw(answer))
            if shown is None:
                return Outcome((Reply(actor.chat_id, UNKNOWN),))
            name = shown[len("pesanan "):]
            return Outcome((Reply(actor.chat_id, f"🧠 Saya jalankan: {shown}\n"
                                                 + WHICH_ORDER.format(name=name)),), run=shown)
        # Decision Engine O10: look at once; a change only for the Owner, with [Jalankan] first.
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
        level, reason = decision_engine.judged(decision_engine.kind_of(command, classify),
                                               access is not None and access[0] == "owner")
        if level == decision_engine.SENDIRI:
            return Outcome((Reply(actor.chat_id, f"🧠 Saya jalankan: {command}"),), run=command)
        if level == decision_engine.TOLAK:
            return Outcome((Reply(actor.chat_id, f"🧠 Maksud Anda:\n{command}\n\n📜 Tidak dijalankan lewat Otak: "
                                                 f"{reason}. Bila Anda berhak, ketik sendiri perintahnya."),))
        token = self._keep(actor, command)
        return Outcome((Reply(
            actor.chat_id,
            f"🧠 Maksud Anda:\n{command}\n\nPerintah ini mengubah data. Tekan Jalankan bila benar, "
            "atau Batal. (berlaku 10 menit)",
            ((("✅ Jalankan", f"ob:jalan:{token}"), ("❌ Batal", f"ob:batal:{token}")),)),))

    def _keep(self, actor, command):
        now = self._clock()
        with self._lock:
            for key in [k for k, v in self._pending.items() if v[3] <= now]:
                del self._pending[key]
            while len(self._pending) >= MAX_PENDING:
                del self._pending[min(self._pending, key=lambda k: self._pending[k][3])]
            token = secrets.token_hex(8)
            self._pending[token] = (actor.user_id, actor.chat_id, command, now + KEEP_SECONDS)
        return token

    def press(self, actor, data):
        """Outcome for a [Jalankan] / [Batal] press; None for other buttons."""
        match = RUN.fullmatch(data) if type(data) is str else None
        if match is None:
            return None
        with self._lock:
            kept = self._pending.get(match.group(2))
            if (kept is None or kept[3] <= self._clock() or kept[0] != actor.user_id
                    or kept[1] != actor.chat_id):
                return Outcome((Reply(actor.chat_id, STALE),))
            del self._pending[match.group(2)]
        if match.group(1) == "batal":
            return Outcome((Reply(actor.chat_id, CANCELLED),))
        refusal = self.allowed(actor)
        if refusal is not None:
            return Outcome((Reply(actor.chat_id, refusal),))
        return Outcome(run=kept[2])
