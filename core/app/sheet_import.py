"""Excel and CSV into the records that already exist (rencana DK3, docs/business/baca_dokumen.md).

Owner 2026-12-21: after 📚 Pengetahuan, an Excel (or CSV) file becomes records: a product list
(`baca produk`), a PO (`catat po`) or a bank mutation (`impor bank`). Code reads the table here, by its
column names; no AI ever sees the file (money stays on this server). Each kind is turned into what the photo
and PDF readers already produce, so the same preview and the same Simpan button follow, and nothing is
saved before the Owner or an Admin presses it.

- Produk: one row per product: Nama, Ukuran, and the sheet columns (out 1, out 2, Lembar), optional
  Kategori and Gramatur: the reading `product_photo.rows_from_reading` takes.
- PO: one row per item: Ukuran and Jumlah, optional Gramatur, Harga, Kategori; Supplier, Tanggal, No. PO
  and DP as columns or as "label: value" lines above the table: the reading `form_from_po_reading` takes.
  One PO per file.
- Mutasi bank: Tanggal, Keterangan, Debet/Kredit (or Jumlah with DB/CR) and Saldo, one month per file:
  a `bca_statement.Statement`, refused unless its own balances add up, as a PDF e-Statement is.
"""
from datetime import date, timedelta
import re

from core.app.bca_statement import MAX_ROWS as MAX_BANK_ROWS
from core.app.bca_statement import Row, Statement, StatementError
from core.app.goods_receipt_photo import _date

HEADER_ROWS = 20  # the header row is looked for in the first rows of each sheet
EXCEL_EPOCH = date(1899, 12, 30)


class SheetError(ValueError):
    """The table cannot be used; the message is for the Owner and never holds the file's figures."""


def _key(text):
    return " ".join(re.sub(r"[^0-9a-z]+", " ", str(text or "").lower()).split())


def _cell(row, index):
    if index is None or index >= len(row):
        return ""
    return " ".join(str(row[index] or "").split()).lstrip("'").strip()


NAME = {"nama", "nama barang", "nama produk", "produk", "barang", "item", "nama item"}
BOX = {"ukuran", "ukuran box", "ukuran kardus", "ukuran produk", "ukuran barang", "size", "dimensi", "ukuran cm"}
SHEET = {"lembar", "ukuran lembar", "sheet", "bahan", "ukuran bahan"}
CATEGORY = {"kategori", "flute", "jenis flute", "ef sf", "jenis"}
GRAMMAGE = {"gramatur", "grammage", "gramatur bahan"}
PO_SIZE = {"ukuran", "ukuran lembar", "ukuran mm", "size", "ukuran bahan"}
QUANTITY = {"jumlah", "dipesan", "dipesan lbr", "qty", "jumlah lembar", "jumlah lbr", "pesan", "banyak",
            "kuantitas", "lembar", "lbr"}
SUPPLIER = {"supplier", "pemasok", "vendor", "nama supplier"}
NUMBER = {"no po", "nomor po", "no", "nomor", "po", "no dokumen"}
WHEN = {"tanggal", "tanggal po", "tgl", "tgl po", "date", "tanggal transaksi", "tgl transaksi", "tanggal mutasi"}
DP = {"dp", "dp diminta", "uang muka", "dp 50 diminta", "dp50 diminta rp", "dp diminta rp"}
TEXT = {"keterangan", "deskripsi", "uraian", "description", "berita", "catatan", "keterangan transaksi"}
DEBIT = {"debet", "debit", "keluar", "mutasi debet", "mutasi debit", "uang keluar", "db"}
CREDIT = {"kredit", "credit", "masuk", "mutasi kredit", "uang masuk", "cr"}
AMOUNT = {"jumlah", "nominal", "mutasi", "amount", "nilai"}
SIDE = {"db cr", "cr db", "d k", "dk", "tipe", "jenis", "posisi"}
BALANCE = {"saldo", "balance", "saldo akhir"}
SIDES = {"DB": "OUT", "D": "OUT", "DEBET": "OUT", "DEBIT": "OUT", "CR": "IN", "K": "IN", "KREDIT": "IN",
         "CREDIT": "IN"}


