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

Katalog AS5 (Owner 2026-12-22, docs/business/aset_digital.md), two kinds:
- Social media: `katalog <produk>` asks the content writers (the best Claude model, else the local AI; they read
  only "kardus" with its size and whether it is ready, as in KT1) for up to three short supporting lines; the
  Owner keeps them with ✅ or sends `katalog <produk> keterangan: baris 1; baris 2; baris 3` after changing them.
  The picture: the product's newest photo, under it the size as P × L × T and the lines; never a name or a price.
- Website: core.app.web_data catalog (photo, name, size, price), shown and downloaded on the web page 🗂️ Katalog.
"""
from collections import OrderedDict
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

MAKE = re.compile(r"(?:buat(?:kan)? )?gambar (?P<product>.+?)(?: (?P<style>polos|bingkai|label|katalog))?"
                  r"(?: (?P<white>latar putih|tanpa latar|hapus latar))?(?: tulisan:? ?(?P<words>.+))?",
                  re.IGNORECASE | re.DOTALL)
LIST = ("gambar", "daftar gambar", "gambar produk")
SEND = re.compile(r"gambar g-? ?(?P<number>[0-9]{1,7})", re.IGNORECASE)
PRESS = re.compile(r"gb:d:(?P<number>[0-9]{1,7})")
DRAFT = re.compile(r"(?:buat(?:kan)? )?gambar d-? ?(?P<number>[0-9]{1,7})", re.IGNORECASE)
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
DRAFT_NO_PHOTO = ("Produk draf D-{number} belum punya foto. Kirim fotonya dengan keterangan gambar D-{number} "
                  "(di web: 📎 Kirim berkas di halaman ini, isi keterangan gambar D-{number}). Gambarnya langsung "
                  "dibuat untuk draf ini, lalu tekan 📤 Kirim ke Buffer di bawah draf.")
BAD_PHOTO = "Foto tidak bisa dibaca. Kirim foto JPG atau PNG."
NONE_YET = "Belum ada gambar produk. " + HOW
DONE = ("🖼️ Gambar G-{number}: {public} · {style}. Dua ukuran: persegi (Instagram/Facebook feed) dan tegak "
        "(Story, Reels, TikTok, YouTube Shorts). Unduh, lalu posting sendiri. Tanpa harga, tanpa nama produk.")


CATALOG = re.compile(r"katalog (?P<product>.+?)(?: keterangan ?:? ?(?P<lines>.+))?", re.IGNORECASE | re.DOTALL)
CATALOG_PRESS = re.compile(r"kk:(?P<number>[0-9]{1,7})")
CATALOG_BUTTON = "✅ Buat gambar dengan keterangan ini"
CATALOG_LINES = 3
CATALOG_LINE = 40
PROPOSALS = 50
CATALOG_NOT_READY = "Katalog media sosial belum dipasang di server (migrasi 0044)."
CATALOG_NO_AI = ("AI penulis belum tersedia. Tulis keterangannya sendiri: katalog <nama produk> keterangan: "
                 "baris 1; baris 2; baris 3")
CATALOG_FAILED = ("AI belum bisa mengusulkan keterangan sekarang. Coba lagi nanti, atau tulis sendiri: "
                  "katalog <nama produk> keterangan: baris 1; baris 2; baris 3")
CATALOG_GONE = "Usulan ini sudah kedaluwarsa. Minta lagi: katalog <nama produk>."
PLAIN_CATALOG = "Produk tidak bisa dipotong dari latarnya, jadi dipakai gambar polos."
CHECK_ADVICE = "Gambar tetap dibuat; sebaiknya foto ulang lalu kirim lagi sebelum diposting."
CATALOG_SCHEMA = {"type": "object", "properties": {"keterangan": {"type": "array", "items": {"type": "string"}}},
                  "required": ["keterangan"]}
CATALOG_INSTRUCTIONS = (
    "Kamu menulis keterangan singkat untuk gambar katalog media sosial usaha kecil di Indonesia yang membuat "
    "kardus dan kemasan. Di gambar sudah ada foto dan ukuran kardusnya. Tulis 3 keterangan pendukung, "
    "masing-masing paling banyak 35 huruf, bahasa Indonesia sederhana, mis. kegunaan, bahan kokoh, siap kirim, "
    "bisa pesan ukuran lain. Pakai hanya FAKTA; JANGAN menulis harga, angka rupiah, nama produk, merek, nomor "
    "telepon, rekening, alamat, atau tautan. Jawab hanya JSON: {\"keterangan\": [\"...\", \"...\", \"...\"]}"
    "\n\nFAKTA:\n")


def dimensions(size):
    """A product's size as on the catalog: "29x15,5x9,5" -> "P 29 x L 15,5 x T 9,5 cm"; other text as it is."""
    numbers = [number.replace(".", ",") for number in re.findall(r"[0-9]+(?:[.,][0-9]+)?", str(size or ""))]
    if len(numbers) == 3 and re.fullmatch(r"[0-9.,\s×xX*cmCM]+", str(size).strip()):
        return f"P {numbers[0]} x L {numbers[1]} x T {numbers[2]} cm"  # "×" is missing in the picture font
    if len(numbers) == 2 and re.fullmatch(r"[0-9.,\s×xX*cmCM]+", str(size).strip()):
        return f"P {numbers[0]} x L {numbers[1]} cm"
    return " ".join(str(size or "").split())


