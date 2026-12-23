"""Pembuat Konten KT1 (Content Production System, docs/business/pembuat_konten.md).

Blueprint v1 "Short-Term Priorities" 2; approved by the Owner 2026-12-20 ("Kt 1 -3 setuju"). For one product the
AI writes three ready-to-copy drafts (short, long, hashtags; for TikTok and YouTube also a title and a short
video script) to post on Instagram, Facebook, TikTok or YouTube. AIOS never posts anything.

What goes to the AI is only: the product's name and size, whether it is ready in stock (yes/no, never the
number), the channel, the style and the Owner's note. Never a price (Owner: "Jangan ditulis, selalu tanpa
harga"), stock figures, costs or any money record; a draft that still shows a price, a phone number or an
account is cut before it is shown. The best Claude model writes first ("yang terbaik saja"); the local AI on
this server writes when Claude does not answer. Drafts are kept (migration 0039) so they can be found again.

Commands, Owner and Admins: `buat konten <produk> untuk <instagram|facebook|tiktok|youtube> [santai|resmi]
[catatan: ...]`, `konten` (the newest drafts) and `konten D-12` (one draft in full).
"""
from difflib import get_close_matches
import re

from core.app import business_voice, owner_directives
from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import _access, operator_reference

CHANNELS = {"instagram": "Instagram", "ig": "Instagram", "facebook": "Facebook", "fb": "Facebook",
            "tiktok": "TikTok", "youtube": "YouTube", "yt": "YouTube"}
CHANNEL_KEYS = {"Instagram": "instagram", "Facebook": "facebook", "TikTok": "tiktok", "YouTube": "youtube"}
VIDEO = {"tiktok", "youtube"}
STYLES = ("santai", "resmi")
ROLES = ("owner", "admin")
MAX_NOTE = 300
MAX_PART = 2500
MAX_TAGS = 15
MAX_DRAFT = 8000
LISTED = 10

MAKE = re.compile(
    r"buat(?:kan)?(?: draf)? konten (?P<product>.+?) untuk (?P<channel>" + "|".join(CHANNELS) + r")"
    r"(?: (?P<style>santai|resmi))?(?: catatan:? ?(?P<note>.+))?", re.IGNORECASE | re.DOTALL)
LIST = ("konten", "draf konten", "daftar konten")
POST = re.compile(r"kirim (?:konten |draf )?d-? ?(?P<number>[0-9]{1,7})(?: ke)? buffer", re.IGNORECASE)  # KT4
SHOW = re.compile(r"konten d-? ?(?P<number>[0-9]{1,7})", re.IGNORECASE)
# KT3: mark a draft used, and find drafts by a word.
USE = re.compile(r"(?:pakai konten|tandai konten|konten dipakai|sudah dipakai) d-? ?(?P<number>[0-9]{1,7})",
                 re.IGNORECASE)
# Creative Agent CR2 (docs/business/creative_agent.md): a short video idea is a TikTok draft (title and scenes),
# usable for Reels and YouTube Shorts too.
VIDEO_IDEA = re.compile(r"(?:buat(?:kan)? )?ide video (?P<product>.+)", re.IGNORECASE | re.DOTALL)
VIDEO_NOTE = "ide video pendek tegak 15–30 detik untuk TikTok, Reels, dan YouTube Shorts; adegan jelas dan mudah direkam dengan HP"
SEARCH = re.compile(r"cari (?:draf )?konten (?P<words>.{2,60})", re.IGNORECASE)
PRESS = re.compile(r"kt:p:(?P<number>[0-9]{1,7})")
USE_BUTTON = "✅ Tandai sudah dipakai"
SEARCHED = 10

# Cut from every draft: the Owner never wants a price, and Arahan Owner A3 forbids phones and accounts.
PRICE = re.compile(r"rp\.? ?[0-9]|[0-9]{1,3}(?:[.,][0-9]{3})+|[0-9]+ ?(?:rb|ribu|jt|juta)\b|harga", re.IGNORECASE)
CONTACT = re.compile(r"(?:\+?62|0)8[0-9 -]{7,}|[0-9]{9,}|rekening|no\.? ?rek", re.IGNORECASE)

ONLY = "Hanya Owner dan Admin yang membuat konten."
NOT_READY = "Pembuat Konten belum dipasang di server (migrasi 0039)."
NO_AI = "Pembuat Konten belum aktif: AI penulis belum tersedia di server."
FAILED = "AI belum bisa membuat draf sekarang. Coba lagi beberapa menit lagi."
HOW = ("Cara membuat draf konten: buat konten <nama produk> untuk <instagram, facebook, tiktok, atau youtube> "
       "[santai atau resmi] [catatan: ...]\nContoh: buat konten Inner EF Pelangi untuk instagram santai catatan: "
       "promo akhir tahun\nDi web: 🏷️ Produk → 📣 Konten → ➕ Tambah.")
