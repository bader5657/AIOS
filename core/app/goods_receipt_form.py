"""Narrow, stateless text format for recording goods received from a supplier.

Owner decisions 2026-12-05 (docs/business/goods_receipt_telegram_v1.md):
manual form, prices recorded, unknown materials are added on Simpan, and
Simpan posts stock immediately.
"""
from datetime import date
from decimal import Decimal, InvalidOperation
import re

HELP = (
    "Cara mengisi barang masuk:\n"
    "- Salin form di bawah, isi, lalu kirim.\n"
    "- Satu baris per barang: nama; jumlah satuan; harga per satuan; jumlah coli\n"
    "- Contoh: Lem Pelangi; 200 kg; 31.000; 40 coli\n"
    "- Coli tidak sama isi, seperti di surat jalan: Sheet E Flute 700x565 "
    "K125/M125/M125; 6.072 lbr; 1.936; 121 coli @ 50 (sisa 22 lembar = coli kecil)\n"
    "- Satuan: kg, lembar, pcs, roll, pack. Harga, coli, No. Surat Jalan dan "
    "Tanggal boleh dikosongkan.\n"
    "- Atau kirim foto surat jalan dengan keterangan: barang masuk"
)
TEMPLATE = "Masukkan barang masuk:\n\nSupplier:\nNo. Surat Jalan:\nTanggal:\nBarang:\n"

HEADER_LABELS = {
    "supplier": "supplier",
    "no. surat jalan": "document_number",
    "no surat jalan": "document_number",
    "tanggal": "document_date",
}
ITEMS_LABEL = "barang"
TEMPLATE_HEADING = "masukkan barang masuk:"
START_COMMANDS = ("catat barang masuk", "barang masuk")
UNITS = {
    "kg": "kg", "kilo": "kg", "kilogram": "kg",
    "lembar": "sheet", "lbr": "sheet", "sheet": "sheet",
    "pcs": "pcs", "pc": "pcs", "biji": "pcs", "buah": "pcs",
    "roll": "roll", "rol": "roll", "gulung": "roll",
    "pack": "pack", "pak": "pack", "bungkus": "pack", "bks": "pack",
}
UNIT_LABELS = {"kg": "kg", "sheet": "lembar", "pcs": "pcs", "roll": "roll", "pack": "pack"}
MAX_ITEMS = 20
MAX_QTY = Decimal("100000000")
MAX_PRICE = Decimal("10000000000")
_QUANTITY = re.compile(r"(?P<qty>[0-9][0-9.,]*)\s*(?P<unit>[^\W\d_]+)")
_PRICE = re.compile(r"(?:rp\.?\s*)?(?P<digits>[0-9]{1,3}(?:[.,][0-9]{3})*|[0-9]+)(?:,-)?")
_COLLY = re.compile(
    r"(?P<count>[0-9]{1,5})(?:coli|colly|coly|koli)(?:@(?P<per>[0-9][0-9.,]*)(?P<unit>[^\W\d_]+)?)?")
# Printed delivery notes write 6,072 Lbr; a sheet count is never fractional.
_COMMA_THOUSANDS = re.compile(r"[0-9]{1,3}(?:,[0-9]{3})+")
_DECIMAL_COMMA = re.compile(r"(?:[0-9]{1,3}(?:\.[0-9]{3})+|[0-9]+),[0-9]+")
_DATE = re.compile(r"(?P<d>[0-9]{1,2})[-/.](?P<m>[0-9]{1,2})[-/.](?P<y>[0-9]{4})")
_SPACE = re.compile(r"\s+")
# "720 X 565" and "K150 / M125" name the same sheet as "720x565" and "K150/M125".
_SIZE = re.compile(r"(?<=\d)\s*[xX\u00d7]\s*(?=\d)")
_SLASH = re.compile(r"\s*/\s*")


def input_kind(text):
    if type(text) is not str:
        return None
    command = text.strip().casefold()
    if command in START_COMMANDS:
        return "start"
    if command == "batal barang":
        return "cancel"
    if command == "stok":
        return "stock"
    if text.partition(" ")[0] == "konfirmasi_barang":
        return "confirm"
    # Ganti PO (rencana 8d lanjutan): the buttons send these.
    if text.partition(" ")[0] == "ganti_po":
        return "choose"
    if text.partition(" ")[0] == "pilih_po":
        return "pick"
    # A known header anywhere also catches malformed replacement forms: they
    # must cancel a pending draft instead of entering generic ingestion.
    labels = {line.partition(":")[0].strip().casefold() for line in text.splitlines()}
    if labels & (set(HEADER_LABELS) | {TEMPLATE_HEADING.rstrip(":")}):
        return "form"
    return None


