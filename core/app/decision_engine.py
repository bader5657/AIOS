"""⚖️ Decision Engine (Otak O10; Blueprint AIOS Brain: Decision Engine; docs/business/aturan_aios.md).

One rule book for what AIOS may do on an AI's suggestion (Owner 2026-12-22: "Setuju O10"):

- 🟢 SENDIRI: it only looks (stock, reports, advice): done at once.
- 🟡 TANYA: it changes data: shown to the Owner as "Maksud Anda" with Jalankan / Batal first.
- 🔴 TOLAK: never on an AI's suggestion: deleting business data, a command AIOS does not know, a change asked
  by someone other than the Owner. Money, account numbers and 📚 Pengetahuan are read by the local AI only.

Commands the Owner types are not suggestions and are not judged here; they keep their own module checks.
Every AI part that acts (Specialist Router, Otak) asks `decide` first, and the counts of today are shown on the
web page ⚖️ Aturan AIOS. Pure apart from the counts, which live in memory (from the last start, per day, WIB).
"""
from collections import Counter, namedtuple
from datetime import datetime, timedelta, timezone
import re
import threading

SENDIRI, TANYA, TOLAK = "sendiri", "tanya", "tolak"
Decision = namedtuple("Decision", "level reason")

DELETING = re.compile(r"(?:hapus|buang|lupa|kosongkan|reset)\b", re.IGNORECASE)
LOOKS = "hanya melihat, tidak mengubah data"
CHANGES = "mengubah data: Owner menekan Jalankan dulu"
DELETES = "menghapus data tidak pernah dilakukan atas usulan AI"
UNKNOWN = "bukan perintah AIOS yang dikenal"
NOT_OWNER = "perubahan data atas usulan AI hanya untuk Owner"

# What the web page shows: (level, title, examples).
RULES = (
    (SENDIRI, "🟢 Boleh sendiri", "Hanya melihat, tidak mengubah data: stok, piutang, laporan, rekap pagi, saran, "
                                 "jawaban Advisor, isi Pengetahuan."),
    (TANYA, "🟡 Tanya dulu ke Owner", "Mengubah data: catat pesanan, catat uang, ubah tanggal, batal pesanan. "
                                     "Muncul \"Maksud Anda\" dengan ✅ Jalankan / ❌ Batal (10 menit, sekali pakai)."),
    (TOLAK, "🔴 Dilarang", "Menghapus data usaha; menjalankan perintah yang tidak dikenal AIOS; perubahan data yang "
                         "diminta selain Owner; mengirim angka uang, rekening, atau 📚 Pengetahuan ke AI luar "
                         "(semua itu hanya dibaca AI lokal di server ini)."),
)
NOTE = ("Aturan ini untuk tindakan yang diusulkan AI. Perintah yang Anda ketik sendiri tetap langsung dijalankan "
        "seperti biasa, dengan pemeriksaan hak di tiap bagian.")

WIB = timezone(timedelta(hours=7))
_counts = Counter()
_day = [None]
_lock = threading.Lock()


def decide(kind, owner):
    """The level for one command an AI suggested.

    kind: 'read' or 'write' from the command check, None when AIOS does not know the command, or 'delete'.
    owner: the person who asked is the Owner."""
    if kind == "delete":
        return Decision(TOLAK, DELETES)
    if kind == "read":
        return Decision(SENDIRI, LOOKS)
    if kind != "write":
        return Decision(TOLAK, UNKNOWN)
    return Decision(TANYA, CHANGES) if owner else Decision(TOLAK, NOT_OWNER)


def kind_of(command, check):
    """'delete' for a deleting command, else check(command) ('read', 'write' or None)."""
    if type(command) is str and DELETING.match(command.strip().strip("`\"'")):
        return "delete"
    return check(command)


def local_only(private):
    """True when what the AI would read must stay on this server (money, account numbers, Pengetahuan)."""
    return bool(private)


def count(level, now=None):
    """Note one decision for today's counts."""
    today = (now or datetime.now(WIB)).date()
    with _lock:
        if _day[0] != today:
            _counts.clear()
            _day[0] = today
        _counts[level] += 1


def today(now=None):
    """{level: n} for today (0 for none)."""
    day = (now or datetime.now(WIB)).date()
    with _lock:
        return {level: (_counts[level] if _day[0] == day else 0) for level in (SENDIRI, TANYA, TOLAK)}


def judged(kind, owner):
    """decide and count (what the AI parts call)."""
    decision = decide(kind, owner)
    count(decision.level)
    return decision
