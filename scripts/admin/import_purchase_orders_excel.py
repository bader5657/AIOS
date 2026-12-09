#!/usr/bin/env python3
"""Import the Owner's old PO workbook into purchase_orders (rencana No 8, langkah 8c).

docs/business/laporan_pembelian.md, "8c: data PO lama dari Excel". Owner
decisions 2026-12-09:
- one PO per photo (ID foto); lines from the sheet "Riwayat Foto" (date,
  EF/SF, size, grammage, quantity, price per sheet incl. PPN), the DP asked
  for from "Dokumen Foto" (DP50% diminta);
- every photo is from one supplier, given with --supplier;
- copied as written: a line without a price stays without one, and the
  workbook's own notes are printed for checking afterwards;
- a photo whose PO is already recorded (a live PO from the same supplier on
  the same date, e.g. typed in Telegram) is skipped, never counted twice.

Usage, on the server as aiosadmin:
  python3 -I import_purchase_orders_excel.py --supplier "PT. UNIVERSAL JASA KEMAS" FILE.xlsx
      dry run: prints what would be imported, changes nothing;
  ... --apply FILE.xlsx
      imports in one transaction. Running it again adds nothing: each photo
      is stored once, under source_reference 'excel-import:<ID foto>'.

Writes through `docker exec aios-postgres psql` as the schema owner, like a
migration. Standard library only. The workbook never enters the repository;
links, file names and other columns are not read.
"""
import argparse
from datetime import date, datetime, timedelta, timezone
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile

SOURCE = "excel-import:"
ACTOR = "excel-import"
WIB = timezone(timedelta(hours=7))
MAX_LINES = 20  # purchase_order_lines.line_number
GRAMMAGE = re.compile(r"[A-Z]{1,3}[0-9]{2,3}(/[A-Z]{1,3}[0-9]{2,3}){1,4}")
SIZE = re.compile(r"([0-9]{2,5})\s*[xX×]\s*([0-9]{2,5})")
PHOTO = re.compile(r"FOTO-[0-9]{1,4}")
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
EXCEL_EPOCH = date(1899, 12, 30)

# Columns (A = 0) of the Owner's workbook, checked against its header row.
LINES_SHEET, LINES_HEADER = "Riwayat Foto", {
    0: "ID baris", 1: "ID foto", 2: "Tanggal PO", 3: "Bahan", 4: "Ukuran (mm)", 5: "Gramatur",
    6: "Dipesan (lbr)", 7: "Harga/lbr (Rp)", 19: "Catatan"}
DOCS_SHEET, DOCS_HEADER = "Dokumen Foto", {0: "ID foto", 8: "DP50% diminta (Rp)", 15: "Catatan"}


def _column(reference):
    letters = re.match(r"[A-Z]+", reference).group(0)
    number = 0
    for letter in letters:
        number = number * 26 + ord(letter) - 64
    return number - 1


def read_sheets(path, names):
    """{sheet name: [row as {column index: value}]} with values as str or float, formulas skipped."""
    with zipfile.ZipFile(path) as book:
        shared = []
        if "xl/sharedStrings.xml" in book.namelist():
            for item in ET.fromstring(book.read("xl/sharedStrings.xml")).findall("m:si", NS):
                shared.append("".join(t.text or "" for t in item.iter("{%s}t" % NS["m"])))
        workbook = ET.fromstring(book.read("xl/workbook.xml"))
        rels = ET.fromstring(book.read("xl/_rels/workbook.xml.rels"))
        targets = {rel.get("Id"): rel.get("Target") for rel in rels}
        sheets = {}
        for sheet in workbook.find("m:sheets", NS):
            if sheet.get("name") not in names:
                continue
            target = targets[sheet.get(REL)].lstrip("/")
            target = target if target.startswith("xl/") else "xl/" + target
            rows = []
            for row in ET.fromstring(book.read(target)).iter("{%s}row" % NS["m"]):
                values = {}
                for cell in row.findall("m:c", NS):
                    kind, raw = cell.get("t"), cell.find("m:v", NS)
                    if kind == "inlineStr":
                        values[_column(cell.get("r"))] = "".join(
                            t.text or "" for t in cell.iter("{%s}t" % NS["m"]))
                    elif raw is None or raw.text is None or kind in ("e", "str"):
                        continue  # empty, an error, or a formula's cached text
                    elif kind == "s":
                        values[_column(cell.get("r"))] = shared[int(raw.text)]
                    elif kind in (None, "n"):
                        values[_column(cell.get("r"))] = float(raw.text)
                rows.append(values)
            sheets[sheet.get("name")] = rows
    missing = [name for name in names if name not in sheets]
    if missing:
        raise ValueError("lembar tidak ada: " + ", ".join(missing))
    return sheets


