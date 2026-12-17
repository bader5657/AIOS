"""Pesanan, nota penjualan dan pembayaran (rencana No 10b, docs/business/penjualan.md).

Owner decisions 2026-12-10:
- Orders made first (made or sent later) and direct sales (jual langsung).
- The Owner, Admins and Karyawan record orders and notes; everyone sees
  them. Payments (DP, settling a tempo) are recorded by the Owner and
  Admins; cash on a direct sale also by a Karyawan. The Owner is told of
  everything someone else records.
- A customer must be in the customer list. The price comes from the
  product's sale price and may be written per line.
- Tempo: at most Rp20 juta unpaid per customer and at most 1-2 months
  (60 days). Both are warned about, never refused.
- Finished-product stock falls with a sales note: picked up (`ambil`) or
  delivered (`kirim`). An order may have more than one note. Stock that
  runs short is warned about.

Commands: form `Pesanan:` / `Jual langsung:`, `pesanan`, `pesanan P-7`,
`pesanan <pelanggan>`, `nota P-7 ambil` / `nota P-7 kirim` (all that is
left, or a form with lines), `bayar P-7 5.000.000 [tunai|transfer]`,
`batal pesanan P-7`.

No 10b-5 (after the first real order, 2026-12-10): `pelanggan`,
`ubah pelanggan <nama>` (shows the data as a form; the form sent back
changes it), a day on `nota P-7 kirim 15-06-2026` and
`bayar P-7 5.000.000 transfer 15-06-2026`, and `ubah tanggal P-7 / N-3 /
bayar P-7 <tanggal>` to correct a day already recorded. Changing data is for
the Owner and Admins; every change is kept (migration 0027).
"""
from datetime import timedelta
from decimal import Decimal
import difflib
import re
import secrets
import threading
import time

from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import ROLE_NAMES, owner_chat, WIB, _access, operator_reference
from core.app.goods_receipt_form import _date, _price, rupiah
from core.app import product_names
from core.app import sales_report as report
from core.app.goods_export import Document
from core.app.sales_pdf import nota_pdf
from core.app.products import piece_costs
from core.app.product_units import SINGLE, UnitError, parse_amount, per_piece, pieces_text, rounded, units_text
from core.domain.customer.customer_address import CustomerAddress
from core.domain.customer.customer_city import CustomerCity
from core.domain.customer.customer_name import CustomerName
from core.domain.customer.customer_phone import validate_phone
from core.domain.exceptions import DomainValidationError

CREDIT_LIMIT = Decimal(20_000_000)
DEFAULT_TEMPO = 30
MAX_TEMPO = 60
MAX_LINES = 30
FORM_LIMIT = 3500
ORDER_LIMIT = 4000  # a whole Telegram message: the order form lists every product
LIST_BUDGET = 3500
NOTE_LIMIT = 200
NOT_READY = "Penjualan belum dipasang di server (migrasi 0025)."
ONLY_PAYERS = "Pembayaran dicatat oleh Owner atau Admin."
ONLY_DECIDERS = "Hanya Owner atau Admin yang bisa membatalkan pesanan."
ONLY_CORRECTORS = "Hanya Owner atau Admin yang bisa mengubah data pelanggan atau tanggal."
CHANGES_NOT_READY = "Ubah pelanggan dan tanggal belum dipasang di server (migrasi 0027)."
CUSTOMER_LABELS = (("Nama", "name"), ("Alamat", "address"), ("Kota", "city"), ("No. Telp", "phone"),
                   ("Ket", "notes"))
CUSTOMER_KEYS = {_label.casefold(): _field for _label, _field in CUSTOMER_LABELS} | {"no telp": "phone",
                                                                                    "telp": "phone"}
CUSTOMER_LIMITS = {"name": 128, "address": 300, "city": 64, "phone": 64, "notes": 500}
# Cara and form are two messages: the form alone is easy to copy (Owner 2026-12-17).
DATE_HOW = "Ubah tanggal (Owner atau Admin). Kirim form di bawah; isi nomor dan tanggal."
DATE_TEMPLATE = ("Ubah tanggal:\n"
                 "Nomor: P-7\n"
                 "Tanggal: 15-06-2026")
DATE_BAD = ("Form ubah tanggal tidak bisa dibaca. Nomor: P-7 (pesanan), N-3 (nota) atau bayar P-7 "
            "(pembayaran; bayar P-7 2 bila ada beberapa). Tanggal: seperti 15-06-2026.")
CUSTOMER_HOW = ("Ubah data pelanggan (Owner atau Admin): ketik ubah pelanggan <nama>, mis. "
                "\"ubah pelanggan Toko Makmur\". Bot mengirim datanya sebagai form; salin, ganti yang perlu, lalu kirim.")
# The order form is built from the registered customers and products when it is asked for
# (Owner 2026-12-17): no fixed example names. A product line left without an amount is skipped.
CUSTOMERS_BUDGET = 800


def order_form(products, heading="Pesanan:"):
    """`Pesanan:` with empty Pelanggan and Tempo, then `<nama produk>;` for every registered product
    that fits in one message (see order_form_left_out)."""
    shown, _ = product_names.fit([row[1] for row in products])
    return "\n".join([heading, "Pelanggan:", "Tempo:", "Barang:"] + [name + ";" for name in shown])


def order_form_left_out(products):
    return product_names.fit([row[1] for row in products])[1]


def customers_line(customers):
    """`Pelanggan terdaftar: A (Kota), B (Kota)` for the cara; the names to write after Pelanggan."""
    if not customers:
        return "Belum ada pelanggan terdaftar; catat dulu dengan: catat pelanggan."
    shown, size = [], 0
    for _, name, city in customers:
        text = f"{name} ({city})" if city else name
        if size + len(text) > CUSTOMERS_BUDGET:
            shown.append(f"dan {len(customers) - len(shown)} lainnya (ketik pelanggan)")
            break
        shown.append(text)
        size += len(text) + 2
    return "Pelanggan terdaftar: " + ", ".join(shown) + "."


# Cara and form are two messages: the form (order_form) alone is easy to copy.
HOW = ("Catat pesanan: salin form berikut, ganti isinya, lalu kirim. Harga otomatis dari harga jual produk; "
       "tulis harga di belakang untuk mengganti.\n\n"
       "Jumlah boleh pcs, kodi (20 lembar) atau ikat/coli, mis. \"16 coli isi 50\", "
       "dan harga mengikuti satuan yang ditulis. Tempo: tunai, 30 hari, 1 bulan, 2 bulan. "
       "Tanggal dan Catatan boleh ditulis.\n"
       "Jual langsung (barang diambil dan dibayar saat itu): sama, tetapi baris pertama \"Jual langsung:\" "
       "dan \"Bayar: tunai\" atau \"Bayar: transfer\".\n"
       "Serahkan barang: nota P-7 ambil, atau nota P-7 kirim (semua sisa). Sebagian: \"Nota P-7 kirim:\" "
       "lalu satu baris per produk, mis. \"<nama produk>; 1.000\".\n"
       "Bayar: bayar P-7 5.000.000 transfer. Lihat: pesanan, pesanan P-7, pesanan <nama pelanggan>. "
       "Batal: batal pesanan P-7 (belum ada nota dan pembayaran).\n"
       "Tanggal boleh ditulis di belakang: nota P-7 kirim 15-06-2026, bayar P-7 5.000.000 transfer 15-06-2026. "
       "Membetulkan tanggal: ketik ubah tanggal. Data pelanggan: pelanggan, ubah pelanggan <nama>.\n"
       "Laporan (Owner dan Admin): laporan penjualan, laporan penjualan 11-2026, piutang. "
       "Nota PDF untuk pelanggan (Owner dan Admin): nota pdf P-7.")
LABELS = {"pelanggan": "customer", "tanggal": "date", "tempo": "tempo", "catatan": "note", "barang": "lines",
          "bayar": "method"}
METHODS = {"tunai": "tunai", "cash": "tunai", "transfer": "transfer", "tf": "transfer"}
MODES = {"ambil": "ambil", "diambil": "ambil", "kirim": "kirim", "dikirim": "kirim"}
MODE_TEXT = {"ambil": "diambil", "kirim": "dikirim"}
_NUMBER = r"p-?\s*0*(?P<number>[0-9]{1,7})"
_SHOW = re.compile(r"pesanan " + _NUMBER, re.IGNORECASE)
_PDF = re.compile(r"(?:nota pdf|pdf|cetak nota|cetak|invoice) " + _NUMBER, re.IGNORECASE)
_CANCEL = re.compile(r"batal pesanan " + _NUMBER, re.IGNORECASE)
_DAY = r"(?P<date>[0-9]{1,2}[-/.][0-9]{1,2}[-/.][0-9]{4})"
_NOTE = re.compile(r"nota " + _NUMBER + r" (?P<mode>[a-z]+)(?: " + _DAY + r")?:?", re.IGNORECASE)
_PAY = re.compile(r"bayar " + _NUMBER + r" (?P<amount>\S+)(?: (?P<method>[a-z]+))?(?: " + _DAY + r")?",
                  re.IGNORECASE)
