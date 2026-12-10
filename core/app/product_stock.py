"""Stok barang jadi (rencana No 10a, docs/business/stok_barang.md).

Owner decisions 2026-12-10:
- Two stocks: materials (unchanged, counted with sisa bahan / update stok)
  and finished products ready to sell, in pieces.
- Product stock grows from production (finished in 1-3 days; recorded when
  done) and from products bought ready-made; it falls when an order is sent
  (10b). A count corrects it, together with materials (`update stok`).
- The Owner, Admins and Karyawan record production and purchases; the Owner
  is told of every record by someone else. Everyone sees `stok barang`.
- A purchase may carry its price per piece; it becomes the product's
  `Beli jadi` price used by the HPP (No 9, last price).

`produksi Box Nasi 2.000`, `beli jadi Kardus Pizza 500 harga 2.000`, or a
form with one product per line under `Produksi:` / `Beli jadi:`. Saved at
once: a wrong number is corrected with `update stok`.
"""
import re

from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import ROLE_NAMES, _access, operator_reference
from core.app.goods_receipt_form import _price, _quantity, rupiah

KINDS = {"produksi": "PRODUCTION", "beli jadi": "PURCHASE"}
TITLES = {"PRODUCTION": "Produksi", "PURCHASE": "Beli jadi"}
MAX_LINES = 30
MAX_PIECES = 10_000_000
FORM_LIMIT = 3000
LIST_BUDGET = 3500
NOT_READY = "Stok barang jadi belum dipasang di server (migrasi 0024)."
HOW = ("Catat hasil produksi: produksi <nama produk> <jumlah>, mis. \"produksi Box Nasi 2.000\".\n"
       "Catat barang beli jadi yang masuk: beli jadi <nama produk> <jumlah> harga <harga per pcs>, "
       "mis. \"beli jadi Kardus Pizza 500 harga 2.000\" (harga boleh tidak ditulis).\n"
       "Beberapa produk sekaligus: tulis \"Produksi:\" atau \"Beli jadi:\" lalu satu produk per baris, "
       "mis. \"Box Nasi: 2.000\".\n"
       "Lihat stok: stok barang. Hitung ulang stok barang dan bahan: update stok.")
_PRICE_SUFFIX = re.compile(r"\s+(?:harga|@)\s*(?P<price>\S+)$", re.IGNORECASE)


def _key(name):
    return " ".join(str(name).split()).casefold()


def command_kind(text):
    """('list', None), ('help', kind), ('record', kind) or None."""
    if type(text) is not str:
        return None
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return None
    first = _key(lines[0])
    if first == "stok barang" and len(lines) == 1:
        return "list", None
    for word, kind in KINDS.items():
        if first in (word, word + ":"):
            return ("help", kind) if len(lines) == 1 else ("record", kind)
        if first.startswith(word + " ") and len(lines) == 1:
            return "record", kind
    return None


class FormError(ValueError):
    """An unreadable record; the message says what to fix."""


def _pieces(raw):
    value = " ".join(raw.split()).casefold().removesuffix(" pcs").strip()
    try:
        pieces = _quantity(value, "pcs")
    except ValueError:
        pieces = None
    if pieces is None or pieces != pieces.to_integral_value() or pieces > MAX_PIECES:
        raise FormError(f"jumlah \"{raw.strip()}\": tulis jumlah pcs bulat, mis. 2.000")
    return int(pieces)


def _line(line, products, kind):
    """(product row, pieces, price or None) from `Box Nasi 2.000`, `Box Nasi: 2.000` or `...; 2.000`."""
    price = None
    match = _PRICE_SUFFIX.search(line)
    if match is not None:
        if kind != "PURCHASE":
            raise FormError(f"baris \"{line.strip()}\": harga hanya untuk beli jadi")
        try:
            price = _price(match["price"])
        except ValueError:
            raise FormError(f"harga \"{match['price']}\" tidak terbaca; tulis mis. 2.000") from None
        line = line[:match.start()]
    separator = max(line.rfind(":"), line.rfind(";"))
    if separator >= 0:
        name, raw = line[:separator], line[separator + 1:]
    else:
        words = line.split()
        if words and words[-1].casefold() == "pcs":
            words = words[:-1]
        name, raw = " ".join(words[:-1]), (words[-1] if words else "")
        if not raw[:1].isdigit():
            name, raw = " ".join(words), ""
    if not name.strip() or not raw.strip():
        raise FormError(f"baris \"{line.strip()}\": tulis nama produk lalu jumlahnya, mis. \"Box Nasi 2.000\"")
    found = next((product for product in products if _key(product[1]) == _key(name)), None)
    if found is None:
        raise FormError(f"produk \"{' '.join(name.split())}\" tidak ada; ketik produk untuk melihat daftar")
    return found, _pieces(raw), price