def _body(rows, header, sheet):
    """The rows under the header row, after checking the header's columns."""
    for index, row in enumerate(rows):
        if row.get(0) == header[0]:
            wrong = [name for column, name in header.items() if str(row.get(column, "")).strip() != name]
            if wrong:
                raise ValueError(f"kolom {sheet} berbeda dari yang diharapkan: " + ", ".join(wrong))
            return rows[index + 1:]
    raise ValueError(f"judul kolom {sheet} tidak ditemukan")


def _whole(value, what, where):
    if type(value) is not float or value <= 0 or value != int(value):
        raise ValueError(f"{where}: {what} bukan angka bulat")
    return int(value)


def read_orders(path):
    """([order], [note]) from the workbook; order = dict(photo, date, dp, lines)."""
    sheets = read_sheets(path, (LINES_SHEET, DOCS_SHEET))
    orders, notes = {}, {}

    def note(photo, text):
        notes.setdefault(photo, {})[" ".join(text.split())] = None
    for row in _body(sheets[LINES_SHEET], LINES_HEADER, LINES_SHEET):
        photo = str(row.get(1, "")).strip()
        if not photo:
            continue
        where = str(row.get(0, photo)).strip()
        if not PHOTO.fullmatch(photo):
            raise ValueError(f"{where}: ID foto tidak dikenal")
        if type(row.get(2)) is not float:
            raise ValueError(f"{where}: tanggal PO kosong")
        day = EXCEL_EPOCH + timedelta(days=int(row[2]))
        category = str(row.get(3, "")).strip().upper()
        if category not in ("EF", "SF"):
            raise ValueError(f"{where}: bahan bukan EF/SF")
        size = SIZE.fullmatch(str(row.get(4, "")).strip())
        grammage = str(row.get(5, "")).replace(" ", "").upper()
        if size is None or not GRAMMAGE.fullmatch(grammage):
            raise ValueError(f"{where}: ukuran atau gramatur tidak terbaca")
        quantity = _whole(row.get(6), "jumlah", where)
        price = None if row.get(7) in (None, "") else _whole(row.get(7), "harga", where)
        order = orders.setdefault(photo, {"photo": photo, "date": day, "dp": None, "lines": []})
        if order["date"] != day:
            raise ValueError(f"{where}: tanggal berbeda dengan baris lain di {photo}")
        width, length = size.group(1), size.group(2)
        order["lines"].append({
            "category": category, "width": int(width), "length": int(length), "grammage": grammage,
            "name": f"SH {category} {width}x{length} {grammage}", "qty": quantity, "price": price})
        if price is None:
            note(photo, f"baris {len(order['lines'])} tanpa harga")
        text = str(row.get(19, "")).strip()
        if text and "Out mengikuti" not in text and "konversi kardus" not in text:
            note(photo, text)
    for row in _body(sheets[DOCS_SHEET], DOCS_HEADER, DOCS_SHEET):
        photo = str(row.get(0, "")).strip()
        if not photo:
            continue
        if photo not in orders:
            raise ValueError(f"{photo}: ada di {DOCS_SHEET} tetapi tanpa baris barang")
        if row.get(8) not in (None, ""):
            orders[photo]["dp"] = _whole(row.get(8), "DP", photo)
        if str(row.get(15, "")).strip():
            note(photo, str(row[15]))
    for order in orders.values():
        if len(order["lines"]) > MAX_LINES:
            raise ValueError(f"{order['photo']}: lebih dari {MAX_LINES} baris")
    notes = [f"{photo}: " + "; ".join(texts) for photo, texts in sorted(notes.items())]
    return sorted(orders.values(), key=lambda o: (o["date"], o["photo"])), notes


def _literal(value):
    if value is None:
        return "NULL"
    if type(value) is int:
        return str(value)
    if type(value) is date:
        return f"DATE '{value.isoformat()}'"
    return "'" + str(value).replace("'", "''") + "'"


def recorded_at(day):
    """Imported POs are dated noon WIB on their order date, so lists stay in order."""
    return datetime(day.year, day.month, day.day, 12, tzinfo=WIB)


def state_sql(supplier):
    """JSON: photos already imported, and dates with a live PO from the supplier entered otherwise."""
    live = ("NOT EXISTS (SELECT 1 FROM purchase_order_cancellations x WHERE x.order_id = o.order_id)")
    return f"""
SELECT json_build_object(
  'imported', COALESCE((SELECT json_agg(substr(source_reference, {len(SOURCE) + 1}))
                        FROM purchase_orders WHERE source_reference LIKE {_literal(SOURCE + '%')}), '[]'::json),
  'recorded', COALESCE((SELECT json_agg(DISTINCT o.order_date) FROM purchase_orders o
                        WHERE lower(btrim(o.supplier_name)) = lower(btrim({_literal(supplier)}))
                          AND o.order_date IS NOT NULL
                          AND o.source_reference NOT LIKE {_literal(SOURCE + '%')}
                          AND (to_regclass('purchase_order_cancellations') IS NULL OR {live})), '[]'::json))
"""


