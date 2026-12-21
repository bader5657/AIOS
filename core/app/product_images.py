"""Digital Asset Generator AS1–AS3: gambar produk siap posting (docs/business/aset_digital.md).

Owner 2026-12-21: Digital Asset Generator (Blueprint priority 3) after Pembuat Konten; no product name in any
content ("untuk nama jangan di pakai di konten manapun karena tidak umum"; "cukup kardus + ukuran"); YouTube is
Shorts only, so every picture is made at once in two sizes; white and dark blue.

- AS1, a photo with the caption `gambar <produk> [polos|bingkai|label] [tulisan: ...]`: the original is kept
  first (Universal Ingestion: store the original before processing), then code on this server makes the
  square and the tall picture. Words on the picture come from AIOS data: "Kardus ukuran <size>", "Ready stock"
  when the product is in stock, and the Owner's one line; never a price, a phone, an account or the name.
- The same command without a photo uses the product's newest photo again.
- AS2, the 🖼️ Buat gambar button under a content draft (KT1): the draft's product and title.
- AS3, `gambar` lists the pictures made; `gambar G-3` sends one again. Kept by migration 0040.

Owner and Admins only. Nothing leaves this server; no AI.
"""
from difflib import get_close_matches
from pathlib import Path
import re
import uuid

from core.app import content
from core.app.business_members import DENIED, Reply, _private
from core.app.goods_export import Document
from core.app.goods_receipt import _access, operator_reference

ROLES = ("owner", "admin")
DOCUMENT_ROOT = Path("/opt/aios/data/documents")
ORIGINALS = DOCUMENT_ROOT / "images"
MADE = DOCUMENT_ROOT / "images" / "aset"
MAX_WORDS = 60
LISTED = 10
DEFAULT_STYLE = "label"

MAKE = re.compile(r"(?:buat(?:kan)? )?gambar (?P<product>.+?)(?: (?P<style>polos|bingkai|label))?"
                  r"(?: (?P<white>latar putih|tanpa latar|hapus latar))?(?: tulisan:? ?(?P<words>.+))?",
                  re.IGNORECASE | re.DOTALL)
LIST = ("gambar", "daftar gambar", "gambar produk")
SEND = re.compile(r"gambar g-? ?(?P<number>[0-9]{1,7})", re.IGNORECASE)
PRESS = re.compile(r"gb:d:(?P<number>[0-9]{1,7})")
TITLE = re.compile(r"🎯 Judul:\n(?P<title>[^\n]+)")
BUTTON = "🖼️ Buat gambar"
USES = {"persegi": "Instagram/Facebook feed", "tegak": "Story, Reels, TikTok, YouTube Shorts"}

ONLY = "Hanya Owner dan Admin yang membuat gambar produk."
NOT_READY = "Gambar produk belum dipasang di server (migrasi 0040)."
HOW = ("Cara membuat gambar produk: kirim foto produk dengan keterangan gambar <nama produk> [polos, bingkai, "
       "atau label] [latar putih] [tulisan: ...].\nContoh: gambar Produk Uji A label latar putih tulisan: promo "
       "akhir tahun\nlatar putih = latar belakang foto dihapus, diganti putih.\n"
       "Di web: 🏷️ Produk → 🖼️ Gambar → ➕ Tambah. Dibuat dua ukuran sekaligus: persegi (Instagram/Facebook) dan "
       "tegak (Story, Reels, TikTok, YouTube Shorts). Nama produk tidak ditulis di gambar.")
NO_REMOVER = "Hapus latar belum dipasang di server, jadi latar foto tetap seperti aslinya."
NO_PHOTO = ("Belum ada foto untuk produk ini. Kirim fotonya dulu dengan keterangan gambar <nama produk>, atau di "
            "web: 🖼️ Gambar → ➕ Tambah.")
BAD_PHOTO = "Foto tidak bisa dibaca. Kirim foto JPG atau PNG."
NONE_YET = "Belum ada gambar produk. " + HOW
DONE = ("🖼️ Gambar G-{number}: {public} · {style}. Dua ukuran: persegi (Instagram/Facebook feed) dan tegak "
        "(Story, Reels, TikTok, YouTube Shorts). Unduh, lalu posting sendiri. Tanpa harga, tanpa nama produk.")