def parse_record(text, products, kind):
    """[(product row, pieces, price)]; products: (product_id, name, size, stock)."""
    if len(text) > FORM_LIMIT:
        raise FormError(f"terlalu panjang (paling banyak {FORM_LIMIT} huruf)")
    lines = [line for line in text.splitlines() if line.strip()]
    word = next(word for word, value in KINDS.items() if value == kind)
    if len(lines) == 1:
        body = [" ".join(lines[0].split())[len(word):]]
    else:
        body = lines[1:]
    if len(body) > MAX_LINES:
        raise FormError(f"paling banyak {MAX_LINES} produk sekali kirim")
    rows, seen = [], set()
    for line in body:
        product, pieces, price = _line(line.lstrip(" :"), products, kind)
        if product[0] in seen:
            raise FormError(f"produk \"{product[1]}\" ditulis dua kali")
        seen.add(product[0])
        rows.append((product, pieces, price))
    return rows


def pieces_text(number):
    return f"{number:,}".replace(",", ".") + " pcs"


class ProductStock:
    def __init__(self, transactions):
        self._transactions = transactions

    def handle(self, actor, text):
        """Replies for stok barang, produksi and beli jadi; None for any other text."""
        command = command_kind(text)
        if command is None:
            return None
        if not _private(actor):
            chat = getattr(actor, "chat_id", None)
            return [Reply(chat, DENIED)] if type(chat) is int else []
        kind, record = command
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None:
                return [Reply(actor.chat_id, DENIED)]
            if not tx.product_stock_ready():
                return [Reply(actor.chat_id, NOT_READY)]
            if kind == "list":
                return [Reply(actor.chat_id, self._list(tx))]
            if kind == "help":
                return [Reply(actor.chat_id, HOW)]
            return self._record(tx, actor, text, record, access)

    @staticmethod
    def _list(tx):
        rows = tx.product_stock()
        if not rows:
            return "Belum ada produk. Ketik produk untuk cara menambah.\n\n" + HOW
        lines, size = [f"Stok barang jadi ({len(rows)} produk):"], 0
        for shown, (_, name, product_size, stock) in enumerate(rows):
            line = f"- {name}" + (f" · {product_size}" if product_size else "") + f": {pieces_text(stock)}"
            if size + 1 + len(line) > LIST_BUDGET:
                lines.append(f"... dan {len(rows) - shown} produk lain")
                break
            lines.append(line)
            size += 1 + len(line)
        lines.append("Stok bahan: ketik stok. Catat produksi atau beli jadi: ketik produksi.")
        return "\n".join(lines)

    @staticmethod
    def _record(tx, actor, text, kind, access):
        try:
            rows = parse_record(text, tx.product_stock(), kind)
        except FormError as error:
            return [Reply(actor.chat_id, f"{TITLES[kind]} tidak bisa dibaca: {error}.\n\n{HOW}")]
        reference = operator_reference(actor.user_id)
        prices = kind == "PURCHASE" and tx.costs_ready()
        shown = []
        for (product_id, name, _, _), pieces, price in rows:
            _, after = tx.add_product_stock(product_id, kind, pieces, price, reference)
            line = f"- {name}: +{pieces_text(pieces)} → stok {pieces_text(after)}"
            if price is not None:
                line += f" (harga {rupiah(price)} per pcs)"
                if prices:
                    tx.set_buy_price(product_id, price)
            shown.append(line)
        body = "\n".join(shown)
        replies = [Reply(actor.chat_id, f"✅ {TITLES[kind]} tercatat:\n{body}\n"
                                        "Ketik stok barang untuk melihat semua. Salah angka: update stok.")]
        role, member, owner_id = access
        if role != "owner":
            replies.append(Reply(owner_id, f"ℹ️ {member} ({ROLE_NAMES[role]}) mencatat "
                                           f"{TITLES[kind].lower()}:\n{body}"))
        return replies