def is_photo_request(caption):
    """A photo captioned (or a photo replied to) with a start command."""
    return type(caption) is str and caption.strip().casefold() in START_COMMANDS


HINT_LIMIT = 300
SHOWN_LIMIT = 30


def _q(value):
    """A written value quoted for a hint, cut so a reply always fits Telegram."""
    value = " ".join(str(value).split())
    return repr(value if len(value) <= SHOWN_LIMIT else value[:SHOWN_LIMIT] + "…")


class FormError(ValueError):
    """A form mistake with a short Indonesian explanation for the sender."""

    def __init__(self, hint):
        hint = hint if len(hint) <= HINT_LIMIT else hint[:HINT_LIMIT - 1] + "…"
        super().__init__(hint)
        self.hint = hint


def _clean(value, limit):
    value = _SPACE.sub(" ", value).strip()
    if not value or len(value) > limit or "\u0000" in value:
        raise ValueError("invalid text")
    value.encode("utf-8", errors="strict")
    return value


def _quantity(raw, unit):
    if unit != "kg" and _COMMA_THOUSANDS.fullmatch(raw):
        text = raw.replace(",", "")
    elif "," in raw:
        # Only "1.234,5" or "1234,5": dots must group thousands left of one comma.
        if not _DECIMAL_COMMA.fullmatch(raw):
            raise ValueError("invalid quantity")
        text = raw.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{3})+", raw):
        text = raw.replace(".", "")
    else:
        text = raw
    try:
        value = Decimal(text)
    except InvalidOperation as error:
        raise ValueError("invalid quantity") from error
    if not value.is_finite() or value <= 0 or value > MAX_QTY or value != value.quantize(Decimal("0.000001")):
        raise ValueError("invalid quantity")
    return value.normalize()


def _price(raw):
    match = _PRICE.fullmatch(raw.casefold().replace(" ", ""))
    if not match:
        raise ValueError("invalid price")
    value = Decimal(re.sub(r"[.,]", "", match["digits"]))
    if value > MAX_PRICE:
        raise ValueError("invalid price")
    return value


def _date(raw):
    match = _DATE.fullmatch(raw.strip())
    if not match:
        raise ValueError("invalid date")
    value = date(int(match["y"]), int(match["m"]), int(match["d"]))
    if not 2000 <= value.year <= 2100:
        raise ValueError("invalid date")
    return value


def _item(line):
    parts = [part.strip() for part in re.split(r"[;|]", line)]
    while parts and not parts[-1]:
        parts.pop()
    if not 2 <= len(parts) <= 4:
        raise FormError("tulis nama dan jumlah dipisah titik koma, mis. 'Lem; 200 kg'")
    name = _clean(_SLASH.sub("/", _SIZE.sub("x", parts[0])), 80)
    match = _QUANTITY.fullmatch(parts[1].casefold())
    if not match or match["unit"] not in UNITS:
        raise FormError(f"jumlah {_q(parts[1])} tidak terbaca; satuan kg, lembar, pcs, roll atau pack")
    unit = UNITS[match["unit"]]
    try:
        qty = _quantity(match["qty"], unit)
    except ValueError:
        raise FormError(f"jumlah {_q(parts[1])} tidak terbaca") from None
    if unit == "sheet" and qty != qty.to_integral_value():
        raise FormError("jumlah lembar harus bulat")
    price = None
    colly = per_colly = None
    for extra in parts[2:]:
        if not extra or extra == "-":
            continue
        colly_match = _COLLY.fullmatch(extra.casefold().replace(" ", ""))
        if colly_match:
            if colly is not None:
                raise FormError("coli ditulis dua kali")
            colly = int(colly_match["count"])
            if colly <= 0:
                raise FormError("jumlah coli harus lebih dari 0")
            if colly_match["per"]:
                if colly_match["unit"] and UNITS.get(colly_match["unit"]) != unit:
                    raise FormError("satuan isi coli berbeda dengan satuan barang")
                try:
                    per_colly = _quantity(colly_match["per"], unit)
                except ValueError:
                    raise FormError(f"isi coli {_q(extra)} tidak terbaca") from None
        elif price is None:
            try:
                price = _price(extra)
            except ValueError:
                raise FormError(f"{_q(extra)} tidak terbaca sebagai harga atau coli") from None
        else:
            raise FormError(f"bagian {_q(extra)} tidak dikenal")
    if colly is not None and per_colly is None:
        per_colly = qty / colly
        if per_colly != per_colly.quantize(Decimal("0.000001")):
            raise FormError(f"{quantity_text(qty, unit)} tidak terbagi rata ke {colly} coli; "
                            f"tulis isinya, mis. '{colly} coli @ 50'")
    if per_colly is not None:
        # Full colly plus at most one smaller loose colly, as delivery notes list.
        loose = qty - colly * per_colly
        if loose < 0 or loose >= per_colly:
            full = quantity_text(colly * per_colly, unit)
            raise FormError(f"{colly} coli @ {quantity_text(per_colly, unit)} = {full}, padahal jumlahnya "
                            f"{quantity_text(qty, unit)}; sisa harus 0 sampai kurang dari isi satu coli")
        if unit == "sheet" and per_colly != per_colly.to_integral_value():
            raise FormError("isi coli dalam lembar harus bulat")
    return {
        "name": name,
        "qty": format(qty, "f"),
        "unit": unit,
        "price": None if price is None else format(price, "f"),
        "colly": colly,
        "per_colly": None if per_colly is None else format(per_colly.normalize(), "f"),
    }