def _key(text):
    return " ".join(str(text or "").split())


def command_kind(text, photo=False):
    """("make", product, style, words, white) | ("list",) | ("send", number) | ("how",) | None. With a photo only
    "make" (or "how" for a bare `gambar`) counts."""
    key = _key(text)
    if not key:
        return None
    if key.casefold().rstrip("?.!") in LIST:
        return ("how",) if photo else ("list",)
    sent = SEND.fullmatch(key)
    if sent and not photo:
        return ("send", int(sent.group("number")))
    made = MAKE.fullmatch(key)
    if made:
        product = made.group("product").strip(" ,.:")
        style = (made.group("style") or DEFAULT_STYLE).casefold()
        words = _key(made.group("words"))[:MAX_WORDS]
        if product:
            return ("make", product, style, words, made.group("white") is not None)
    return None


def lines(size, ready, words, hidden=()):
    """The words on a picture: "Kardus ukuran …", "Ready stock" when in stock, the Owner's line (cleaned)."""
    found = [content.public_name(size).capitalize()]
    if ready:
        found.append("Ready stock")
    hidden = tuple(" ".join(str(name).split()).casefold() for name in hidden if name and len(str(name).strip()) >= 4)
    extra = content._clean(words, MAX_WORDS, hidden) if words else ""
    if extra:
        found.append(extra.split("\n")[0])
    return found


class FileStore:
    """Files on disk under /opt/aios/data/documents/images; never overwritten."""

    def save(self, data, folder, suffix):
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{uuid.uuid4()}{suffix}"
        with path.open("xb") as file:
            file.write(data)
        return str(path)

    def read(self, path):
        found = Path(path).resolve()
        if DOCUMENT_ROOT.resolve() not in found.parents:
            raise ValueError("not an AIOS document")
        return found.read_bytes()