NONE_YET = "Belum ada draf konten. " + HOW
FOOTER = ("Salin lalu posting sendiri, atau tekan 📤 Kirim ke Buffer bila tombolnya ada (teks panjang, tagar, dan "
          "gambar draf ini ikut). Draf ini tanpa harga.")

SCHEMA = {"type": "object", "properties": {
    "judul": {"type": "string"}, "pendek": {"type": "string"}, "panjang": {"type": "string"},
    "tagar": {"type": "array", "items": {"type": "string"}}, "naskah": {"type": "string"}},
    "required": ["judul", "pendek", "panjang", "tagar", "naskah"]}
INSTRUCTIONS = (
    "Kamu penulis konten promosi untuk usaha kecil di Indonesia yang membuat dan menjual kardus, kotak, dan "
    "kemasan. Pembeli yang dituju: semua (pabrik dan pengrajin, toko, reseller, pembeli eceran). Tulis dalam "
    "bahasa Indonesia, gaya {style}, untuk {channel}. Pakai hanya FAKTA di bawah; jangan mengarang ukuran, bahan, "
    "atau keunggulan yang tidak disebut. Sebut produk seperti di FAKTA (kardus dan ukurannya); JANGAN menulis "
    "nama produk lain, kode, atau merek. JANGAN menulis harga, angka rupiah, diskon dalam rupiah, nomor telepon, "
    "nomor rekening, alamat, atau tautan; ajakan cukup \"pesan lewat DM\" atau \"hubungi kami\". Jangan "
    "menjanjikan hal yang tidak pasti.\n"
    "Isi JSON:\n"
    "- judul: judul singkat (untuk TikTok dan YouTube; untuk yang lain boleh kosong)\n"
    "- pendek: teks pendek 1 sampai 3 kalimat, cocok untuk caption singkat\n"
    "- panjang: teks lebih lengkap 4 sampai 8 kalimat, boleh dengan emoji secukupnya\n"
    "- tagar: 5 sampai 12 tagar tanpa spasi, diawali #\n"
    "- naskah: {script}\n"
    "Jawab hanya JSON.\n\nFAKTA:\n")
SCRIPT = ("naskah video singkat 15 sampai 45 detik, adegan per adegan (apa yang direkam dan teks/suara di tiap "
          "adegan)")
NO_SCRIPT = "teks kosong"
# Owner 2026-12-21: "untuk YouTube buat YouTube short saja": a vertical short video, like TikTok.
SHORTS = "YouTube Shorts (video tegak pendek)"


def _key(text):
    return " ".join(str(text or "").split())


def command_kind(text):
    """("make", product, channel, style, note) | ("list",) | ("show", number) | ("use", number)
    | ("post", number) (KT4, answered by core.app.social_posting) | ("search", words) | ("how",) | None."""
    key = _key(text)
    if not key:
        return None
    if key.casefold().rstrip("?.!") in LIST:
        return ("list",)
    posted = POST.fullmatch(key)
    if posted:
        return ("post", int(posted.group("number")))
    asked = SHOW.fullmatch(key)
    if asked:
        return ("show", int(asked.group("number")))
    used = USE.fullmatch(key)
    if used:
        return ("use", int(used.group("number")))
    searched = SEARCH.fullmatch(key)
    if searched:
        return ("search", searched.group("words").strip())
    video = VIDEO_IDEA.fullmatch(key)
    if video and video.group("product").strip(" ,.:"):
        return ("make", video.group("product").strip(" ,.:"), "TikTok", "santai", VIDEO_NOTE)
    made = MAKE.fullmatch(key)
    if made:
        product = made.group("product").strip(" ,.:")
        channel = CHANNELS[made.group("channel").casefold()]
        style = (made.group("style") or "santai").casefold()
        note = (made.group("note") or "").strip()[:MAX_NOTE]
        if product:
            return ("make", product, channel, style, note)
    if key.casefold().startswith(("buat konten", "buatkan konten", "buat draf konten")):
        return ("how",)
    return None


def _hides(line, hidden):
    plain = " ".join(line.split()).casefold()
    return any(name and name in plain for name in hidden)


def _clean(text, limit=MAX_PART, hidden=()):
    """The text without lines that show a price, a phone number, an account or a hidden name."""
    kept = [line for line in str(text or "").replace("\r", "").split("\n")
            if not PRICE.search(line) and not CONTACT.search(line) and not _hides(line, hidden)]
    return "\n".join(kept).strip()[:limit]


