"""🎬 Memahami video (Masukan I6; docs/business/baca_video.md; Owner 2026-12-22: "Setuju, kerjakan I6 dulu").

The Owner sends a video file (📎 on the web, or Telegram). Its sound is turned into words on this server (Whisper,
as Perintah suara I3), the local AI summarizes the knowledge in it (the same rules as 🔗 Baca link I5: no names of
speakers, makers or brands, no promotion), and the Owner chooses ✅ Simpan ke Pengetahuan or 🗑️ Buang.
Nothing leaves the server and nothing is saved without ✅. Only what is said is understood, not the pictures.
One video at a time: the server's CPU does the listening.
"""
import threading

from core.app.business_members import Reply
from core.app.link_reader import TOO_SHORT
from core.app.voice import NOT_INSTALLED, VoiceError

MAX_MINUTES = 30
MAX_BYTES = 150 * 1024 * 1024
STARTED = ("🎬 Video diterima. Suaranya didengarkan dan diringkas di server ini (bisa 10–30 menit; halaman ini "
           "dimuat ulang sendiri, tidak perlu kirim ulang).")
BUSY = "🎬 Masih memproses video sebelumnya. Kirim video ini lagi setelah ringkasan yang tadi muncul."
TOO_LONG = f"🎬 Video paling lama {MAX_MINUTES} menit. Potong dulu videonya, lalu kirim bagian yang penting."
TOO_LARGE = f"🎬 Berkas video paling besar {MAX_BYTES // (1024 * 1024)} MB. Kirim yang lebih pendek atau kecil."
NO_SPEECH = ("🎬 Hampir tidak ada ucapan yang terdengar di video ini, jadi tidak ada yang bisa diringkas. "
             "(Yang dipahami hanya suara orang berbicara, bukan gambar atau tulisan di layar.)")
UNREADABLE = "🎬 Suara video ini tidak bisa dibuka. Kirim berkas video .mp4, .mov, .webm, atau .mkv."
OFF = ("🎬 Memahami video belum dinyalakan di server. Untuk sekarang, video YouTube: kirim link-nya; video lain: "
       "ceritakan isinya lewat 💬 Ketik.")


class VideoReader:
    """`links`: the LinkReader (its rules, keeping and ✅/🗑️ buttons); `hear(data, max_seconds, too_long) ->
    text` (raises VoiceError)."""

    def __init__(self, links, hear):
        self._links = links
        self._hear = hear
        self._busy = threading.Lock()

    def allowed(self, actor):
        """None when this person may send a video, else the answer (Owner only, Pengetahuan installed)."""
        return self._links._refused(actor)

    def start(self):
        """True when no other video is being read (then call `read`, which ends it)."""
        return self._busy.acquire(blocking=False)

    def read(self, actor, data, name):
        """Replies for one video; call after `allowed` is None and `start` is True."""
        try:
            if len(data) > MAX_BYTES:
                return [Reply(actor.chat_id, TOO_LARGE)]
            try:
                text = " ".join((self._hear(data, MAX_MINUTES * 60, TOO_LONG) or "").split())
            except VoiceError as error:
                message = str(error)
                if not message.startswith("🎬"):
                    message = OFF if message == NOT_INSTALLED else UNREADABLE
                return [Reply(actor.chat_id, message)]
            if len(text) < TOO_SHORT:
                return [Reply(actor.chat_id, NO_SPEECH)]
            return self._links.from_video(actor, name or "video", text)
        finally:
            self._busy.release()