class ImageMaker:
    def __init__(self, transactions, render, store=None, remove=None):
        """render(photo bytes, style, lines) -> [(size name, jpeg bytes, use)]: core.adapters.image_render.make_all
        (Pillow lives in the adapter). remove(photo bytes) -> photo bytes on white (AS4,
        core.adapters.background_removal), or None when not installed."""
        self._transactions = transactions
        self._render = render
        self._remove = remove
        self._store = store or FileStore()

    def handle(self, actor, text, photo=None):
        """Replies and Documents for a typed line or a captioned photo (bytes); [] when not for this part."""
        kind = command_kind(text, photo is not None)
        if kind is None:
            return []
        if not _private(actor):
            return [Reply(actor.chat_id, DENIED)]
        with self._transactions() as tx:
            refused = self._refused(tx, actor)
            if refused:
                return [Reply(actor.chat_id, refused)]
            if kind[0] == "how":
                return [Reply(actor.chat_id, HOW)]
            if kind[0] == "list":
                return [Reply(actor.chat_id, self._list(tx.product_images(LISTED)))]
            if kind[0] == "send":
                found = tx.product_image(kind[1])
                if found is None:
                    return [Reply(actor.chat_id, f"Gambar G-{kind[1]} tidak ada.")]
                return self._send(actor, found)
            products = tx.products()
            stock = {row[0]: row[3] for row in tx.product_stock()} if tx.product_stock_ready() else {}
            _, name, style, words, white = kind
            by_name = {_key(row[1]).casefold(): row for row in products}
            product = by_name.get(_key(name).casefold())
            if product is None:
                close = get_close_matches(_key(name).casefold(), list(by_name), n=3, cutoff=0.6)
                hint = (" Maksudnya: " + ", ".join(by_name[item][1] for item in close) + "?") if close else ""
                return [Reply(actor.chat_id, f"Produk \"{name}\" tidak ada di daftar produk.{hint}")]
            original = None if photo is not None else tx.latest_product_photo(product[0])
        if photo is None and original is None:
            return [Reply(actor.chat_id, NO_PHOTO)]
        return self._make(actor, product, (stock.get(product[0]) or 0) > 0, style, words, photo, original,
                          white=white)

    def press(self, actor, data):
        """AS2: 🖼️ Buat gambar under a content draft: its product's newest photo, with the draft's title."""
        pressed = PRESS.fullmatch(data or "")
        if pressed is None:
            return []
        if not _private(actor):
            return [Reply(actor.chat_id, DENIED)]
        number = int(pressed.group("number"))
        with self._transactions() as tx:
            refused = self._refused(tx, actor)
            if refused:
                return [Reply(actor.chat_id, refused)]
            draft = tx.content_draft(number) if tx.content_ready() else None
            if draft is None:
                return [Reply(actor.chat_id, f"Draf D-{number} tidak ada.")]
            product = next((row for row in tx.products() if str(row[0]) == str(draft.get("product_id"))), None)
            if product is None:
                return [Reply(actor.chat_id, "Produk draf ini sudah tidak ada di daftar produk.")]
            stock = {row[0]: row[3] for row in tx.product_stock()} if tx.product_stock_ready() else {}
            original = tx.latest_product_photo(product[0])
        if original is None:
            return [Reply(actor.chat_id, NO_PHOTO)]
        title = TITLE.search(draft["draft"])
        return self._make(actor, product, (stock.get(product[0]) or 0) > 0, DEFAULT_STYLE,
                          title.group("title") if title else "", None, original, number)

    @staticmethod
    def _refused(tx, actor):
        access = _access(tx, actor.user_id)
        if access is None:
            return DENIED
        if access[0] not in ROLES:
            return ONLY
        if not tx.images_ready():
            return NOT_READY
        return None

    def _make(self, actor, product, ready, style, words, photo, original, draft=None, white=False):
        source = photo if photo is not None else self._store.read(original)
        shown = lines(product[2], ready, words, (product[1],))
        note = ""
        try:
            if white and self._remove is not None:  # AS4: the original is still kept as it came
                source = self._remove(source)
                note = " Latar dibuat putih."
            elif white:
                note = " " + NO_REMOVER
            made = self._render(source, style, shown)
        except ValueError:
            return [Reply(actor.chat_id, BAD_PHOTO)]
        if photo is not None:  # the original first, as it came
            original = self._store.save(photo, ORIGINALS, ".png" if photo.startswith(b"\x89PNG") else ".jpg")
        paths = {name: self._store.save(data, MADE, ".jpg") for name, data, _ in made}
        with self._transactions() as tx:
            number = tx.add_product_image(product[0], product[1], style, " · ".join(shown[1:]) or None, original,
                                          paths["persegi"], paths["tegak"], draft,
                                          operator_reference(actor.user_id))
        print(f"Images: G-{number} made", flush=True)
        caption = DONE.format(number=number, public=content.public_name(product[2]), style=style) + note
        return [Reply(actor.chat_id, caption)] + [
            Document(actor.chat_id, f"gambar-G{number}-{name}.jpg", data, f"G-{number} {name}: {use}")
            for name, data, use in made]

    def _send(self, actor, row):
        files = []
        for name, path in (("persegi", row["square_path"]), ("tegak", row["tall_path"])):
            use = USES[name]
            try:
                files.append(Document(actor.chat_id, f"gambar-G{row['number']}-{name}.jpg", self._store.read(path),
                                      f"G-{row['number']} {name}: {use}"))
            except (OSError, ValueError):
                return [Reply(actor.chat_id, f"File gambar G-{row['number']} tidak ditemukan di server.")]
        return [Reply(actor.chat_id, f"🖼️ Gambar G-{row['number']} ({row['product_name']}, {row['style']}).")] + files

    @staticmethod
    def _list(rows):
        if not rows:
            return NONE_YET
        lines_ = ["🖼️ Gambar produk terbaru (ketik gambar G-angka untuk mengunduh lagi):"]
        for row in rows:
            lines_.append(f"- G-{row['number']} {row['created_at']:%d-%m} {row['product_name']} · {row['style']}"
                          + (f" · dari draf D-{row['draft_number']}" if row.get("draft_number") else ""))
        return "\n".join(lines_)