def _tags(tags, hidden=()):
    found = []
    squeezed = {re.sub(r"[^0-9a-z]", "", name) for name in hidden} - {""}
    for tag in tags if isinstance(tags, list) else []:
        tag = "#" + re.sub(r"[^0-9A-Za-z_]", "", str(tag).lstrip("#"))
        if len(tag) > 1 and tag.casefold() not in {item.casefold() for item in found} and not PRICE.search(tag) \
                and not any(name in tag.casefold() for name in squeezed):
            found.append(tag[:40])
    return found[:MAX_TAGS]


WRITERS = {"claude": "Claude", "lokal": "AI lokal"}
LABELS = {key: label for label, key in CHANNEL_KEYS.items()}


def heading(row):
    """The first line of a kept draft: number, product, channel, style and who wrote it."""
    return (f"📣 Draf konten D-{row['number']} · {row['product_name']} · {LABELS[row['channel']]} · "
            f"{row['style']} (ditulis {WRITERS[row['written_by']]})")


def shown(row):
    used = f"\n\n✅ Sudah dipakai {row['used_at']:%d-%m-%Y}." if row.get("used_at") else ""
    return heading(row) + "\n\n" + row["draft"] + used


IMAGE_BUTTON = "🖼️ Buat gambar"  # AS2 (docs/business/aset_digital.md), answered by core.app.product_images


# KT4 (docs/business/pembuat_konten.md), answered by core.app.social_posting; Buffer takes these networks.
POST_BUTTON = "📤 Kirim ke Buffer"
SENDABLE = ("instagram", "facebook", "tiktok")


def _buttons(row, posting=False):
    """✅ Tandai sudah dipakai (KT3) until it is; 🖼️ Buat gambar from the draft's product (AS2); 📤 Kirim ke
    Buffer (KT4) when Buffer is connected, the draft is not used yet and Buffer takes its network."""
    image = (IMAGE_BUTTON, f"gb:d:{row['number']}")
    if row.get("used_at"):
        return (image,)
    post = ((POST_BUTTON, f"kt:b:{row['number']}"),) if posting and row.get("channel") in SENDABLE else ()
    return ((USE_BUTTON, f"kt:p:{row['number']}"), image) + post


def public_name(size):
    """How content calls a product (Owner 2026-12-21: "cukup kardus + ukuran")."""
    return f"kardus ukuran {size}" if size else "kardus"


def draft_text(channel, answer, hidden=()):
    """The draft body as it is kept (without its heading); None when the AI gave nothing usable."""
    hidden = tuple(" ".join(str(name).split()).casefold() for name in hidden if name and len(str(name).strip()) >= 4)
    short, long = _clean(answer.get("pendek"), hidden=hidden), _clean(answer.get("panjang"), hidden=hidden)
    if not short and not long:
        return None
    video = CHANNEL_KEYS[channel] in VIDEO
    parts = []
    title = _clean(answer.get("judul"), 150, hidden)
    if video and title:
        parts.append(f"🎯 Judul:\n{title}")
    if short:
        parts.append(f"1️⃣ Teks pendek:\n{short}")
    if long:
        parts.append(f"2️⃣ Teks panjang:\n{long}")
    found = answer.get("tagar") if isinstance(answer.get("tagar"), list) else []
    tags = _tags(business_voice.fixed_tags() + found, hidden)  # CR5: the fixed tags first, through the same guards
    if tags:
        parts.append("#️⃣ Tagar:\n" + " ".join(tags))
    script = _clean(answer.get("naskah"), hidden=hidden)
    if video and script:
        parts.append(f"🎬 Naskah video:\n{script}")
    parts.append(FOOTER)
    return "\n\n".join(parts)[:MAX_DRAFT]


def facts(product, ready):
    """The only facts the AI reads: never a price, a stock figure or a money record. Never the product's own
    name either (Owner 2026-12-21: "untuk nama jangan di pakai di konten manapun karena tidak umum"): the
    product is "kardus" with its size."""
    size = product[2]
    lines = [f"- Produk: {public_name(size)}"]
    if ready is True:
        lines.append("- Stok: ready (siap kirim)")
    return "\n".join(lines)


