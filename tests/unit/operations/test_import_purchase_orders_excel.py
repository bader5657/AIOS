from datetime import date
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import unittest.mock
from xml.sax.saxutils import escape
import zipfile

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts/admin/import_purchase_orders_excel.py"
spec = importlib.util.spec_from_file_location("import_purchase_orders_excel", SCRIPT)
importer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(importer)

LINES_HEADER = ["ID baris", "ID foto", "Tanggal PO", "Bahan", "Ukuran (mm)", "Gramatur", "Dipesan (lbr)",
                "Harga/lbr (Rp)", "Nilai baris (Rp)", "Out/lbr", "Potensi pcs", "Potensi kodi", "Bahan/pcs (Rp)",
                "Bahan/kodi (Rp)", "Diterima (lbr)", "Bukti penerimaan", "Sisa (lbr)", "Status penerimaan",
                "Sumber foto", "Catatan"]
DOCS_HEADER = ["ID foto", "Tanggal PO", "Baris", "EF (lbr)", "SF (lbr)", "Harga terbaca (baris)",
               "Nilai terbaca (Rp)", "Nilai lengkap (Rp)", "DP50% diminta (Rp)", "DP50% hitung (Rp)",
               "Selisih DP (Rp)", "Pemeriksaan DP", "Transfer tanpa label DP (Rp)", "Sumber foto", "Nama file",
               "Catatan", "Dibayar (Rp)", "Bukti transfer"]


def serial(day):
    return float((day - date(1899, 12, 30)).days)


def line(row_id, photo, day, category, size, grammage, qty, price, note=""):
    row = [row_id, photo, serial(day), category, size, grammage, float(qty),
           None if price is None else float(price)] + [None] * 11 + [note]
    row[18] = "https://example.invalid/photo"  # links are never read
    return row


def document(photo, day, dp, note=""):
    row = [photo, serial(day)] + [None] * 16
    row[8] = None if dp is None else float(dp)
    row[15] = note
    return row


LINES = [
    line("FOTO-001-1", "FOTO-001", date(2025, 7, 31), "EF", "630x550", "K150/M125/M125", 3000, 1417),
    line("FOTO-002-1", "FOTO-002", date(2025, 8, 12), "SF", "540x470", "M125/M125", 5000, 634,
         " Single face: konversi kardus menunggu konfirmasi."),
    line("FOTO-003-1", "FOTO-003", date(2026, 9, 2), "EF", "1175x525", "K125/M125/M125", 6000, 2882),
    line("FOTO-004-1", "FOTO-004", date(2026, 10, 30), "EF", "700x565", "K125/M125/M125", 6000, 1936),
    line("FOTO-004-2", "FOTO-004", date(2026, 10, 30), "EF", "920x540", "WK150/M125/M125", 3000, None,
         "Harga 920x540 tulisan tidak pasti."),
]
DOCS = [document("FOTO-001", date(2025, 7, 31), 2125500), document("FOTO-002", date(2025, 8, 12), 1585000),
        document("FOTO-003", date(2026, 9, 2), None, "Permintaan transfer tanpa label DP50%."),
        document("FOTO-004", date(2026, 10, 30), None)]


def _cell(column, row_number, value, shared):
    reference = chr(65 + column) + str(row_number)
    if value is None:
        return ""
    if type(value) is float:
        return f'<c r="{reference}"><v>{value!r}</v></c>'
    if row_number % 2:  # both string forms a workbook may use
        return f'<c r="{reference}" t="inlineStr"><is><t>{escape(value)}</t></is></c>'
    shared.append(value)
    return f'<c r="{reference}" t="s"><v>{len(shared) - 1}</v></c>'