def plan(orders, state):
    """(to import, skipped as already imported, skipped as recorded otherwise)."""
    imported = set(state["imported"])
    recorded = {date.fromisoformat(day) for day in state["recorded"]}
    new, again, duplicate = [], [], []
    for order in orders:
        if order["photo"] in imported:
            again.append(order)
        elif order["date"] in recorded:
            duplicate.append(order)
        else:
            new.append(order)
    return new, again, duplicate


def insert_sql(orders, supplier):
    """One statement block; each PO is added only if its photo was not imported before."""
    parts = []
    for order in orders:
        source = SOURCE + order["photo"]
        head = ", ".join(_literal(v) for v in (supplier, order["date"], order["dp"])) \
            + f", TIMESTAMPTZ '{recorded_at(order['date']).isoformat()}', {_literal(source)}, {_literal(ACTOR)}"
        lines = ",\n".join(
            "(" + ", ".join(_literal(v) for v in (number, line["category"], line["width"], line["length"],
                                                  line["grammage"], line["name"], line["qty"], line["price"])) + ")"
            for number, line in enumerate(order["lines"], 1))
        parts.append(f"""
WITH po AS (
  INSERT INTO purchase_orders (order_id, supplier_name, order_date, dp_requested, recorded_at,
                               source_reference, created_by_actor_reference)
  SELECT gen_random_uuid(), {head}
  WHERE NOT EXISTS (SELECT 1 FROM purchase_orders WHERE source_reference = {_literal(source)})
  RETURNING order_id)
INSERT INTO purchase_order_lines (order_id, line_number, category, width_mm, length_mm, grammage,
                                  material_name, quantity, unit_price)
SELECT po.order_id, l.* FROM po CROSS JOIN (VALUES
{lines}) AS l(line_number, category, width_mm, length_mm, grammage, material_name, quantity, unit_price);""")
    return "\n".join(parts)


def rupiah(value):
    return "Rp" + f"{value:,}".replace(",", ".")


def summary(orders, new, again, duplicate, notes, applied):
    value = sum(l["qty"] * l["price"] for o in new for l in o["lines"] if l["price"] is not None)
    out = [("IMPORT OK" if applied else "UJI COBA (belum disimpan)"),
           f"Foto di Excel     : {len(orders)}",
           f"Akan/sudah masuk  : {len(new)} PO, {sum(len(o['lines']) for o in new)} baris, nilai {rupiah(value)}",
           f"Sudah diimpor     : {len(again)} (dilewati)",
           f"Sudah ada di bot  : {len(duplicate)} (dilewati) "
           + ", ".join(f"{o['photo']} {o['date'].strftime('%d-%m-%Y')}" for o in duplicate)]
    if new:
        out.append(f"Rentang tanggal   : {new[0]['date'].strftime('%d-%m-%Y')} s/d {new[-1]['date'].strftime('%d-%m-%Y')}")
    if notes:
        out.append("Perlu dicek (dimasukkan sesuai Excel):")
        out += ["- " + note for note in notes]
    return "\n".join(out)


def psql(sql, runner=subprocess.run):
    done = runner(
        ["docker", "exec", "-i", "aios-postgres", "sh", "-c",
         'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -qAt -v ON_ERROR_STOP=1 --single-transaction'],
        input=sql, capture_output=True, text=True, timeout=300)
    if done.returncode != 0:
        raise RuntimeError("database: " + (done.stderr.strip().splitlines() or ["error"])[-1])
    return done.stdout.strip()


def main(argv=None, database=psql):
    parser = argparse.ArgumentParser(description="Import the old PO workbook (rencana 8c).")
    parser.add_argument("--supplier", required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("workbook")
    args = parser.parse_args(argv)
    supplier = " ".join(args.supplier.split())
    if not supplier or len(supplier) > 128:
        print("IMPORT ERROR: supplier kosong atau terlalu panjang", file=sys.stderr)
        return 2
    try:
        orders, notes = read_orders(args.workbook)
        new, again, duplicate = plan(orders, json.loads(database(state_sql(supplier))))
        if args.apply and new:
            database(insert_sql(new, supplier))
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, ET.ParseError, RuntimeError) as error:
        print(f"IMPORT ERROR: {error}", file=sys.stderr)
        return 1
    print(summary(orders, new, again, duplicate, notes, args.apply))
    return 0


if __name__ == "__main__":
    sys.exit(main())