def _numbered_item(line, number):
    try:
        return _item(line)
    except FormError as error:
        raise FormError(f"barang ke-{number}: {error.hint}") from None
    except ValueError:
        raise FormError(f"barang ke-{number} tidak terbaca") from None


def _form_date(raw):
    try:
        return _date(raw).isoformat()
    except ValueError:
        raise FormError(f"tanggal {_q(raw)} tidak terbaca; tulis 01-09-2025") from None


def parse_form(text):
    """Return a JSON-safe snapshot, or raise ValueError."""
    if type(text) is not str or len(text) > 3500:
        raise ValueError("form too large")
    lines = [line for line in text.splitlines() if line.strip()]
    # A copied bot message may still carry the help text above the heading.
    headings = [i for i, line in enumerate(lines) if line.strip().casefold() == TEMPLATE_HEADING]
    if headings:
        lines = lines[headings[-1] + 1:]
    header = {}
    items = []
    in_items = False
    for line in lines:
        label, separator, value = line.partition(":")
        key = label.strip().casefold()
        if not in_items and separator and key in HEADER_LABELS:
            field = HEADER_LABELS[key]
            if field in header:
                raise FormError(f"{label.strip()} ditulis dua kali")
            header[field] = value.strip() or None
        elif not in_items and separator and key == ITEMS_LABEL:
            in_items = True
            if value.strip():
                items.append(_numbered_item(value, len(items) + 1))
        elif in_items:
            items.append(_numbered_item(line, len(items) + 1))
        else:
            raise FormError(f"baris {_q(line)} tidak dikenal")
    if not header.get("supplier"):
        raise FormError("Supplier wajib diisi")
    if not items:
        raise FormError("belum ada barang di bawah 'Barang:'")
    if len(items) > MAX_ITEMS:
        raise FormError(f"{len(items)} barang; paling banyak {MAX_ITEMS} per catatan")
    document_date = header.get("document_date")
    return {
        "supplier": _clean(header["supplier"], 128),
        "document_number": (None if not header.get("document_number")
                            else _clean(header["document_number"], 64)),
        "document_date": None if not document_date else _form_date(document_date),
        "items": items,
    }


def rupiah(value):
    return "Rp" + f"{int(value):,}".replace(",", ".")


def line_total(item):
    if item["price"] is None:
        return None
    return (Decimal(item["qty"]) * Decimal(item["price"])).quantize(Decimal("1"), rounding="ROUND_HALF_UP")


def quantity_text(value, unit):
    number = format(Decimal(value).normalize(), "f")
    whole, _, fraction = number.partition(".")
    whole = f"{int(whole):,}".replace(",", ".")
    return (whole + ("," + fraction if fraction else "")) + " " + UNIT_LABELS[unit]


def colly_layout(item):
    """(full colly, quantity per full colly, loose quantity) for the database formula."""
    quantity = Decimal(item["qty"])
    if not item["colly"]:
        return 0, None, quantity
    per = Decimal(item["per_colly"]) if item.get("per_colly") else quantity / item["colly"]
    return item["colly"], per, quantity - item["colly"] * per


def colly_text(item):
    full, per, loose = colly_layout(item)
    text = f"{full} coli @ {quantity_text(per, item['unit'])}"
    if loose:
        text += f" + 1 coli {quantity_text(loose, item['unit'])}"
    return text