def _columns(header, wanted):
    """{field: column index} for the fields whose names are in this header row."""
    found = {}
    for index, value in enumerate(header):
        key = _key(value)
        for field, names in wanted.items():
            if field not in found and (key in names or any(key.startswith(name + " ") for name in names
                                                              if field in ("price", "out"))):
                found[field] = index
                break
    return found


def _table(sheets, wanted, needed):
    """(sheet rows, header index, columns) of the first table that has every needed column; SheetError."""
    for _, rows in sheets:
        for index, row in enumerate(rows[:HEADER_ROWS]):
            columns = _columns(row, wanted)
            if all(field in columns for field in needed):
                return rows, index, columns
    return None


TOTALS = {"total", "jumlah", "subtotal", "sub total", "grand total", "total keseluruhan", "jumlah total"}


def _is_total(row):
    """A summing row under a table ("Total", "Jumlah"): never an item."""
    return any(_key(_cell(row, i)) in TOTALS for i in range(min(len(row), 3)))


def _labels(rows):
    """{label key: value} from "label: value" cells or a label cell followed by its value, above a table."""
    found = {}
    for row in rows:
        cells = [_cell(row, i) for i in range(len(row))]
        for i, value in enumerate(cells):
            if ":" in value:
                label, rest = value.split(":", 1)
                if rest.strip():
                    found.setdefault(_key(label), rest.strip())
                    continue
                label = value.rstrip(":")
            else:
                label = value
            following = next((cell for cell in cells[i + 1:] if cell and cell != ":"), "")
            if label and following:
                found.setdefault(_key(label), following.lstrip(":").strip())
    return found


def _excel_day(text):
    """An Excel day number ("46022" or "46022,5") as a date; None otherwise."""
    found = re.fullmatch(r"([0-9]{5})(?:,[0-9]+)?", text)
    if found is None:
        return None
    day = EXCEL_EPOCH + timedelta(days=int(found.group(1)))
    return day if 2000 <= day.year <= 2100 else None


def _date_text(text):
    """dd-mm-yyyy for a written or Excel date; "" when it is not one."""
    day = _excel_day(text)
    if day is not None:
        return day.strftime("%d-%m-%Y")
    return _date(re.sub(r"\s+[0-9]{1,2}[:.][0-9]{2}(?:[:.][0-9]{2})?$", "", text))


# Produk (baca produk).

PRODUCT_COLUMNS = {"name": NAME, "size": BOX, "category": CATEGORY, "grammage": GRAMMAGE}


def product_reading(sheets):
    """The reading product_photo.rows_from_reading takes; SheetError when there is no product table."""
    found = _table(sheets, PRODUCT_COLUMNS, ("name",))
    if found is None:
        raise SheetError("Tabel produk tidak ditemukan: perlu kolom Nama (atau Nama Barang), lalu Ukuran dan "
                         "kolom lembar (out 1, out 2, atau Lembar).")
    rows, start, columns = found
    header = rows[start]
    sheet_columns = []
    for index, value in enumerate(header):
        key = _key(value)
        out = re.fullmatch(r"out\s*([0-9])", key)
        if out or key in SHEET or re.fullmatch(r"lembar\s*[0-9]", key):
            sheet_columns.append((index, out.group(1) if out else ""))
    if "size" not in columns and not sheet_columns:
        raise SheetError("Tabel ini sepertinya bukan daftar produk: tidak ada kolom Ukuran atau kolom lembar "
                         "(out 1, out 2, Lembar). Surat jalan dikirim sebagai foto di halaman 🚚 Barang masuk.")
    products = []
    for row in rows[start + 1:]:
        name = _cell(row, columns["name"])
        if not name or _is_total(row):
            continue
        sheets_read = [{"size_text": _cell(row, index), "out_text": out,
                        "category_text": _cell(row, columns.get("category")),
                        "grammage_text": _cell(row, columns.get("grammage"))}
                       for index, out in sheet_columns if _cell(row, index)]
        products.append({"name_text": name, "size_text": _cell(row, columns.get("size")), "sheets": sheets_read})
    if not products:
        raise SheetError("Tabel produk kosong: tidak ada baris dengan nama.")
    return {"products": products, "loose_sheets": [], "unclear": []}