def workbook(path, lines=LINES, docs=DOCS, lines_header=LINES_HEADER):
    """A minimal .xlsx like the Owner's: notes above the header, data from row 7."""
    shared = []

    def sheet(title, header, rows):
        body = [[title], [], [], [], [], header] + rows
        xml = "".join(f'<row r="{n}">' + "".join(_cell(c, n, v, shared) for c, v in enumerate(values)) + "</row>"
                      for n, values in enumerate(body, 1))
        return ('<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                f"<sheetData>{xml}</sheetData></worksheet>")

    sheets = {"Rekap": sheet("Rekap", ["Ukuran (mm)"], []), "Riwayat Foto": sheet("RIWAYAT", lines_header, lines),
              "Dokumen Foto": sheet("DOKUMEN", DOCS_HEADER, docs)}
    strings = "".join(f"<si><t>{escape(s)}</t></si>" for s in shared)
    with zipfile.ZipFile(path, "w") as book:
        book.writestr("xl/workbook.xml", (
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
            + "".join(f'<sheet name="{name}" sheetId="{n}" r:id="rId{n}"/>' for n, name in enumerate(sheets, 1))
            + "</sheets></workbook>"))
        book.writestr("xl/_rels/workbook.xml.rels", (
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(f'<Relationship Id="rId{n}" Target="worksheets/sheet{n}.xml"/>' for n in range(1, 4))
            + "</Relationships>"))
        for n, xml in enumerate(sheets.values(), 1):
            book.writestr(f"xl/worksheets/sheet{n}.xml", xml)
        book.writestr("xl/sharedStrings.xml", (
            '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">' + strings + "</sst>"))
    return path


class ImportPurchaseOrdersExcelTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = str(Path(self.folder.name) / "po.xlsx")

    def tearDown(self):
        self.folder.cleanup()

    def test_one_po_per_photo_with_lines_dp_and_notes(self):
        orders, notes = importer.read_orders(workbook(self.path))
        self.assertEqual([o["photo"] for o in orders], ["FOTO-001", "FOTO-002", "FOTO-003", "FOTO-004"])
        first, sheet_face, _, last = orders
        self.assertEqual((first["date"], first["dp"]), (date(2025, 7, 31), 2125500))
        self.assertEqual(first["lines"], [{"category": "EF", "width": 630, "length": 550,
                                           "grammage": "K150/M125/M125", "name": "SH EF 630x550 K150/M125/M125",
                                           "qty": 3000, "price": 1417}])
        self.assertEqual(sheet_face["lines"][0]["name"], "SH SF 540x470 M125/M125")
        self.assertEqual([(l["name"], l["price"]) for l in last["lines"]],
                         [("SH EF 700x565 K125/M125/M125", 1936), ("SH EF 920x540 WK150/M125/M125", None)])
        self.assertIsNone(last["dp"])
        # Conversion notes are left out; the rest are listed once per photo.
        self.assertEqual(notes, ["FOTO-003: Permintaan transfer tanpa label DP50%.",
                                 "FOTO-004: baris 2 tanpa harga; Harga 920x540 tulisan tidak pasti."])

    def test_a_changed_workbook_is_refused_not_guessed(self):
        header = list(LINES_HEADER)
        header[7] = "Harga"
        with self.assertRaisesRegex(ValueError, "kolom Riwayat Foto berbeda"):
            importer.read_orders(workbook(self.path, lines_header=header))
        bad = [line("FOTO-001-1", "FOTO-001", date(2025, 7, 31), "EF", "630x550", "K150", 3000, 1417)]
        with self.assertRaisesRegex(ValueError, "FOTO-001-1: ukuran atau gramatur"):
            importer.read_orders(workbook(self.path, lines=bad, docs=DOCS[:1]))
        half = [line("FOTO-001-1", "FOTO-001", date(2025, 7, 31), "EF", "630x550", "K150/M125/M125", 2999.5, 1)]
        with self.assertRaisesRegex(ValueError, "jumlah bukan angka bulat"):
            importer.read_orders(workbook(self.path, lines=half, docs=DOCS[:1]))
        with self.assertRaisesRegex(ValueError, "FOTO-002: ada di Dokumen Foto"):
            importer.read_orders(workbook(self.path, lines=LINES[:1], docs=DOCS[:2]))

    def test_plan_skips_imported_photos_and_dates_already_recorded(self):
        orders, _ = importer.read_orders(workbook(self.path))
        new, again, duplicate = importer.plan(orders, {"imported": ["FOTO-001"], "recorded": ["2026-09-02"]})
        self.assertEqual([o["photo"] for o in new], ["FOTO-002", "FOTO-004"])
        self.assertEqual([o["photo"] for o in again], ["FOTO-001"])
        self.assertEqual([o["photo"] for o in duplicate], ["FOTO-003"])

    def test_dry_run_changes_nothing_and_apply_writes_once(self):
        workbook(self.path)
        calls = []

        def database(sql):
            calls.append(sql)
            return json.dumps({"imported": [], "recorded": ["2026-09-02"]})

        with unittest.mock.patch("builtins.print") as printed:
            self.assertEqual(importer.main(["--supplier", " PT.  UNIVERSAL JASA KEMAS ", self.path],
                                           database=database), 0)
        self.assertEqual(len(calls), 1)
        text = printed.call_args[0][0]
        self.assertTrue(text.startswith("UJI COBA (belum disimpan)"))
        self.assertIn("Akan/sudah masuk  : 3 PO, 4 baris, nilai Rp19.037.000", text)
        self.assertIn("Sudah ada di bot  : 1 (dilewati) FOTO-003 02-09-2026", text)
        with unittest.mock.patch("builtins.print") as printed:
            importer.main(["--supplier", "PT. UNIVERSAL JASA KEMAS", "--apply", self.path], database=database)
        self.assertTrue(printed.call_args[0][0].startswith("IMPORT OK"))
        self.assertEqual(len(calls), 3)
        self.assertIn("'PT. UNIVERSAL JASA KEMAS'", calls[2])
        self.assertNotIn("FOTO-003", calls[2])
        self.assertNotIn("example.invalid", calls[2])

    def test_errors_are_one_line(self):
        with unittest.mock.patch("sys.stderr") as stderr:
            self.assertEqual(importer.main(["--supplier", "X", self.path + ".missing"],
                                           database=lambda sql: "{}"), 1)
        self.assertIn("IMPORT ERROR", "".join(call.args[0] for call in stderr.write.call_args_list))

    def test_text_is_quoted_for_sql(self):
        self.assertEqual(importer._literal("PT. O'Neil"), "'PT. O''Neil'")
        self.assertEqual(importer.recorded_at(date(2025, 7, 31)).isoformat(), "2025-07-31T12:00:00+07:00")


if __name__ == "__main__":
    unittest.main()
