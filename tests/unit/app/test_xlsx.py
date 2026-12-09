from datetime import date, datetime
from decimal import Decimal
import io
import unittest
import xml.etree.ElementTree as ET
import zipfile

from core.app.xlsx import column, workbook

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def cells(data, sheet=1):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        root = ET.fromstring(archive.read(f"xl/worksheets/sheet{sheet}.xml"))
    found = {}
    for cell in root.iter(f"{{{NS['m']}}}c"):
        text = cell.find("m:is/m:t", NS)
        value = cell.find("m:v", NS)
        found[cell.get("r")] = (text.text if text is not None else value.text, cell.get("s"))
    return found


class XlsxTests(unittest.TestCase):
    def test_columns(self):
        self.assertEqual([column(i) for i in (0, 25, 26, 51, 701, 702)], ["A", "Z", "AA", "AZ", "ZZ", "AAA"])

    def test_values_and_styles(self):
        data = workbook((("Barang masuk", ("Tanggal", "Nama", "Jumlah"),
                          [[date(2026, 12, 5), "=SUM(A1) <b>\x01", Decimal("6022.000000")],
                           [None, " a ", Decimal("2.5")], [None, "", 7]], (12, 20, 10)),
                         ("Stok", ("Bahan",), [], ())))
        self.assertEqual(cells(data), {
            "A1": ("Tanggal", "1"), "B1": ("Nama", "1"), "C1": ("Jumlah", "1"),
            "A2": ("46361", "2"), "B2": ("=SUM(A1) <b>", None), "C2": ("6022", "4"),
            "B3": (" a ", None), "C3": ("2.5", "3"), "C4": ("7", "4")})
        self.assertEqual(cells(data, 2), {"A1": ("Bahan", "1")})
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertEqual(sorted(archive.namelist()), [
                "[Content_Types].xml", "_rels/.rels", "xl/_rels/workbook.xml.rels", "xl/styles.xml",
                "xl/workbook.xml", "xl/worksheets/sheet1.xml", "xl/worksheets/sheet2.xml"])
            for name in archive.namelist():
                ET.fromstring(archive.read(name))  # every part is well-formed XML
            self.assertIn('name="Barang masuk"', archive.read("xl/workbook.xml").decode())
            self.assertIn('formatCode="#,##0.######"', archive.read("xl/styles.xml").decode())

    def test_refusals(self):
        for bad in (True, datetime(2026, 1, 1), Decimal("NaN"), 1.5, object()):
            with self.subTest(bad=bad), self.assertRaises((TypeError, ValueError)):
                workbook((("A", ("x",), [[bad]], ()),))
        for sheets in ((), (("A", (), [], ()), ("a", (), [], ())), (("a/b", (), [], ()),), (("x" * 32, (), [], ()),)):
            with self.subTest(sheets=sheets), self.assertRaises(ValueError):
                workbook(sheets)


if __name__ == "__main__":
    unittest.main()