# PO (catat po).

PO_COLUMNS = {"size": PO_SIZE, "quantity": QUANTITY, "grammage": GRAMMAGE, "price": {"harga"},
              "category": CATEGORY, "supplier": SUPPLIER, "number": NUMBER, "when": WHEN, "dp": DP}


def po_reading(sheets):
    """The reading form_from_po_reading takes, for the one PO in the file; SheetError otherwise."""
    found = _table(sheets, PO_COLUMNS, ("size", "quantity"))
    if found is None:
        raise SheetError("Tabel PO tidak ditemukan: perlu kolom Ukuran dan Jumlah (atau Dipesan), lalu Gramatur "
                         "dan Harga bila ada.")
    rows, start, columns = found
    labels = _labels(rows[:start])

    def above(names):
        return next((value for key, value in labels.items() if key in names), "")

    items, heads = [], set()
    for row in rows[start + 1:]:
        size, quantity = _cell(row, columns["size"]), _cell(row, columns["quantity"])
        if (not size and not quantity) or _is_total(row):
            continue
        if not size or not quantity:
            raise SheetError("Ada baris PO tanpa ukuran atau tanpa jumlah; lengkapi dulu di Excel.")
        items.append({"size_text": size, "grammage_text": _cell(row, columns.get("grammage")),
                      "quantity_text": quantity, "price_text": _cell(row, columns.get("price")),
                      "category": _cell(row, columns.get("category"))})
        heads.add(tuple(_cell(row, columns.get(field)) for field in ("supplier", "number", "when")))
    if not items:
        raise SheetError("Tabel PO kosong.")
    filled = {head for head in heads if any(head)}
    if len(filled) > 1:
        raise SheetError(f"Berkas ini berisi {len(filled)} PO (supplier, nomor, atau tanggal berbeda). Kirim satu "
                         "PO per berkas.")
    supplier, number, when = next(iter(filled)) if filled else ("", "", "")
    categories = {item.pop("category").upper() for item in items} - {""}
    return {"supplier": supplier or above(SUPPLIER), "document_number": number or above(NUMBER),
            "date_text": _date_text(when or above(WHEN)), "category": categories.pop() if len(categories) == 1 else
            above(CATEGORY), "items": items, "dp_text": above(DP), "unclear": []}


# Mutasi bank (impor bank).

BANK_COLUMNS = {"when": WHEN, "text": TEXT, "debit": DEBIT, "credit": CREDIT, "amount": AMOUNT, "side": SIDE,
                "balance": BALANCE}
_SUMMARY = {"saldo awal": "opening", "saldo akhir": "closing", "mutasi kredit": "credit", "mutasi debet": "debit",
            "mutasi debit": "debit", "total kredit": "credit", "total debet": "debit", "total debit": "debit"}


