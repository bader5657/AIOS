"""KT4: posting a content draft automatically through a scheduler (Buffer; docs/business/pembuat_konten.md).

The 📤 Kirim ke Buffer button under a draft (Owner and Admin) puts the draft's text with its newest picture into
the Buffer queue of every connected account of that network; Buffer publishes it at the times set there. Only
the draft (already without prices, phones, accounts or product names) and its picture leave the server; the
draft is then marked used (KT3). YouTube is not sent: Buffer needs a video for it.
"""
import re
from pathlib import Path

from core.app.business_members import DENIED, Reply, _private
from core.app.content import LABELS, ROLES, SENDABLE
from core.app.goods_receipt import _access, operator_reference

PRESS = re.compile(r"kt:b:(?P<number>[0-9]{1,7})")
ONLY = "Hanya Owner dan Admin yang mengirim konten ke Buffer."
NOT_READY = "Pembuat Konten belum dipasang di server (migrasi 0039)."
NO_BUFFER = "Sambungan Buffer belum aktif di server (kunci Buffer belum dipasang)."
YOUTUBE = "Draf YouTube tidak bisa lewat Buffer (YouTube perlu video). Salin draf ini dan unggah videonya sendiri."
NEED_PICTURE = ("Draf {channel} perlu gambar. Tekan 🖼️ Buat gambar dulu di bawah draf D-{number}, lalu tekan "
                "📤 Kirim ke Buffer lagi.")
FAILED = "Belum terkirim ke Buffer: {reason}. Draf D-{number} tetap ada; tombolnya bisa ditekan lagi."
SECTIONS = {"long": "2️⃣ Teks panjang:", "short": "1️⃣ Teks pendek:", "tags": "#️⃣ Tagar:"}
PICTURE_LIMIT = 200


def post_text(draft):
    """The words posted: the long text (or the short one) and the hashtags, from a kept draft."""
    parts = {}
    for block in str(draft or "").split("\n\n"):
        for key, title in SECTIONS.items():
            if block.startswith(title):
                parts[key] = block[len(title):].strip()
    body = parts.get("long") or parts.get("short") or ""
    return "\n\n".join(part for part in (body, parts.get("tags", "")) if part)


def picture_for(row, pictures):
    """The picture made from this draft, else the newest one of its product; None when there is none."""
    made = [item for item in pictures if item.get("draft_number") == row["number"]]
    made = made or [item for item in pictures if item.get("product_id") == row.get("product_id")]
    return made[0] if made else None


class SocialPoster:
    """`publisher`: has post(service, text, picture, filename) -> (account names, problem or None); raises
    (with a safe message) only when no account took the post.
    `read`: reads a stored picture file (bytes)."""

    def __init__(self, transactions, publisher, read=None):
        self._transactions = transactions
        self._publisher = publisher
        self._read = read or (lambda path: Path(path).read_bytes())

    def press(self, actor, data):
        pressed = PRESS.fullmatch(data or "")
        if pressed is None:
            return []
        number = int(pressed.group("number"))
        if not _private(actor):
            return [Reply(actor.chat_id, DENIED)]
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None:
                return [Reply(actor.chat_id, DENIED)]
            if access[0] not in ROLES:
                return [Reply(actor.chat_id, ONLY)]
            if not tx.content_ready():
                return [Reply(actor.chat_id, NOT_READY)]
            row = tx.content_draft(number)
            if row is None:
                return [Reply(actor.chat_id, f"Draf D-{number} tidak ada.")]
            if row.get("used_at"):
                return [Reply(actor.chat_id, f"Draf D-{number} sudah ditandai dipakai {row['used_at']:%d-%m-%Y}; "
                                             "tidak dikirim lagi.")]
            pictures = tx.product_images(PICTURE_LIMIT) if tx.images_ready() else []
        if self._publisher is None:
            return [Reply(actor.chat_id, NO_BUFFER)]
        channel = row["channel"]
        if channel not in SENDABLE:
            return [Reply(actor.chat_id, YOUTUBE)]
        text = post_text(row["draft"])
        if not text:
            return [Reply(actor.chat_id, f"Draf D-{number} tidak punya teks untuk diposting.")]
        found = picture_for(row, pictures)
        picture, filename = None, "gambar.jpg"
        if found is not None:
            path = found["tall_path"] if channel == "tiktok" else found["square_path"]
            try:
                picture, filename = self._read(path), Path(path).name
            except OSError:
                picture = None
        if picture is None and channel in ("instagram", "tiktok"):
            return [Reply(actor.chat_id, NEED_PICTURE.format(channel=LABELS[channel], number=number))]
        try:
            accounts, problem = self._publisher.post(channel, text, picture, filename)
        except Exception as error:  # the publisher's own errors carry a safe message (`shown`)
            reason = str(error) if getattr(error, "shown", False) else "Buffer tidak menjawab"
            return [Reply(actor.chat_id, FAILED.format(reason=reason, number=number))]
        with self._transactions() as tx:
            tx.mark_content_used(number, operator_reference(actor.user_id))
        with_picture = " dengan gambar" if picture is not None else ""
        return [Reply(actor.chat_id,
                      f"📤 Draf D-{number}{with_picture} masuk antrean Buffer untuk {LABELS[channel]}: "
                      f"{', '.join(accounts)}. Buffer memposting sesuai jadwal antreannya; ubah atau hapus di "
                      "Buffer bila perlu. Draf ditandai sudah dipakai."
                      + (f"\n⚠️ Akun lain belum masuk ({problem}); kirim ke akun itu langsung dari Buffer."
                         if problem else ""))]