_DATE_PAY = re.compile(r"ubah tanggal (?:pembayaran|bayar) " + _NUMBER
                       + r"(?: (?:ke-?)?(?P<index>[0-9]{1,2}))? (?P<date>\S+)", re.IGNORECASE)
_DATE_NOTE = re.compile(r"ubah tanggal (?:nota )?n-?\s*0*(?P<note>[0-9]{1,7}) (?P<date>\S+)", re.IGNORECASE)
_DATE_ORDER = re.compile(r"ubah tanggal (?:pesanan )?" + _NUMBER + r" (?P<date>\S+)", re.IGNORECASE)
CONFIRM = re.compile(r"jn:([0-9a-f]{32})")
CANCEL = re.compile(r"jnx:([0-9a-f]{32})")
# A customer picked from the buttons of a bare "ubah pelanggan" (Owner 2026-12-17): token, position.
PICK = re.compile(r"jnp:([0-9a-f]{16}):([0-9]{1,2})")
MAX_PICK = 30
PICK_TEXT = "Pilih pelanggan yang mau diubah. Bot lalu mengirim datanya sebagai form."
PICK_MORE = ("Yang tampil {shown} dari {total} pelanggan. Pelanggan lain: ketik ubah pelanggan <nama>.")
NO_CUSTOMERS = "Belum ada pelanggan. Catat dulu dengan: catat pelanggan"
PICK_STALE = "Pilihan ini sudah tidak berlaku. Ketik ubah pelanggan lagi."
# Hapus pelanggan (Owner 2026-12-17, migration 0032): Jalankan / Batal.
HIDE = re.compile(r"jnh:([0-9a-f]{16})")
HIDE_CANCEL = re.compile(r"jnhx:([0-9a-f]{16})")
HIDE_SECONDS = 10 * 60
ONLY_OWNER_HIDE = "Hanya Owner yang bisa menghapus pelanggan."
HIDE_NOT_READY = "Hapus pelanggan belum dipasang di server (migrasi 0032)."
HIDE_HOW = ("Hapus pelanggan (hanya Owner, hanya yang belum punya pesanan): ketik hapus pelanggan <nama>, "
            "mis. \"hapus pelanggan Toko Makmur\". Data lama tetap tersimpan, pelanggan hanya tidak tampil lagi.")
HIDE_HAS_ORDERS = ("{title} sudah punya pesanan (juga yang dibatalkan), jadi tidak bisa dihapus. "
                   "Datanya bisa diubah: ubah pelanggan <nama>.")
HIDE_ASK = ("🗑️ Hapus pelanggan {title}?\nPelanggan ini tidak akan tampil lagi di daftar, tombol, dan form. "
            "Data lamanya tetap tersimpan. Tekan Jalankan bila benar, atau Batal. (berlaku 10 menit)")
HIDE_DONE = "✅ Pelanggan {title} dihapus dari daftar."
HIDE_STALE = "Konfirmasi ini sudah tidak berlaku. Ketik hapus pelanggan <nama> lagi."
HIDE_GONE = "Pelanggan itu sudah tidak ada di daftar."
DRAFT_SECONDS = 15 * 60
PHOTO_STARTS = {"pesanan": False, "pesanan baru": False, "nota penjualan": False, "baca nota": False,
                "jual langsung": True}


def _key(text):
    return " ".join(str(text).split()).casefold()


def order_code(number):
    return f"P-{number:04d}"


def note_code(number):
    return f"N-{number:04d}"


def pieces(number):
    return f"{number:,}".replace(",", ".") + " pcs"


def command_kind(text):
    """(kind, detail) for the sales commands, else None."""
    if type(text) is not str:
        return None
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return None
    first = _key(lines[0])
    if len(lines) == 1 and report.is_report(first):
        return "report", lines[0]
    if len(lines) == 1 and report.is_receivables(first):
        return "receivables", None
    if first.rstrip(":") == "ubah pelanggan":
        return "customer_help", None
    if len(lines) == 1 and first == "hapus pelanggan":
        return "customer_hide_help", None
    if len(lines) == 1 and first.startswith("hapus pelanggan "):
        return "customer_hide", " ".join(lines[0].split())[len("hapus pelanggan "):].strip()
    if first.startswith("ubah pelanggan "):
        name = " ".join(lines[0].split())[len("ubah pelanggan "):].rstrip(":").strip()
        return ("customer_edit" if len(lines) > 1 else "customer_show"), name
    if first in ("pesanan:", "pesanan baru:"):
        return "order", False
    if first == "jual langsung:":
        return "order", True
    match = _NOTE.fullmatch(first)
    if match is not None:
        return "note", match
    if first == "ubah tanggal:" and len(lines) > 1:
        return date_form(lines[1:])
    if len(lines) != 1:
        return None
    if first in ("pesanan", "jual langsung", "nota", "bayar", "catat pesanan"):
        return "help", None if first != "pesanan" else "list"
    if first in ("pelanggan", "daftar pelanggan"):
        return "customers", None
    for pattern, kind in ((_DATE_PAY, "date_pay"), (_DATE_NOTE, "date_note"), (_DATE_ORDER, "date_order")):
        match = pattern.fullmatch(first)
        if match is not None:
            return kind, match
    if first.startswith("ubah tanggal"):
        return "date_help", None
    for pattern, kind in ((_SHOW, "show"), (_CANCEL, "cancel"), (_PAY, "pay"), (_PDF, "pdf")):
        match = pattern.fullmatch(first)
        if match is not None:
            return kind, match
    if first.startswith("pesanan "):
        return "customer", " ".join(lines[0].split())[len("pesanan "):]
    if first.startswith(("nota p", "bayar p")):
        return "help", None
    return None


def date_form(body):
    """The `Ubah tanggal:` form (Nomor, Tanggal) read as the one-line command it stands for:
    (kind, match), or ('date_help', 'bad') when it cannot be read."""
    fields = {}
    for line in body:
        label, colon, value = line.partition(":")
        label = _key(label)
        if not colon or label not in ("nomor", "tanggal") or label in fields:
            return "date_help", "bad"
        fields[label] = " ".join(value.split())
    if not fields.get("nomor") or not fields.get("tanggal") or " " in fields["tanggal"]:
        return "date_help", "bad"
    command = _key(f"ubah tanggal {fields['nomor']} {fields['tanggal']}")
    for pattern, kind in ((_DATE_PAY, "date_pay"), (_DATE_NOTE, "date_note"), (_DATE_ORDER, "date_order")):
        match = pattern.fullmatch(command)
        if match is not None:
            return kind, match
    return "date_help", "bad"


def photo_kind(caption):
    """For a photo captioned (or replied to) with `pesanan` / `baca nota` / `jual langsung`:
    whether it is a direct sale; None for any other caption."""
    if type(caption) is not str:
        return None
    return PHOTO_STARTS.get(_key(caption).rstrip(":"))


class FormError(ValueError):
    """An unreadable form; the message says what to fix."""


def parse_day(raw):
    try:
        return _date(raw)
    except ValueError:
        raise FormError(f"tanggal \"{raw}\" tidak terbaca; tulis seperti 15-06-2026") from None


def bad_day(error, example):
    """The reply to an unreadable day: the whole command to send, in one message (Owner test 2026-12-10)."""
    return f"{error}.\nKirim perintahnya utuh dalam satu pesan, mis.:\n{example}"


def day_warnings(day, today, order_date, what):
    """Warnings for a day after today or before the order (written, never refused)."""
    warnings = []
    if day > today:
        warnings.append(f"⚠️ Tanggal {what} {day:%d-%m-%Y} sesudah hari ini. Mohon dicek.")
    if order_date is not None and day < order_date:
        warnings.append(f"⚠️ Tanggal {what} {day:%d-%m-%Y} sebelum tanggal pesanan {order_date:%d-%m-%Y}. "
                        "Mohon dicek.")
    return warnings