def catalog_lines(lines, hidden=()):
    """The supporting lines kept: no price, phone, account or the product's name; at most three, short."""
    found = []
    for line in lines:
        line = content._clean(" ".join(str(line).split()).strip(" -•;"), CATALOG_LINE + 20, hidden)
        if line and len(line) <= CATALOG_LINE + 20 and line.casefold() not in {item.casefold() for item in found}:
            found.append(line[:CATALOG_LINE])
    return found[:CATALOG_LINES]


def _key(text):
    return " ".join(str(text or "").split())


def command_kind(text, photo=False):
    """("make", product, style, words, white) | ("draft", number) | ("list",) | ("send", number) | ("how",) |
    None. With a photo only "make", "draft" (or "how" for a bare `gambar`) counts."""
    key = _key(text) if not str(text or "").lower().lstrip().startswith("katalog") else str(text).strip()
    if not key:
        return None
    catalog = CATALOG.fullmatch(key)
    if catalog:
        product = _key(catalog.group("product")).strip(" ,.:")
        if catalog.group("lines") is not None:
            parts = re.split(r"[;\n]", catalog.group("lines"))
            return ("catalog", product, [part.strip() for part in parts if part.strip()]) if product else None
        return ("propose", product) if product and not photo else None
    if key.casefold().rstrip("?.!") in LIST:
        return ("how",) if photo else ("list",)
    draft = DRAFT.fullmatch(key)
    if draft:  # `gambar D-3`: the picture for a content draft, from the photo sent with it or its product's
        return ("draft", int(draft.group("number")))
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


# Katalog AS5 (Owner 2026-12-22: "untuk foto tadi semua produk hampir sama. Nanti jika ada produk baru, saya bisa
# menginputkan foto"): one general photo for every product that has no photo of its own; the newest file here.
DEFAULT_FOLDER = ORIGINALS / "katalog-umum"
PHOTO_SUFFIXES = (".jpg", ".png")


# Owner 2026-12-22: "Tolong dibedakan antara produk jadi sama sheet. Untuk sheet tidak perlu dibuatkan katalog
# untuk sementara." The product list has no kind, so a sheet is known by its name.
SHEET = re.compile(r"\b(sheet|lembaran)\b", re.IGNORECASE)
SHEET_SKIPPED = "Produk sheet tidak dibuatkan katalog untuk sementara (keputusan Owner); katalog hanya untuk produk jadi."


def is_sheet(name):
    """True for a product sold as sheets (its name says sheet or lembaran): no catalog for it for now."""
    return bool(SHEET.search(str(name or "")))


def default_photo(folder=None):
    """The path of the general catalog photo (the newest one sent), or None."""
    folder = Path(folder or DEFAULT_FOLDER)
    try:
        found = [path for path in folder.iterdir() if path.suffix in PHOTO_SUFFIXES and path.is_file()]
    except OSError:
        return None
    return str(max(found, key=lambda path: (path.stat().st_mtime, path.name))) if found else None


def own_photo(path, folder=None):
    """path, unless it is a general catalog photo (kept as the source of a picture made with it): None then, so
    a product never takes the general photo as its own and a new general photo reaches it."""
    if not path:
        return None
    try:
        if Path(path).resolve().parent == Path(folder or DEFAULT_FOLDER).resolve():
            return None
    except (OSError, ValueError):
        return path
    return path