class ContentMaker:
    """`models`: (name, model) pairs tried in order; each model has answer(instructions, sentence, schema)."""

    def __init__(self, transactions, models=(), posting=False):
        self._transactions = transactions
        self._models = tuple(models)
        self._posting = posting  # KT4: Buffer is connected, so drafts get 📤 Kirim ke Buffer

    @property
    def writers(self):
        return tuple(name for name, _ in self._models)

    def handle(self, actor, text):
        kind = command_kind(text)
        if kind is None:
            return []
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
            if kind[0] == "how":
                return [Reply(actor.chat_id, HOW)]
            if kind[0] == "post":  # the adapter hands this to the poster; here only when Buffer is not set up
                return [Reply(actor.chat_id, "Sambungan Buffer belum aktif di server (kunci Buffer belum dipasang).")]
            if kind[0] == "list":
                return [Reply(actor.chat_id, self._list(tx.content_drafts(LISTED)))]
            if kind[0] == "show":
                found = tx.content_draft(kind[1])
                if found is None:
                    return [Reply(actor.chat_id, f"Draf D-{kind[1]} tidak ada.")]
                return [Reply(actor.chat_id, shown(found), _buttons(found, self._posting))]
            if kind[0] == "use":
                return [Reply(actor.chat_id, self._use(tx, actor, kind[1]))]
            if kind[0] == "search":
                return [Reply(actor.chat_id, self._list(tx.search_content_drafts(kind[1], SEARCHED), kind[1]))]
            products = tx.products()
            stock = {row[0]: row[3] for row in tx.product_stock()} if tx.product_stock_ready() else {}
        found = self._make(actor, kind[1:], products, stock)
        if isinstance(found, str):
            return [Reply(actor.chat_id, found)]
        return [Reply(actor.chat_id, shown(found), _buttons(found, self._posting))]

    def press(self, actor, data):
        """The ✅ Tandai sudah dipakai button: the same as `pakai konten D-n`."""
        pressed = PRESS.fullmatch(data or "")
        if pressed is None:
            return []
        return self.handle(actor, f"pakai konten D-{pressed.group('number')}")

    @staticmethod
    def _use(tx, actor, number):
        found = tx.content_draft(number)
        if found is None:
            return f"Draf D-{number} tidak ada."
        if found.get("used_at"):
            return f"Draf D-{number} sudah ditandai dipakai {found['used_at']:%d-%m-%Y}."
        tx.mark_content_used(number, operator_reference(actor.user_id))
        return (f"✅ Draf D-{number} ({found['product_name']}, {LABELS[found['channel']]}) ditandai sudah dipakai. "
                "Ide konten Senin tidak mengusulkan produk ini selama 2 minggu.")

    @staticmethod
    def _list(rows, words=None):
        if not rows:
            return f"Tidak ada draf konten dengan kata \"{words}\"." if words else NONE_YET
        lines = [f"📣 Draf konten dengan kata \"{words}\":" if words else
                 "📣 Draf konten terbaru (ketik konten D-angka untuk isi lengkapnya, cari konten <kata> untuk "
                 "mencari):"]
        for row in rows:
            used = " · sudah dipakai" if row.get("used_at") else ""
            lines.append(f"- D-{row['number']} {row['created_at']:%d-%m} {row['product_name']} · "
                         f"{LABELS[row['channel']]}{used}")
        return "\n".join(lines)

    def _make(self, actor, wanted, products, stock):
        name, channel, style, note = wanted
        if not self._models:
            return NO_AI
        by_name = {_key(row[1]).casefold(): row for row in products}
        product = by_name.get(_key(name).casefold())
        if product is None:
            close = get_close_matches(_key(name).casefold(), list(by_name), n=3, cutoff=0.6)
            hint = (" Maksudnya: " + ", ".join(by_name[item][1] for item in close) + "?") if close else ""
            return f"Produk \"{name}\" tidak ada di daftar produk.{hint}"
        quantity = stock.get(product[0])
        ready = quantity is not None and quantity > 0
        video = CHANNEL_KEYS[channel] in VIDEO
        instructions = owner_directives.block("konten") + business_voice.block() + INSTRUCTIONS.format(
            style=style, channel=SHORTS if channel == "YouTube" else channel, script=SCRIPT if video else NO_SCRIPT)
        request = facts(product, ready) + (f"\n- Catatan Owner: {note}" if note else "")
        for writer, model in self._models:
            try:
                answer = model.answer(instructions, request, SCHEMA)
            except Exception as error:
                print(f"Content: {writer} unavailable ({type(error).__name__})", flush=True)
                continue
            body = draft_text(channel, answer, (product[1],)) if isinstance(answer, dict) else None
            if body is None:
                continue
            row = {"product_name": product[1], "channel": CHANNEL_KEYS[channel], "style": style, "draft": body,
                   "written_by": "claude" if writer == "Claude" else "lokal"}
            with self._transactions() as tx:
                row["number"] = tx.add_content_draft(product[0], row["product_name"], row["channel"], style,
                                                     note or None, body, row["written_by"],
                                                     operator_reference(actor.user_id))
            print(f"Content: draft written by {writer}", flush=True)
            return row
        return FAILED