def parse_customer_form(lines, current):
    """{field: (old, new)} of the changed fields; lines: the form lines below the first."""
    written = {}
    for line in lines:
        label, separator, value = line.partition(":")
        field = CUSTOMER_KEYS.get(_key(label)) if separator else None
        if field is None:
            raise FormError(f"baris \"{line.strip()[:40]}\" tidak dikenal; pakai Nama, Alamat, Kota, No. Telp, Ket")
        if field in written:
            raise FormError(f"{label.strip()} ditulis dua kali")
        value = " ".join(value.split())
        while len(value) > 2 and value[0] == "(" and value[-1] == ")" and "(" not in value[1:-1]:
            value = value[1:-1].strip()  # "(Jl. Mawar 5)": brackets copied from the sample text
        written[field] = value or None
    if not written:
        raise FormError("tulis data yang diubah, mis. \"Alamat: Jl. Mawar 5\"")
    checks = {"name": (CustomerName, "Nama minimal 2 huruf"), "address": (CustomerAddress, "Alamat minimal 5 huruf"),
              "city": (CustomerCity, "Kota minimal 2 huruf")}
    for field, value in written.items():
        label = next(text for text, key in CUSTOMER_LABELS if key == field)
        if value is not None and len(value) > CUSTOMER_LIMITS[field]:
            raise FormError(f"{label} paling banyak {CUSTOMER_LIMITS[field]} huruf")
        try:
            if field in checks:
                if value is None:
                    raise DomainValidationError("empty")
                checks[field][0](value)
            elif field == "phone":
                validate_phone(value)
        except DomainValidationError:
            if field == "phone":
                raise FormError("No. Telp hanya angka, + di awal, spasi, kurung atau tanda hubung") from None
            raise FormError(f"{checks[field][1]}; tidak boleh kosong") from None
    return {field: (current[field], value) for field, value in written.items() if value != current[field]}


def find_customer(written, customers):
    """The customer named `written` (`Nama`, `Nama (Kota)` or `Nama, Kota`); customers: (id, name, city).
    A leading "- " copied from the list is ignored."""
    text = product_names.clean(written)
    name, city = text, None
    match = re.fullmatch(r"(?P<name>.+?)\s*\((?P<city>[^()]+)\)", text) or re.fullmatch(
        r"(?P<name>[^,]+),\s*(?P<city>[^,]+)", text)
    found = [c for c in customers if _key(c[1]) == _key(text)]
    if not found and match is not None:
        name, city = match["name"], match["city"]
        found = [c for c in customers if _key(c[1]) == _key(name) and _key(c[2]) == _key(city)]
    if not found:
        close = product_names.similar(text, [c[1] for c in customers])
        if close:
            raise FormError(f"pelanggan \"{text}\" belum terdaftar. Yang mirip: " + ", ".join(close))
        raise FormError(f"pelanggan \"{text}\" belum terdaftar; catat dulu dengan: catat pelanggan")
    if len(found) > 1:
        cities = ", ".join(f"{c[1]} ({c[2]})" for c in found)
        raise FormError(f"ada {len(found)} pelanggan bernama \"{name}\": {cities}. Tulis dengan kotanya, "
                        f"mis. \"{found[0][1]} ({found[0][2]})\"")
    return found[0]


def _amount(raw, what, bundle=None):
    """(pieces, unit, size, units) of `2.000`, `40 kodi`, `16 coli isi 50`."""
    try:
        return parse_amount(raw, bundle, what)
    except UnitError as error:
        raise FormError(str(error)) from None


def _units(tx):
    """{product_id: (sale_unit, buy_unit, bundle)}; {} before migration 0026."""
    return tx.product_units() if tx.units_ready() else {}


def line_total(units, price):
    return rounded(Decimal(units) * Decimal(price))


def amount_text(pieces_count, unit, size, units):
    """`40 kodi (800 pcs)`, `16 ikat isi 50 (800 pcs)` or `2.000 pcs`."""
    if unit == "pcs":
        return pieces(pieces_count)
    if unit in SINGLE:
        return units_text(Decimal(units), unit, size)
    return f"{units_text(Decimal(units), unit, size)} ({pieces(pieces_count)})"


def price_unit_text(unit):
    return "" if unit == "pcs" else f"/{unit}"


def _product(name, products):
    found = product_names.find(name, products)
    if found is None:
        raise FormError(product_names.not_found(name, [p[1] for p in products]))
    return found


def _tempo(raw):
    value = _key(raw)
    if value in ("tunai", "cash", "0", "0 hari", "-"):
        return 0
    match = re.fullmatch(r"([0-9]{1,3})\s*(hari|bulan)?", value)
    if match is None:
        raise FormError(f"tempo \"{raw.strip()}\": tulis tunai, 30 hari, 1 bulan atau 2 bulan")
    days = int(match[1]) * (30 if match[2] == "bulan" else 1)
    if days > 365:
        raise FormError("tempo paling lama 365 hari")
    return days


def _empty_line(row):
    """A product line of the form left without an amount: `Produk Uji A;`."""
    parts = [part.strip() for part in row.split(";")]
    return len(parts) >= 2 and parts[0] and not any(parts[1:])


def parse_order(text, customers, products, today, direct=False, units=None):
    """{'customer', 'date', 'tempo', 'note', 'method',
    'lines': [(product row, pieces, price per unit, unit, unit size, units)]}.

    products: (product_id, name, size, sale_price, ...) of the active products;
    units: {product_id: (sale_unit, buy_unit, pieces in an ikat)} (0026).
    """
    units = units or {}
    if len(text) > ORDER_LIMIT:
        raise FormError(f"form terlalu panjang (paling banyak {ORDER_LIMIT} huruf)")
    lines = [line for line in text.splitlines() if line.strip()]
    fields, rows, section = {}, [], False
    for line in lines[1:]:
        label, separator, value = line.partition(":")
        field = LABELS.get(_key(label)) if separator else None
        if field is not None and field not in fields and not (section and ";" in line):
            section = field == "lines"
            fields[field] = " ".join(value.split())
            if section and value.strip():
                rows.append(value)
            continue
        if not section:
            raise FormError(f"baris \"{line.strip()[:40]}\" tidak dikenal; barang ditulis di bawah \"Barang:\"")
        rows.append(line)
    if not fields.get("customer"):
        raise FormError("Pelanggan wajib diisi")
    customer = find_customer(fields["customer"], customers)
    day = today
    if fields.get("date"):
        try:
            day = _date(fields["date"])
        except ValueError:
            raise FormError(f"tanggal \"{fields['date']}\": tulis seperti 10-12-2026") from None
    if direct and fields.get("tempo") and _tempo(fields["tempo"]) != 0:
        raise FormError("jual langsung dibayar saat itu; untuk tempo pakai form \"Pesanan:\"")
    tempo = 0 if direct else (_tempo(fields["tempo"]) if fields.get("tempo") else DEFAULT_TEMPO)
    method = None
    if direct:
        method = METHODS.get(_key(fields.get("method") or "tunai"))
        if method is None:
            raise FormError("Bayar: tulis tunai atau transfer")
    elif fields.get("method"):
        raise FormError("\"Bayar:\" hanya untuk jual langsung; pembayaran pesanan: bayar P-7 <jumlah>")
    note = fields.get("note") or None
    if note is not None and len(note) > NOTE_LIMIT:
        raise FormError(f"catatan paling banyak {NOTE_LIMIT} huruf")
    rows = [row for row in rows if not _empty_line(row)]
    if not rows:
        raise FormError("Barang wajib diisi: tulis jumlah di belakang nama produk, mis. \"nama produk; 100\"")
    if len(rows) > MAX_LINES:
        raise FormError(f"paling banyak {MAX_LINES} produk dalam satu pesanan")
    items, seen = [], set()
    for row in rows:
        parts = [part.strip() for part in row.split(";")]
        if len(parts) not in (2, 3) or not parts[0] or not parts[1]:
            raise FormError(f"baris \"{row.strip()[:40]}\": tulis \"nama produk; jumlah\" atau "
                            "\"nama produk; jumlah; harga\"")
        product = _product(parts[0], products)
        if product[0] in seen:
            raise FormError(f"produk \"{product[1]}\" ditulis dua kali")
        seen.add(product[0])
        sale_unit, _, bundle = units.get(product[0], (None, None, None))
        count, unit, size, unit_count = _amount(parts[1], product[1], bundle)
        if len(parts) == 3 and parts[2]:
            try:
                price = _price(parts[2])
            except ValueError:
                raise FormError(f"harga \"{parts[2]}\" untuk {product[1]} tidak terbaca; tulis mis. 2.500") from None
        elif product[3] is not None:
            each = per_piece(product[3], sale_unit, bundle)
            if each is None:
                raise FormError(f"isi ikat {product[1]} belum dicatat; tulis harganya: "
                                f"\"{product[1]}; {parts[1]}; 30.000\"")
            price = rounded(each * size)
        else:
            raise FormError(f"harga jual {product[1]} belum ada; tulis harganya: \"{product[1]}; {parts[1]}; 2.500\"")
        items.append((product, count, price, unit, size, unit_count))
    return {"customer": customer, "date": day, "tempo": tempo, "note": note, "method": method, "lines": items}