def save_default_photo(data, store=None, folder=None):
    """Keeps a new general catalog photo (the earlier ones stay, never overwritten); its path."""
    suffix = ".png" if data.startswith(b"\x89PNG") else ".jpg"
    return (store or FileStore()).save(data, Path(folder or DEFAULT_FOLDER), suffix)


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
    def __init__(self, transactions, render, store=None, remove=None, writers=(), catalog_render=None,
                 catalog_check=None):
        """render(photo bytes, style, lines) -> [(size name, jpeg bytes, use)]: core.adapters.image_render.make_all
        (Pillow lives in the adapter). remove(photo bytes) -> photo bytes on white (AS4,
        core.adapters.background_removal), or None when not installed."""
        self._transactions = transactions
        self._render = render
        self._remove = remove
        self._store = store or FileStore()
        # AS5: catalog_render(cutout PNG, lines) -> [(size name, jpeg, use)] (core.adapters.image_render
        # make_catalog), used when the background remover can cut the product out (remove.cutout).
        self._catalog_render = catalog_render
        # AS5: catalog_check(cutout PNG) -> [warning]: the picture checks itself before it is sent.
        self._catalog_check = catalog_check
        self._writers = tuple(writers)  # AS5: (name, model) pairs as content.ContentMaker has them
        self._proposals = OrderedDict()  # number -> (product_id, lines); kept in memory only
        self._proposed = 0

    def handle(self, actor, text, photo=None):
        """Replies and Documents for a typed line or a captioned photo (bytes); [] when not for this part."""
        kind = command_kind(text, photo is not None)
        if kind is None:
            return []
        if not _private(actor):
            return [Reply(actor.chat_id, DENIED)]
        if kind[0] == "draft":
            return self._for_draft(actor, kind[1], photo)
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
            if (kind[0] in ("propose", "catalog") or (kind[0] == "make" and kind[2] == "katalog")) \
                    and not tx.catalog_style_ready():
                return [Reply(actor.chat_id, CATALOG_NOT_READY)]
            products = tx.products()
            stock = {row[0]: row[3] for row in tx.product_stock()} if tx.product_stock_ready() else {}
            name = kind[1]
            by_name = {_key(row[1]).casefold(): row for row in products}
            product = by_name.get(_key(name).casefold())
            if product is None:
                close = get_close_matches(_key(name).casefold(), list(by_name), n=3, cutoff=0.6)
                hint = (" Maksudnya: " + ", ".join(by_name[item][1] for item in close) + "?") if close else ""
                return [Reply(actor.chat_id, f"Produk \"{name}\" tidak ada di daftar produk.{hint}")]
            original = None if photo is not None else own_photo(tx.latest_product_photo(product[0]))
        for_catalog = kind[0] in ("propose", "catalog") or (kind[0] == "make" and kind[2] == "katalog")
        if for_catalog and is_sheet(product[1]):
            return [Reply(actor.chat_id, SHEET_SKIPPED)]
        if original is None and photo is None and for_catalog:
            original = default_photo()  # AS5: the general catalog photo
        ready = (stock.get(product[0]) or 0) > 0
        if kind[0] == "propose":
            return [self._propose(actor, product, ready, original)]
        if photo is None and original is None:
            return [Reply(actor.chat_id, NO_PHOTO)]
        if kind[0] == "catalog" or (kind[0] == "make" and kind[2] == "katalog"):
            lines_ = kind[2] if kind[0] == "catalog" else re.split(r"[;\n]", kind[3] or "")
            return self._catalog(actor, product, catalog_lines(lines_, (product[1],)), photo, original)
        _, _, style, words, white = kind
        return self._make(actor, product, ready, style, words, photo, original, white=white)

    # Katalog media sosial AS5.

    def _propose(self, actor, product, ready, original):
        if original is None:
            return Reply(actor.chat_id, NO_PHOTO)
        if not self._writers:
            return Reply(actor.chat_id, CATALOG_NO_AI)
        request = content.facts(product, ready) + f"\n- Ukuran: {dimensions(product[2])}"
        for writer, model in self._writers:
            try:
                answer = model.answer(CATALOG_INSTRUCTIONS, request, CATALOG_SCHEMA)
            except Exception as error:
                print(f"Images: catalog writer {writer} unavailable ({type(error).__name__})", flush=True)
                continue
            found = catalog_lines(answer.get("keterangan") if isinstance(answer, dict)
                                  and isinstance(answer.get("keterangan"), list) else [], (product[1],))
            if not found:
                continue
            self._proposed += 1
            self._proposals[self._proposed] = (product[0], found)
            while len(self._proposals) > PROPOSALS:
                self._proposals.popitem(last=False)
            print(f"Images: catalog lines written by {writer}", flush=True)
            return Reply(actor.chat_id,
                         f"📱 Usulan keterangan katalog ({dimensions(product[2]) or 'kardus'}), ditulis {writer}:\n"
                         + "\n".join(f"- {line}" for line in found)
                         + "\n\nSetuju: tekan tombol di bawah. Ingin mengubah: salin baris ini, ubah, lalu kirim:\n"
                         + f"katalog {product[1]} keterangan: " + "; ".join(found),
                         ((CATALOG_BUTTON, f"kk:{self._proposed}"),))
        return Reply(actor.chat_id, CATALOG_FAILED)

    def _catalog(self, actor, product, found, photo, original):
        shown = [dimensions(product[2]) or "Kardus"] + found
        made = None
        warnings = []
        cutout = getattr(self._remove, "cutout", None)
        if self._catalog_render is not None and cutout is not None:
            # Owner 2026-12-22: the product alone on blue, its sizes along its edges.
            try:
                cut = cutout(photo if photo is not None else self._store.read(original))
                made = self._catalog_render(cut, shown)
                warnings = list(self._catalog_check(cut)) if self._catalog_check is not None else []
            except (ValueError, OSError):
                made = None  # the plain catalog picture instead
                warnings = [PLAIN_CATALOG]
        note = "".join(f"\n⚠️ {warning}" for warning in warnings)
        if note:
            note += "\n" + CHECK_ADVICE
        return self._make(actor, product, False, "katalog", "", photo, original, shown=shown, made=made,
                          extra=note)

    def press(self, actor, data):
        """AS2: 🖼️ Buat gambar under a content draft: its product's newest photo, with the draft's title.
        AS5: ✅ under a catalog proposal: the catalog picture with the proposed lines."""
        if CATALOG_PRESS.fullmatch(data or ""):
            return self._press_catalog(actor, int(CATALOG_PRESS.fullmatch(data).group("number")))
        pressed = PRESS.fullmatch(data or "")
        if pressed is None:
            return []
        if not _private(actor):
            return [Reply(actor.chat_id, DENIED)]
        return self._for_draft(actor, int(pressed.group("number")))

    def _for_draft(self, actor, number, photo=None):
        """The picture for draft D-n: from `photo` when one came with `gambar D-n` (kept as the product's own
        photo), else from the product's newest photo; the picture is tied to the draft for 📤 Kirim ke Buffer."""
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
            original = None if photo is not None else tx.latest_product_photo(product[0])
        if photo is None and original is None:
            return [Reply(actor.chat_id, DRAFT_NO_PHOTO.format(number=number))]
        title = TITLE.search(draft["draft"])
        return self._make(actor, product, (stock.get(product[0]) or 0) > 0, DEFAULT_STYLE,
                          title.group("title") if title else "", photo, original, number)

    def _press_catalog(self, actor, number):
        if not _private(actor):
            return [Reply(actor.chat_id, DENIED)]
        proposal = self._proposals.get(number)
        with self._transactions() as tx:
            refused = self._refused(tx, actor)
            if refused:
                return [Reply(actor.chat_id, refused)]
            if proposal is None:
                return [Reply(actor.chat_id, CATALOG_GONE)]
            product = next((row for row in tx.products() if str(row[0]) == str(proposal[0])), None)
            original = own_photo(tx.latest_product_photo(product[0])) if product is not None else None
        if product is None:
            return [Reply(actor.chat_id, "Produk ini sudah tidak ada di daftar produk.")]
        original = original or default_photo()
        if original is None:
            return [Reply(actor.chat_id, NO_PHOTO)]
        return self._catalog(actor, product, list(proposal[1]), None, original)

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

    def _make(self, actor, product, ready, style, words, photo, original, draft=None, white=False, shown=None,
              made=None, extra=""):
        source = photo if photo is not None else self._store.read(original)
        shown = shown or lines(product[2], ready, words, (product[1],))
        note = ""
        try:
            if white and self._remove is not None:  # AS4: the original is still kept as it came
                source = self._remove(source)
                note = " Latar dibuat putih."
            elif white:
                note = " " + NO_REMOVER
            made = made or self._render(source, style, shown)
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
        caption = DONE.format(number=number, public=content.public_name(product[2]), style=style) + note + extra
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