def cents(text):
    """(cents, side or None) of a written amount: 1.000.000,00 / 1,000,000.00 / 1000000 / -500.000 / 10.000 CR.
    None when the text is not an amount."""
    text = str(text or "").strip().upper().replace("RP", "").replace(" ", "")
    side = None
    found = re.fullmatch(r"(.*?)(DB|CR|D|K)", text)
    if found and found.group(1):
        text, side = found.group(1), SIDES[found.group(2)]
    negative = text.startswith("-") or (text.startswith("(") and text.endswith(")"))
    text = text.strip("-()")
    if not re.fullmatch(r"[0-9][0-9.,]*", text):
        return None
    if "." in text and "," in text:
        decimal = max(text.rfind("."), text.rfind(","))
        whole, rest = text[:decimal], text[decimal + 1:]
        group = "," if text[decimal] == "." else "."
        if not re.fullmatch(r"[0-9]{1,3}(?:" + re.escape(group) + r"[0-9]{3})*", whole) or not rest.isdigit():
            return None
    elif re.fullmatch(r"[0-9]{1,3}(?:[.,][0-9]{3})+", text):
        whole, rest = text, ""
    elif re.fullmatch(r"[0-9]+[.,][0-9]{1,2}", text):
        whole, rest = re.split(r"[.,]", text)
    elif re.fullmatch(r"[0-9]+", text):
        whole, rest = text, ""
    else:
        return None
    whole = re.sub(r"[.,]", "", whole)
    if not whole or len(rest) > 2:
        return None
    value = int(whole) * 100 + int((rest + "00")[:2])
    return (-value if negative else value), side


def _year_of(rows):
    """A year written above the table (Periode : 01/12/2026 - 31/12/2026), or None."""
    for row in rows:
        for i in range(len(row)):
            found = re.search(r"\b[0-9]{1,2}[-/.][0-9]{1,2}[-/.](20[0-9]{2})\b", _cell(row, i))
            if found:
                return int(found.group(1))
    return None


def _bank_day(text, year):
    day = _excel_day(text)
    if day is not None:
        return day
    full = _date_text(text)
    if full:
        d, m, y = map(int, full.split("-"))
        return date(y, m, d)
    short = re.fullmatch(r"([0-9]{1,2})[-/.]([0-9]{1,2})", text)
    if short and year:
        try:
            return date(year, int(short.group(2)), int(short.group(1)))
        except ValueError:
            return None
    return None


def _show(value):
    whole, rest = divmod(abs(value), 100)
    return ("-" if value < 0 else "") + "Rp" + f"{whole:,}".replace(",", ".") + (f",{rest:02d}" if rest else "")