def order_lines_text(order):
    return [f"- {p[1]}: {amount_text(n, unit, size, count)} × {rupiah(price)}{price_unit_text(unit)} = "
            f"{rupiah(line_total(count, price))}" for p, n, price, unit, size, count in order["lines"]]


def due_date(summary):
    """The day an order on tempo must be paid; None for cash."""
    if summary["tempo_days"] == 0:
        return None
    return summary["order_date"] + timedelta(days=summary["tempo_days"])


def owed(summary):
    return max(Decimal(summary["total"]) - Decimal(summary["paid"]), Decimal(0))


def overdue(summary, today):
    due = due_date(summary) or summary["order_date"]
    return owed(summary) > 0 and today > due


class Sales:
    def __init__(self, transactions, clock=time.monotonic, letterhead=()):
        self._transactions = transactions
        # The business name and address printed on a nota PDF (No 10b-4); may be empty.
        self._letterhead = [line for line in letterhead if line]
        # Forms read from a photo, waiting for Simpan: token -> (user, chat, form, deadline).
        # Kept in memory only: a restart drops them and the photo is simply read again.
        self._drafts, self._lock, self._clock = {}, threading.Lock(), clock
        # Customer buttons of a bare "ubah pelanggan": token -> (user, chat, customer ids, deadline).
        self._picks = {}
        # Hapus pelanggan waiting for Jalankan: token -> (user, chat, customer id, title, deadline).
        self._hides = {}

    # Baca foto nota penjualan (No 10b-3).


    def owner_chat(self):
        """The active Owner's Telegram ID, for paid-reader alerts on photos."""
        return owner_chat(self._transactions)
    def authorized(self, actor):
        """Owner, Admin or Karyawan in a private chat; checked before reading a photo."""
        if not _private(actor):
            return False
        with self._transactions() as tx:
            return _access(tx, actor.user_id) is not None and tx.sales_ready()

    def prepare_read(self, actor, form, notes=(), written=None):
        """The preview of a form read from a photo, with Simpan / Batal when it can be saved."""
        if not _private(actor):
            return [Reply(actor.chat_id, DENIED)] if type(getattr(actor, "chat_id", None)) is int else []
        written = written or {}
        notes = list(notes)
        with self._transactions() as tx:
            if _access(tx, actor.user_id) is None:
                return [Reply(actor.chat_id, DENIED)]
            if not tx.sales_ready():
                return [Reply(actor.chat_id, NOT_READY)]
            today = tx.clock().astimezone(WIB).date()
            customers, products, units = tx.customers(), tx.products(), _units(tx)
            form = self._fix_customer(form, customers, written.get("place"), notes)
            form = self._fix_products(form, products, notes)
            direct = _key(form.splitlines()[0]) == "jual langsung:"
            try:
                order = parse_order(form, customers, products, today, direct, units)
            except FormError as error:
                return [Reply(actor.chat_id, "\n".join(
                    [form, ""] + notes + [f"❌ Belum bisa disimpan: {error}.",
                                          "Salin teks di atas mulai dari baris pertama, perbaiki, lalu kirim."]))]
            before = [] if direct else tx.sales_summaries(order["customer"][0])
        totals = [line_total(line[5], line[2]) for line in order["lines"]]
        total = sum(totals, Decimal(0))
        for (product, *_), counted, seen in zip(order["lines"], totals, written.get("lines") or ()):
            if seen is not None and seen != counted:
                notes.append(f"⚠️ {product[1]}: di nota {rupiah(seen)}, dihitung {rupiah(counted)}.")
        if written.get("total") is not None and written["total"] != total:
            notes.append(f"⚠️ Total di nota {rupiah(written['total'])}, dihitung {rupiah(total)}.")
        if not direct:
            notes += self._credit(before, total, order["tempo"], order["customer"][1], today)
        token = secrets.token_hex(16)
        with self._lock:
            now = self._clock()
            self._drafts = {key: draft for key, draft in self._drafts.items()
                            if draft[3] > now and draft[0] != actor.user_id}  # one draft per person
            self._drafts[token] = (actor.user_id, actor.chat_id, form, now + DRAFT_SECONDS)
        customer_id, customer, city = order["customer"]
        shown = ([f"Periksa {'jual langsung' if direct else 'pesanan'} dari foto:",
                  f"{customer} ({city}) · {order['date']:%d-%m-%Y}"
                  + ("" if direct else f" · tempo {order['tempo']} hari")]
                 + order_lines_text(order) + [f"Total: {rupiah(total)}"] + notes
                 + ["Berlaku 15 menit. Ada yang salah: salin teks form di atas, perbaiki, lalu kirim."])
        return [Reply(actor.chat_id, form),
                Reply(actor.chat_id, "\n".join(shown), (("✅ Simpan", "jn:" + token), ("❌ Batal", "jnx:" + token)))]

    @staticmethod
    def _fix_customer(form, customers, place, notes):
        """A customer written without a town, found by the town on the nota when the name is shared."""
        lines = form.splitlines()
        index = next((i for i, line in enumerate(lines) if _key(line).startswith("pelanggan:")), None)
        written = lines[index].partition(":")[2].strip() if index is not None else ""
        if not written:
            return form
        try:
            find_customer(written, customers)
            return form
        except FormError:
            pass
        towns = [town.strip() for town in re.split(r"[/,]", place or "") if town.strip()]
        for town in towns:
            try:
                customer = find_customer(f"{written} ({town})", customers)
            except FormError:
                continue
            lines[index] = f"Pelanggan: {customer[1]} ({customer[2]})"
            return "\n".join(lines)
        close = difflib.get_close_matches(_key(written), [_key(c[1]) for c in customers], n=1, cutoff=0.8)
        found = [c for c in customers if close and _key(c[1]) == close[0]]
        if len(found) == 1:
            lines[index] = f"Pelanggan: {found[0][1]} ({found[0][2]})"
            notes.append(f"⚠️ Pelanggan \"{written}\" dibaca sebagai {found[0][1]} ({found[0][2]}).")
        return "\n".join(lines)

    @staticmethod
    def _fix_products(form, products, notes):
        """Product names written a little differently, matched to the closest product (with a warning)."""
        names = {_key(p[1]): p[1] for p in products}
        lines = form.splitlines()
        section = False
        for index, line in enumerate(lines):
            if _key(line) == "barang:":
                section = True
                continue
            if not section or ";" not in line:
                continue
            name, _, rest = line.partition(";")
            if _key(name) in names:
                continue
            close = difflib.get_close_matches(_key(name), list(names), n=1, cutoff=0.75)
            if close:
                lines[index] = f"{names[close[0]]};{rest}"
                notes.append(f"⚠️ \"{name.strip()}\" dibaca sebagai produk {names[close[0]]}.")
        return "\n".join(lines)

    def press(self, actor, data):
        """Simpan / Batal on a photo preview, a customer button, or Jalankan / Batal of hapus pelanggan;
        None if the data is not ours."""
        hide = HIDE.fullmatch(data) if type(data) is str else None
        hide_cancel = HIDE_CANCEL.fullmatch(data) if type(data) is str else None
        if hide is not None or hide_cancel is not None:
            return self._press_hide(actor, (hide or hide_cancel).group(1), hide is not None)
        pick = PICK.fullmatch(data) if type(data) is str else None
        if pick is not None:
            return self._press_pick(actor, pick.group(1), int(pick.group(2)))
        confirm = CONFIRM.fullmatch(data) if type(data) is str else None
        cancel = CANCEL.fullmatch(data) if type(data) is str else None
        if confirm is None and cancel is None:
            return None
        if not _private(actor):
            return [Reply(actor.chat_id, DENIED)] if type(getattr(actor, "chat_id", None)) is int else []
        token = (confirm or cancel).group(1)
        with self._lock:
            draft = self._drafts.get(token)
            if draft is None or draft[:2] != (actor.user_id, actor.chat_id):
                return [Reply(actor.chat_id, "Pratinjau ini sudah tidak berlaku. Kirim fotonya lagi bila perlu.")]
            del self._drafts[token]  # pressed once: a double tap never saves twice
        if cancel is not None:
            return [Reply(actor.chat_id, "Dibatalkan, tidak ada yang disimpan.")]
        if self._clock() >= draft[3]:
            return [Reply(actor.chat_id, "Pratinjau sudah lewat 15 menit. Kirim fotonya lagi.")]
        return self.handle(actor, draft[2])

    def handle(self, actor, text):
        """Replies for the sales commands and forms; None for any other text."""
        command = command_kind(text)
        if command is None:
            return None
        if not _private(actor):
            chat = getattr(actor, "chat_id", None)
            return [Reply(chat, DENIED)] if type(chat) is int else []
        kind, detail = command
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None:
                return [Reply(actor.chat_id, DENIED)]
            if not tx.sales_ready():
                return [Reply(actor.chat_id, NOT_READY)]
            today = tx.clock().astimezone(WIB).date()
            if kind == "help" and detail is None:
                return self._order_form(tx, actor)
            if kind == "help":
                return [Reply(actor.chat_id, part) for part in self._list(tx, today)]
            if kind == "customer":
                return [Reply(actor.chat_id, self._customer(tx, detail, today))]
            if kind == "customers":
                return [Reply(actor.chat_id, self._customers(tx))]
            if kind in ("report", "receivables"):
                if access[0] not in ("owner", "admin"):
                    return [Reply(actor.chat_id, report.ONLY_DECIDERS)]
                if kind == "receivables":
                    return [Reply(actor.chat_id, report.build_receivables(tx.sales_summaries(limit=None), today))]
                return [Reply(actor.chat_id, self._report(tx, detail, today, access[0] == "owner"))]
            if kind == "order":
                return self._order(tx, actor, text, detail, access, today)
            if kind in ("customer_hide_help", "customer_hide"):
                return self._ask_hide(tx, actor, detail, access)
            if kind in ("customer_help", "customer_show", "customer_edit", "date_help", "date_order",
                        "date_note", "date_pay"):
                if access[0] not in ("owner", "admin"):
                    return [Reply(actor.chat_id, ONLY_CORRECTORS)]
                if kind == "date_help":
                    return [Reply(actor.chat_id, DATE_BAD if detail == "bad" else DATE_HOW),
                            Reply(actor.chat_id, DATE_TEMPLATE)]
                if not tx.corrections_ready():
                    return [Reply(actor.chat_id, CUSTOMER_HOW if kind == "customer_help" else CHANGES_NOT_READY)]
                if kind == "customer_help":
                    return self._pick_customer(tx, actor)
                if kind in ("customer_show", "customer_edit"):
                    return self._edit_customer(tx, actor, text, detail, kind == "customer_edit", access)
                if kind == "date_note":
                    return self._note_date(tx, actor, detail, access, today)
            order = tx.sales_order(int(detail["number"]))
            if order is None:
                return [Reply(actor.chat_id, f"Pesanan {order_code(int(detail['number']))} tidak ada. "
                                             "Ketik pesanan untuk melihat daftar.")]
            if kind == "show":
                return [Reply(actor.chat_id, self._detail(tx, order, today))]
            if order["cancelled_at"] is not None:
                return [Reply(actor.chat_id, f"Pesanan {order_code(order['order_number'])} sudah dibatalkan.")]
            if kind == "note":
                return self._note(tx, actor, text, detail, order, access)
            if kind == "pay":
                return self._pay(tx, actor, detail, order, access, today)
            if kind == "date_order":
                return self._order_date(tx, actor, detail, order, access, today)
            if kind == "date_pay":
                return self._payment_date(tx, actor, detail, order, access, today)
            if kind == "pdf":
                return self._pdf(tx, actor, order, access, today)
            return self._cancel(tx, actor, order, access)

    # Pesanan dan jual langsung.

    def _order(self, tx, actor, text, direct, access, today):
        title = "Jual langsung" if direct else "Pesanan"
        try:
            order = parse_order(text, tx.customers(), tx.products(), today, direct, _units(tx))
        except FormError as error:
            return [Reply(actor.chat_id, f"{title} tidak bisa dibaca: {error}.\n\n"
                                         "Salin form berikut, isi, lalu kirim lagi."),
                    Reply(actor.chat_id, order_form(tx.products(), "Jual langsung:" if direct else "Pesanan:"))]
        if not tx.units_ready():  # before migration 0026 a line is kept per piece
            order["lines"] = [(p, n, rounded(Decimal(price) / size), "pcs", 1, Decimal(n))
                              for p, n, price, unit, size, count in order["lines"]]
        customer_id, customer, city = order["customer"]
        reference = operator_reference(actor.user_id)
        before = tx.sales_summaries(customer_id)
        order_id, number = tx.add_sales_order(customer_id, order["date"], order["tempo"], direct, order["note"],
                                              [(p[0], n, price, unit, size, count)
                                               for p, n, price, unit, size, count in order["lines"]], reference)
        total = sum((line_total(line[5], line[2]) for line in order["lines"]), Decimal(0))
        shown = [f"🧾 {order_code(number)} · {customer} ({city})",
                 f"Tanggal: {order['date']:%d-%m-%Y}" + (
                     " · tunai" if order["tempo"] == 0 else
                     f" · tempo {order['tempo']} hari (jatuh tempo "
                     f"{order['date'] + timedelta(days=order['tempo']):%d-%m-%Y})")]
        shown += order_lines_text(order)
        shown.append(f"Total: {rupiah(total)}")
        if order["note"]:
            shown.append(f"Catatan: {order['note']}")
        warnings = []
        if direct:
            note_number, stock = tx.add_sales_note(order_id, "ambil", [(line[0][0], line[1])
                                                                       for line in order["lines"]], reference,
                                                   day=order["date"])
            if total > 0:
                tx.add_sales_payment(order_id, total, order["method"], order["date"], reference)
            shown.append(f"Barang diambil (nota {note_code(note_number)}), lunas {order['method']} {rupiah(total)}.")
            warnings += self._short(stock, {line[0][0]: line[0][1] for line in order["lines"]})
        else:
            warnings += self._credit(before, total, order["tempo"], customer, today)
        body = "\n".join(shown + warnings)
        done = (f"✅ {title} tersimpan.\n{body}\n" + (
            "Ketik pesanan untuk melihat semua." if direct else
            f"Serahkan barang: nota {order_code(number)} ambil, atau nota {order_code(number)} kirim. "
            f"Bayar: bayar {order_code(number)} <jumlah>."))
        return [Reply(actor.chat_id, done)] + self._notice(access, f"mencatat {title.lower()}:\n{body}")

    @staticmethod
    def _credit(before, total, tempo, customer, today):
        """Warnings for the Rp20 juta limit, a tempo over 60 days and bills past due."""
        warnings = []
        unpaid = sum((owed(s) for s in before), Decimal(0)) + total
        if total > 0 and unpaid > CREDIT_LIMIT:
            warnings.append(f"⚠️ Tagihan belum lunas {customer} menjadi {rupiah(unpaid)}, di atas plafon "
                            f"{rupiah(CREDIT_LIMIT)}.")
        if tempo > MAX_TEMPO:
            warnings.append(f"⚠️ Tempo {tempo} hari, lebih dari {MAX_TEMPO} hari.")
        late = [s for s in before if overdue(s, today)]
        if late:
            warnings.append(f"⚠️ {customer} punya tagihan lewat jatuh tempo: " + ", ".join(
                f"{order_code(s['number'])} ({rupiah(owed(s))})" for s in late[:5])
                + (f" dan {len(late) - 5} lainnya" if len(late) > 5 else "") + ".")
        return warnings

    @staticmethod
    def _short(stock, names):
        return [f"⚠️ Stok {names[product_id]} menjadi {pieces(after)}: catat produksi atau update stok."
                for product_id, _, after in stock if after < 0]

    # Nota penjualan.

    def _note(self, tx, actor, text, match, order, access):
        code = order_code(order["order_number"])
        mode = MODES.get(match["mode"].casefold())
        if mode is None:
            return [Reply(actor.chat_id, f"Tulis nota {code} ambil, atau nota {code} kirim.")]
        day = None
        if match["date"]:
            if not tx.corrections_ready():
                return [Reply(actor.chat_id, "Tanggal nota belum bisa ditulis: " + CHANGES_NOT_READY)]
            try:
                day = parse_day(match["date"])
            except FormError as error:
                return [Reply(actor.chat_id, bad_day(error, f"nota {code} {match['mode'].casefold()} 15-06-2026"))]
        lines = tx.sales_order_lines(order["order_id"])
        names = {line[0]: line[1] for line in lines}
        units = _units(tx)
        body = [line for line in text.splitlines() if line.strip()][1:]
        warnings = []
        if not body:
            taken = [(line[0], line[2] - line[4]) for line in lines if line[2] > line[4]]
            if not taken:
                return [Reply(actor.chat_id, f"Semua barang {code} sudah diserahkan. Ketik pesanan {code} "
                                             "untuk melihat notanya.")]
        else:
            try:
                taken = self._note_lines(body, lines, units)
            except FormError as error:
                return [Reply(actor.chat_id, f"Nota tidak bisa dibaca: {error}.")]
            left = {line[0]: line[2] - line[4] for line in lines}
            warnings += [f"⚠️ {names[product_id]}: {pieces(n)} lebih dari sisa pesanan ({pieces(max(left[product_id], 0))})."
                         for product_id, n in taken if n > left[product_id]]
        today = tx.clock().astimezone(WIB).date()
        if day is not None:
            warnings += day_warnings(day, today, order["order_date"], "nota")
        number, stock = tx.add_sales_note(order["order_id"], mode, taken, operator_reference(actor.user_id),
                                          day=day)
        after = {product_id: value for product_id, _, value in stock}
        shown = [f"🧾 Nota {note_code(number)} · {code} · {order['customer']} ({order['city']}) · barang "
                 f"{MODE_TEXT[mode]}" + (f" · {day:%d-%m-%Y}" if day is not None and day != today else "")]
        bundles = {line[0]: line[6] if line[5] == "ikat" else units.get(line[0], (None, None, None))[2]
                   for line in lines}
        kodi = {line[0] for line in lines if line[5] == "kodi"}
        shown += [f"- {names[product_id]}: {pieces_text(n, bundles[product_id], product_id in kodi)} → stok "
                  f"{pieces(after[product_id])}"
                  for product_id, n in taken]
        given = {product_id: n for product_id, n in taken}
        rest = [f"{line[1]} {pieces(line[2] - line[4] - given.get(line[0], 0))}" for line in lines
                if line[2] - line[4] - given.get(line[0], 0) > 0]
        shown.append("Sisa pesanan: " + (", ".join(rest) if rest else "tidak ada, semua sudah diserahkan."))
        warnings += self._short(stock, names)
        body_text = "\n".join(shown + warnings)
        return ([Reply(actor.chat_id, f"✅ Nota tersimpan.\n{body_text}")]
                + self._notice(access, f"membuat nota penjualan:\n{body_text}"))

    @staticmethod
    def _note_lines(body, lines, units):
        if len(body) > MAX_LINES:
            raise FormError(f"paling banyak {MAX_LINES} baris")
        taken, seen = [], set()
        for row in body:
            separator = max(row.rfind(";"), row.rfind(":"))
            if separator < 0:
                raise FormError(f"baris \"{row.strip()[:40]}\": tulis \"nama produk; jumlah\"")
            name, raw = row[:separator], row[separator + 1:]
            found = product_names.find(name, lines)
            if found is None:
                raise FormError(f"produk \"{' '.join(name.split())}\" tidak ada di pesanan ini")
            if found[0] in seen:
                raise FormError(f"produk \"{found[1]}\" ditulis dua kali")
            seen.add(found[0])
            bundle = found[6] if found[5] == "ikat" else units.get(found[0], (None, None, None))[2]
            taken.append((found[0], _amount(raw, found[1], bundle)[0]))
        return taken

    # Pembayaran dan batal.

    def _pay(self, tx, actor, match, order, access, today):
        role = access[0]
        code = order_code(order["order_number"])
        if role not in ("owner", "admin"):
            return [Reply(actor.chat_id, ONLY_PAYERS)]
        try:
            amount = _price(match["amount"])
        except ValueError:
            amount = None
        method = METHODS.get((match["method"] or "transfer").casefold())
        if amount is None or amount <= 0 or method is None:
            return [Reply(actor.chat_id, f"Tulis: bayar {code} 5.000.000, boleh ditambah tunai atau transfer "
                                         "dan tanggalnya, mis. transfer 15-06-2026.")]
        day, warnings = today, []
        if match["date"]:
            try:
                day = parse_day(match["date"])
            except FormError as error:
                return [Reply(actor.chat_id, bad_day(error, f"bayar {code} {format(amount, ',').replace(',', '.')} "
                                                            f"{method} 15-06-2026"))]
            warnings = day_warnings(day, today, order["order_date"], "bayar")
        summary = next(s for s in tx.sales_summaries(order["customer_id"]) if s["number"] == order["order_number"])
        tx.add_sales_payment(order["order_id"], amount, method, day, operator_reference(actor.user_id))
        paid, total = Decimal(summary["paid"]) + amount, Decimal(summary["total"])
        shown = [f"💰 {code} · {order['customer']} ({order['city']}): {rupiah(amount)} ({method}"
                 + (f", {day:%d-%m-%Y}" if day != today else "") + ")",
                 f"Sudah dibayar {rupiah(paid)} dari {rupiah(total)}; "
                 + ("lunas." if paid >= total else f"sisa {rupiah(total - paid)}.")]
        if paid > total:
            shown.append(f"⚠️ Lebih bayar {rupiah(paid - total)}. Mohon dicek.")
        body = "\n".join(shown + warnings)
        return ([Reply(actor.chat_id, f"✅ Pembayaran tercatat.\n{body}")]
                + self._notice(access, f"mencatat pembayaran:\n{body}"))

    def _cancel(self, tx, actor, order, access):
        code = order_code(order["order_number"])
        if access[0] not in ("owner", "admin"):
            return [Reply(actor.chat_id, ONLY_DECIDERS)]
        if tx.sales_notes_of(order["order_id"]) or tx.sales_payments_of(order["order_id"]):
            return [Reply(actor.chat_id, f"{code} sudah punya nota atau pembayaran, jadi tidak bisa dibatalkan.")]
        tx.cancel_sales_order(order["order_id"], operator_reference(actor.user_id))
        return ([Reply(actor.chat_id, f"Pesanan {code} dibatalkan. Ketik pesanan untuk melihat daftar.")]
                + self._notice(access, f"membatalkan pesanan {code} ({order['customer']})."))

    # Ubah pelanggan dan tanggal (No 10b-5).

    def _ask_hide(self, tx, actor, written, access):
        if access[0] != "owner":
            return [Reply(actor.chat_id, ONLY_OWNER_HIDE)]
        if not tx.corrections_ready() or not tx.customer_hiding_ready():
            return [Reply(actor.chat_id, HIDE_NOT_READY)]
        if not written:
            return [Reply(actor.chat_id, HIDE_HOW)]
        try:
            customer_id, name, city = find_customer(written, tx.customers())
        except FormError as error:
            return [Reply(actor.chat_id, f"{error}.")]
        title = f"{name} ({city})"
        if tx.customer_has_orders(customer_id):
            return [Reply(actor.chat_id, HIDE_HAS_ORDERS.format(title=title))]
        token = secrets.token_hex(8)
        with self._lock:
            now = self._clock()
            self._hides = {key: hide for key, hide in self._hides.items()
                           if hide[4] > now and hide[0] != actor.user_id}  # one question per person
            self._hides[token] = (actor.user_id, actor.chat_id, customer_id, title, now + HIDE_SECONDS)
        return [Reply(actor.chat_id, HIDE_ASK.format(title=title),
                      (("✅ Jalankan", "jnh:" + token), ("❌ Batal", "jnhx:" + token)))]

    def _press_hide(self, actor, token, run):
        if not _private(actor):
            return [Reply(actor.chat_id, DENIED)] if type(getattr(actor, "chat_id", None)) is int else []
        with self._lock:
            hide = self._hides.get(token)
            if hide is None or hide[:2] != (actor.user_id, actor.chat_id) or hide[4] <= self._clock():
                return [Reply(actor.chat_id, HIDE_STALE)]
            del self._hides[token]  # pressed once
        if not run:
            return [Reply(actor.chat_id, "Dibatalkan, tidak ada yang dihapus.")]
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)  # checked again: only the Owner, also at the press
            if access is None:
                return [Reply(actor.chat_id, DENIED)]
            if access[0] != "owner":
                return [Reply(actor.chat_id, ONLY_OWNER_HIDE)]
            if not tx.sales_ready() or not tx.corrections_ready() or not tx.customer_hiding_ready():
                return [Reply(actor.chat_id, HIDE_NOT_READY)]
            result = tx.hide_customer(hide[2], operator_reference(actor.user_id))
        if result == "orders":
            return [Reply(actor.chat_id, HIDE_HAS_ORDERS.format(title=hide[3]))]
        if result == "gone":
            return [Reply(actor.chat_id, HIDE_GONE)]
        return [Reply(actor.chat_id, HIDE_DONE.format(title=hide[3]))]

    def _pick_customer(self, tx, actor):
        """A bare "ubah pelanggan": the customers as buttons; a press sends that customer's form."""
        customers = tx.customers()
        if not customers:
            return [Reply(actor.chat_id, NO_CUSTOMERS)]
        shown = customers[:MAX_PICK]
        token = secrets.token_hex(8)
        with self._lock:
            now = self._clock()
            self._picks = {key: pick for key, pick in self._picks.items()
                           if pick[3] > now and pick[0] != actor.user_id}  # one list per person
            self._picks[token] = (actor.user_id, actor.chat_id, tuple(c[0] for c in shown), now + DRAFT_SECONDS)
        rows = tuple(((f"{name} ({city})"[:60], f"jnp:{token}:{number}"),)
                     for number, (_, name, city) in enumerate(shown))
        text = PICK_TEXT
        if len(customers) > len(shown):
            text += "\n" + PICK_MORE.format(shown=len(shown), total=len(customers))
        return [Reply(actor.chat_id, text, rows)]

    def _press_pick(self, actor, token, number):
        if not _private(actor):
            return [Reply(actor.chat_id, DENIED)] if type(getattr(actor, "chat_id", None)) is int else []
        with self._lock:
            pick = self._picks.get(token)
            if (pick is None or pick[:2] != (actor.user_id, actor.chat_id) or pick[3] <= self._clock()
                    or number >= len(pick[2])):
                return [Reply(actor.chat_id, PICK_STALE)]
            del self._picks[token]  # one press: the list is used once
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)  # checked again: a role may have changed meanwhile
            if access is None:
                return [Reply(actor.chat_id, DENIED)]
            if access[0] not in ("owner", "admin"):
                return [Reply(actor.chat_id, ONLY_CORRECTORS)]
            if not tx.sales_ready() or not tx.corrections_ready():
                return [Reply(actor.chat_id, CHANGES_NOT_READY)]
            if tx.customer(pick[2][number]) is None:
                return [Reply(actor.chat_id, PICK_STALE)]
            return self._edit_customer(tx, actor, None, None, False, access, customer_id=pick[2][number])

    def _edit_customer(self, tx, actor, text, written, edit, access, customer_id=None):
        if customer_id is None:
            try:
                customer_id = find_customer(written, tx.customers())[0]
            except FormError as error:
                return [Reply(actor.chat_id, f"{error}.")]
        current = tx.customer(customer_id)
        title = f"{current['name']} ({current['city']})"
        if not edit:
            form = [f"Ubah pelanggan {title}:"] + [f"{label}: {current[field] or ''}"
                                                    for label, field in CUSTOMER_LABELS]
            return [Reply(actor.chat_id, "Data pelanggan sekarang. Salin teks berikut, ganti yang perlu (baris yang "
                                         "tidak diubah boleh dihapus), lalu kirim:"),
                    Reply(actor.chat_id, "\n".join(form))]
        if len(text) > FORM_LIMIT:
            return [Reply(actor.chat_id, f"Form terlalu panjang (paling banyak {FORM_LIMIT} huruf).")]
        lines = [line for line in text.splitlines() if line.strip()][1:]
        try:
            changes = parse_customer_form(lines, current)
        except FormError as error:
            return [Reply(actor.chat_id, f"Data pelanggan tidak diubah: {error}.")]
        if not changes:
            return [Reply(actor.chat_id, f"Tidak ada yang berubah pada data {title}.")]
        name = changes.get("name", (None, current["name"]))[1]
        city = changes.get("city", (None, current["city"]))[1]
        twin = [c for c in tx.customers() if c[0] != customer_id and _key(c[1]) == _key(name)
                and _key(c[2]) == _key(city)]
        if twin:
            return [Reply(actor.chat_id, f"Data pelanggan tidak diubah: sudah ada pelanggan {twin[0][1]} "
                                         f"({twin[0][2]}). Pakai nama atau kota lain.")]
        twin = tx.update_customer(customer_id, changes, operator_reference(actor.user_id))
        if twin is not None:  # registered meanwhile
            return [Reply(actor.chat_id, f"Data pelanggan tidak diubah: sudah ada pelanggan {twin[0]} "
                                         f"({twin[1]}). Pakai nama atau kota lain.")]
        shown = [f"👤 {name} ({city})"] + [
            f"- {label}: {current[field] or '(kosong)'} → {changes[field][1] or '(kosong)'}"
            for label, field in CUSTOMER_LABELS if field in changes]
        body = "\n".join(shown)
        return ([Reply(actor.chat_id, f"✅ Data pelanggan diubah.\n{body}")]
                + self._notice(access, f"mengubah data pelanggan:\n{body}"))

    def _order_date(self, tx, actor, match, order, access, today):
        code = order_code(order["order_number"])
        try:
            day = parse_day(match["date"])
        except FormError as error:
            return [Reply(actor.chat_id, bad_day(error, f"ubah tanggal {code} 15-06-2026"))]
        old = order["order_date"]
        if day == old:
            return [Reply(actor.chat_id, f"Tanggal {code} sudah {day:%d-%m-%Y}. Tidak ada yang berubah.")]
        reference = operator_reference(actor.user_id)
        tx.set_order_date(order["order_id"], old, day, reference)
        shown = [f"📅 {code} · {order['customer']} ({order['city']}): tanggal pesanan {old:%d-%m-%Y} → "
                 f"{day:%d-%m-%Y}"]
        if order["direct"]:
            # A direct sale is handed over and paid on its day: those days move with it, also a note
            # made before migration 0027, whose day was filled in from when it was saved.
            for number, *_ in tx.sales_notes_of(order["order_id"]):
                note = tx.sales_note(number)
                if note["note_date"] != day:
                    tx.set_note_date(note["note_id"], note["note_date"], day, reference)
            for payment_id, _, _, paid_on in tx.sales_payment_rows(order["order_id"]):
                if paid_on != day:
                    tx.set_payment_date(payment_id, paid_on, day, reference)
            shown.append("Tanggal nota dan pembayaran jual langsung ikut diubah.")
        elif order["tempo_days"]:
            shown.append(f"Jatuh tempo sekarang {day + timedelta(days=order['tempo_days']):%d-%m-%Y}.")
        body = "\n".join(shown + day_warnings(day, today, None, "pesanan"))
        return ([Reply(actor.chat_id, f"✅ Tanggal diubah.\n{body}")]
                + self._notice(access, f"mengubah tanggal pesanan:\n{body}"))

    def _note_date(self, tx, actor, match, access, today):
        number = int(match["note"])
        try:
            day = parse_day(match["date"])
        except FormError as error:
            return [Reply(actor.chat_id, bad_day(error, f"ubah tanggal {note_code(number)} 15-06-2026"))]
        note = tx.sales_note(number)
        if note is None:
            return [Reply(actor.chat_id, f"Nota {note_code(number)} tidak ada. Ketik pesanan P-7 untuk melihat "
                                         "nota sebuah pesanan.")]
        order = tx.sales_order(note["order_number"])
        old = note["note_date"]
        if day == old:
            return [Reply(actor.chat_id, f"Tanggal nota {note_code(number)} sudah {day:%d-%m-%Y}. "
                                         "Tidak ada yang berubah.")]
        tx.set_note_date(note["note_id"], old, day, operator_reference(actor.user_id))
        shown = [f"📅 Nota {note_code(number)} · {order_code(order['order_number'])} · {order['customer']} "
                 f"({order['city']}): {old:%d-%m-%Y} → {day:%d-%m-%Y}"]
        body = "\n".join(shown + day_warnings(day, today, order["order_date"], "nota"))
        return ([Reply(actor.chat_id, f"✅ Tanggal nota diubah.\n{body}")]
                + self._notice(access, f"mengubah tanggal nota:\n{body}"))

    def _payment_date(self, tx, actor, match, order, access, today):
        code = order_code(order["order_number"])
        try:
            day = parse_day(match["date"])
        except FormError as error:
            return [Reply(actor.chat_id, bad_day(error, f"ubah tanggal bayar {code} 15-06-2026"))]
        rows = tx.sales_payment_rows(order["order_id"])
        if not rows:
            return [Reply(actor.chat_id, f"{code} belum punya pembayaran.")]
        index = int(match["index"]) if match["index"] else None
        listed = "; ".join(f"{i}) {paid_on:%d-%m-%Y} {rupiah(amount)} {method}"
                           for i, (_, amount, method, paid_on) in enumerate(rows, 1))
        if index is None and len(rows) > 1:
            return [Reply(actor.chat_id, f"{code} punya {len(rows)} pembayaran: {listed}. Tulis nomornya, mis. "
                                         f"ubah tanggal bayar {code} 2 {day:%d-%m-%Y}.")]
        index = index or 1
        if not 1 <= index <= len(rows):
            return [Reply(actor.chat_id, f"{code} punya {len(rows)} pembayaran: {listed}.")]
        payment_id, amount, method, old = rows[index - 1]
        if day == old:
            return [Reply(actor.chat_id, f"Tanggal pembayaran itu sudah {day:%d-%m-%Y}. Tidak ada yang berubah.")]
        tx.set_payment_date(payment_id, old, day, operator_reference(actor.user_id))
        shown = [f"📅 {code} · {order['customer']} ({order['city']}): bayar {rupiah(amount)} ({method}) "
                 f"{old:%d-%m-%Y} → {day:%d-%m-%Y}"]
        body = "\n".join(shown + day_warnings(day, today, order["order_date"], "bayar"))
        return ([Reply(actor.chat_id, f"✅ Tanggal pembayaran diubah.\n{body}")]
                + self._notice(access, f"mengubah tanggal pembayaran:\n{body}"))

    # Nota PDF (No 10b-4).

    def _pdf(self, tx, actor, order, access, today):
        code = order_code(order["order_number"])
        if access[0] not in ("owner", "admin"):
            return [Reply(actor.chat_id, "Nota PDF hanya untuk Owner dan Admin.")]
        lines = tx.sales_order_lines(order["order_id"])
        # As written on the paper nota: "40 kodi", "16 ikat isi 50", "120 box"; pieces only for pcs.
        rows = [(pieces(line[2]) if line[5] == "pcs" else units_text(Decimal(line[7]), line[5], line[6]), line[1],
                 rupiah(line[3]) + price_unit_text(line[5]), line_total(line[7], line[3])) for line in lines]
        total = sum((row[3] for row in rows), Decimal(0))
        paid = sum((Decimal(p[0]) for p in tx.sales_payments_of(order["order_id"])), Decimal(0))
        customer = tx.customer(order["customer_id"]) if tx.corrections_ready() else None
        data = nota_pdf({"business": self._letterhead, "number": code, "day": order["order_date"],
                         "customer": order["customer"], "city": order["city"],
                         "address": customer["address"] if customer else None, "lines": rows, "total": total,
                         "paid": paid, "printed": today})
        state = "lunas" if paid >= total else f"sisa {rupiah(total - paid)}"
        caption = (f"Nota {code} · {order['customer']} ({order['city']}) · {rupiah(total)} · {state}. "
                   "Tempo dan jatuh tempo tidak dicetak. Periksa dulu, lalu teruskan ke pelanggan bila perlu.")
        return [Document(actor.chat_id, f"Nota-{code}.pdf", data, caption)]

    # Laporan penjualan (No 10c).

    @staticmethod
    def _report(tx, text, today, owner):
        found = report.period(text, today)
        if found is None:
            return report.INVALID
        start, end, title, month = found
        before = None
        if month:
            earlier = report.previous_month(start)
            before = sum((Decimal(line["amount"]) for line in tx.sales_report_lines(earlier, start)), Decimal(0))
        return report.build_report(title, tx.sales_report_lines(start, end), tx.sales_payments_between(start, end),
                                   tx.sales_handed_between(start, end), tx.sales_summaries(limit=None), today,
                                   costs=piece_costs(tx) if owner else None, before=before)

    # Melihat.

    @staticmethod
    def _customers(tx):
        rows = tx.customers()
        if not rows:
            return "Belum ada pelanggan. Catat dengan: catat pelanggan"
        lines = [f"Pelanggan ({len(rows)}):"]
        size = len(lines[0])
        for shown, (_, name, city) in enumerate(rows):
            line = f"- {name} ({city})"
            if size + 1 + len(line) > LIST_BUDGET:
                lines.append(f"... dan {len(rows) - shown} lainnya")
                break
            lines.append(line)
            size += 1 + len(line)
        lines.append("Pesanan per pelanggan: pesanan <nama>. Tambah: catat pelanggan. Ubah: ubah pelanggan <nama>.")
        return "\n".join(lines)


    @staticmethod
    def _row(summary, today, customer=True):
        parts = [order_code(summary["number"]), f"{summary['order_date']:%d-%m}"]
        if customer:
            parts.append(summary["customer"])
        parts.append(rupiah(summary["total"]))
        if summary["delivered"] < summary["ordered"]:
            parts.append(f"diserahkan {summary['delivered']:,}/{pieces(summary['ordered'])}".replace(",", "."))
        if owed(summary) > 0:
            due = due_date(summary)
            parts.append(f"sisa bayar {rupiah(owed(summary))}"
                         + (f" (jatuh tempo {due:%d-%m-%Y})" if due else "")
                         + (" ⚠️ lewat" if overdue(summary, today) else ""))
        elif summary["delivered"] >= summary["ordered"]:
            parts.append("selesai")
        return "- " + " · ".join(parts)

    @staticmethod
    def _how_and_form(tx):
        """The cara (with the registered customers to write after Pelanggan) and the order form."""
        products = tx.products()
        return (HOW + product_names.left_out(order_form_left_out(products)) + "\n\n" + customers_line(tx.customers()),
                order_form(products))

    def _order_form(self, tx, actor):
        return [Reply(actor.chat_id, text) for text in self._how_and_form(tx)]

    def _list(self, tx, today):
        rows = tx.sales_summaries()
        open_rows = [s for s in rows if owed(s) > 0 or s["delivered"] < s["ordered"]]
        if not rows or not open_rows:
            how, form = self._how_and_form(tx)
            head = "Belum ada pesanan." if not rows else f"Semua {len(rows)} pesanan sudah diserahkan dan lunas."
            return [f"{head}\n\n{how}", form]
        unpaid = sum((owed(s) for s in open_rows), Decimal(0))
        lines = [f"Pesanan berjalan ({len(open_rows)}), belum lunas {rupiah(unpaid)}:"]
        size = len(lines[0])
        for shown, summary in enumerate(open_rows):
            line = self._row(summary, today)
            if size + 1 + len(line) > LIST_BUDGET:
                lines.append(f"... dan {len(open_rows) - shown} pesanan lain")
                break
            lines.append(line)
            size += 1 + len(line)
        lines.append("Rincian: pesanan P-7. Per pelanggan: pesanan <nama>. Pesanan baru: ketik catat pesanan.")
        return ["\n".join(lines)]

    def _customer(self, tx, written, today):
        try:
            customer_id, name, city = find_customer(written, tx.customers())
        except FormError as error:
            return f"{error}."
        rows = tx.sales_summaries(customer_id)
        if not rows:
            return f"{name} ({city}) belum punya pesanan."
        unpaid = sum((owed(s) for s in rows), Decimal(0))
        lines = [f"{name} ({city}): {len(rows)} pesanan, belum lunas {rupiah(unpaid)} "
                 f"(plafon {rupiah(CREDIT_LIMIT)})"]
        size = len(lines[0])
        for shown, summary in enumerate(rows):
            line = self._row(summary, today, customer=False)
            if size + 1 + len(line) > LIST_BUDGET:
                lines.append(f"... dan {len(rows) - shown} pesanan lain")
                break
            lines.append(line)
            size += 1 + len(line)
        return "\n".join(lines)

    @staticmethod
    def _detail(tx, order, today):
        code = order_code(order["order_number"])
        lines = tx.sales_order_lines(order["order_id"])
        total = sum((line_total(line[7], line[3]) for line in lines), Decimal(0))
        text = [f"🧾 {code} · {order['customer']} ({order['city']})",
                f"Tanggal: {order['order_date']:%d-%m-%Y}" + (
                    " · jual langsung" if order["direct"] else " · tunai" if order["tempo_days"] == 0 else
                    f" · tempo {order['tempo_days']} hari (jatuh tempo "
                    f"{order['order_date'] + timedelta(days=order['tempo_days']):%d-%m-%Y})")]
        if order["cancelled_at"] is not None:
            text.append("❌ Dibatalkan.")
        text += [f"- {line[1]}: {amount_text(line[2], line[5], line[6], line[7])} × {rupiah(line[3])}"
                 f"{price_unit_text(line[5])} = {rupiah(line_total(line[7], line[3]))}"
                 + (f" · diserahkan {pieces(line[4])}" if line[4] else "") for line in lines]
        text.append(f"Total: {rupiah(total)}")
        if order["note"]:
            text.append(f"Catatan: {order['note']}")
        notes = tx.sales_notes_of(order["order_id"])
        if notes:
            text.append("Nota: " + ", ".join(f"{note_code(n)} {day:%d-%m} {MODE_TEXT[mode]} {pieces(count)}"
                                              for n, mode, day, count in notes))
        payments = tx.sales_payments_of(order["order_id"])
        paid = sum((Decimal(p[0]) for p in payments), Decimal(0))
        if payments:
            text.append("Bayar: " + ", ".join(f"{day:%d-%m} {rupiah(amount)} {method}"
                                               for amount, method, day in payments))
        if order["cancelled_at"] is None:
            summary = {"total": total, "paid": paid, "order_date": order["order_date"],
                       "tempo_days": order["tempo_days"]}
            text.append("Lunas." if paid >= total else f"Sisa bayar {rupiah(total - paid)}"
                        + (" ⚠️ lewat jatuh tempo." if overdue(summary, today) else "."))
        return "\n".join(text)

    @staticmethod
    def _notice(access, done):
        role, member, owner_id = access
        if role == "owner":
            return []
        return [Reply(owner_id, f"ℹ️ {member} ({ROLE_NAMES[role]}) {done}")]