def bank_statement(sheets):
    """(Statement, pending rows left out) of a bank mutation table, checked by its own balances;
    StatementError otherwise."""
    found = _table(sheets, BANK_COLUMNS, ("when",))
    if found is not None and not ({"debit", "credit"} & set(found[2]) or "amount" in found[2]):
        found = None
    if found is None:
        raise StatementError("tabel mutasi tidak ditemukan: perlu kolom Tanggal, Keterangan, Debet dan Kredit "
                             "(atau Jumlah dengan DB/CR), dan Saldo")
    rows, start, columns = found
    header = rows[start]
    side_column = columns.get("side")
    if side_column is None and "amount" in columns:
        # A column without a name holding DB / CR, as internet banking writes it next to the amount.
        for index in range(len(header)):
            values = {_cell(row, index).upper() for row in rows[start + 1:]} - {""}
            if index != columns["amount"] and values and values <= set(SIDES):
                side_column = index
                break
    year = _year_of(rows[:start])
    if year is None:
        year = next((day.year for row in rows[start + 1:]
                     for day in [_bank_day(_cell(row, columns["when"]), None)] if day), None)
    summary, read, skipped = {}, [], 0
    for row in rows[start + 1:]:
        when = _cell(row, columns["when"])
        label = next((_SUMMARY[_key(_cell(row, i)).rstrip()] for i in range(len(row))
                      if _key(_cell(row, i)) in _SUMMARY), None)
        if label is not None:
            # The figure of a summary line: in the Saldo column when there is one, else its first amount
            # (never the date column, where an Excel date is a plain number).
            order = [columns.get("balance")] + [i for i in range(len(row)) if i not in (columns["when"],)]
            amounts = [cents(_cell(row, i)) for i in order if i is not None and _cell(row, i)]
            amounts = [amount[0] for amount in amounts if amount is not None]
            if amounts:
                summary.setdefault(label, amounts[0])
            continue
        if not when:
            continue
        if when.upper().startswith("PEND"):
            skipped += 1  # a pending transaction: the bank books it later, with its own date
            continue
        day = _bank_day(when, year)
        if day is None:
            raise StatementError(f"tanggal \"{when[:12]}\" tidak terbaca")
        text = _cell(row, columns.get("text"))
        if "debit" in columns or "credit" in columns:
            out = cents(_cell(row, columns.get("debit")))
            into = cents(_cell(row, columns.get("credit")))
            if bool(out and out[0]) == bool(into and into[0]):
                if not (out and out[0]) and not (into and into[0]) and "saldo awal" in _key(text):
                    balance = cents(_cell(row, columns.get("balance")))
                    if balance:
                        summary.setdefault("opening", balance[0])
                    continue
                raise StatementError(f"baris tanggal {day:%d-%m} perlu satu nilai, di Debet atau di Kredit")
            kind, value = ("OUT", abs(out[0])) if out and out[0] else ("IN", abs(into[0]))
        else:
            amount = cents(_cell(row, columns["amount"]))
            if amount is None:
                raise StatementError(f"nilai pada baris tanggal {day:%d-%m} tidak terbaca")
            side = SIDES.get(_cell(row, side_column).upper()) if side_column is not None else None
            side = side or amount[1] or ("OUT" if amount[0] < 0 else None)
            if side is None:
                raise StatementError("arah transaksi (DB/CR, masuk/keluar) tidak terbaca")
            kind, value = side, abs(amount[0])
        balance = cents(_cell(row, columns.get("balance")))
        read.append((day, kind, value, text, balance[0] if balance else None))
        if len(read) > MAX_BANK_ROWS:
            raise StatementError(f"lebih dari {MAX_BANK_ROWS} transaksi dalam satu berkas")
    if not read:
        raise StatementError("tidak ada transaksi di tabel mutasi")
    months = {(day.year, day.month) for day, *_ in read}
    if len(months) != 1:
        raise StatementError("satu berkas harus berisi satu bulan saja; pecah per bulan")
    (year, month), = months
    credit = sum(value for _, kind, value, _, _ in read if kind == "IN")
    debit = sum(value for _, kind, value, _, _ in read if kind == "OUT")
    first = read[0]
    opening = summary.get("opening")
    if opening is None and first[4] is not None:
        opening = first[4] - (first[2] if first[1] == "IN" else -first[2])
    if opening is None:
        raise StatementError("saldo tidak ada: perlu kolom Saldo atau baris Saldo Awal untuk memeriksa hitungan")
    closing = summary.get("closing")
    if closing is None:
        closing = next((balance for *_, balance in reversed(read) if balance is not None), None)
        if closing is None:
            raise StatementError("saldo akhir tidak ada: perlu kolom Saldo atau baris Saldo Akhir")
        if read[-1][4] is None:
            raise StatementError("baris terakhir tanpa saldo: perlu baris Saldo Akhir untuk memeriksa hitungan")
    for label, total in (("credit", credit), ("debit", debit)):
        if label in summary and abs(summary[label]) != total:
            name = "Mutasi Kredit" if label == "credit" else "Mutasi Debet"
            raise StatementError(f"jumlah {name} hasil baca ({_show(total)}) tidak sama dengan ringkasan "
                                 f"({_show(abs(summary[label]))})")
    if opening + credit - debit != closing:
        raise StatementError(f"saldo awal + masuk - keluar = {_show(opening + credit - debit)}, padahal saldo akhir "
                             f"{_show(closing)} (selisih {_show(closing - opening - credit + debit)})")
    running = opening
    for day, kind, value, text, balance in read:
        running += value if kind == "IN" else -value
        if balance is not None and balance != running:
            raise StatementError(f"saldo pada transaksi tanggal {day:%d-%m} tertulis {_show(balance)}, hitungan "
                                 f"{_show(running)}; ini baris pertama yang tidak cocok")
    return Statement(year, month, "", opening, closing, credit, debit,
                     tuple(Row(day, kind, value, " ".join(text.split())[:400], balance)
                           for day, kind, value, text, balance in read)), skipped
