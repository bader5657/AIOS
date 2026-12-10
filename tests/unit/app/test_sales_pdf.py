from datetime import date
from decimal import Decimal
import re
import unittest

from core.app.sales_pdf import ROWS_PER_PAGE, nota_pdf

NOTA = {"business": ["Toko Contoh"], "number": "P-0001", "day": date(2026, 6, 9), "customer": "Irfan",
        "city": "Daleman", "address": None, "total": Decimal(3550000), "paid": Decimal(3550000),
        "printed": date(2026, 12, 10),
        "lines": [("40 kodi", "Inner EF Pelangi", "Rp30.000/kodi", Decimal(1200000)),
                  ("50 kodi", "Inner EF Lea", "Rp47.000/kodi", Decimal(2350000))]}


class NotaPdfTests(unittest.TestCase):
    def check_structure(self, data):
        """Every object the cross-reference table names starts where it says."""
        start = int(re.search(rb"startxref\n([0-9]+)\n%%EOF\n$", data).group(1))
        table = data[start:].split(b"\n")
        self.assertEqual(table[0], b"xref")
        count = int(table[1].split()[1])
        for number in range(1, count):
            offset = int(table[2 + number].split()[0])
            self.assertTrue(data[offset:].startswith(f"{number} 0 obj".encode()), number)
        for length, stream in re.findall(rb"/Length ([0-9]+) >>\nstream\n(.*?)\nendstream", data, re.S):
            self.assertEqual(int(length), len(stream))

    def test_a_paid_nota(self):
        data = nota_pdf(NOTA)
        self.check_structure(data)
        self.assertEqual(data.count(b"/Type /Page "), 1)
        for text in (b"(NOTA)", b"(LUNAS)", b"(Rp3.550.000)", b"Inner EF Pelangi", b"(Dicetak 10-12-2026 dari AIOS)"):
            self.assertIn(text, data)
        self.assertNotIn(b"(Sisa)", data)

    def test_unpaid_many_lines_and_odd_text(self):
        lines = [(f"{n} pcs", f"Produk (ke-{n}) \\\\", "Rp1.000", Decimal(1000))
                 for n in range(ROWS_PER_PAGE + 5)]
        data = nota_pdf(dict(NOTA, business=[], lines=lines, paid=Decimal(0), customer="Ïrfan ☺"))
        self.check_structure(data)
        self.assertEqual(data.count(b"/Type /Page "), 2)
        self.assertIn(b"/Count 2", data)
        self.assertIn(b"(Hal. 2/2)", data)
        self.assertIn(b"\\(ke-1\\)", data)
        self.assertIn("(Ïrfan ? \\(Daleman\\))".encode("latin-1"), data)
        self.assertNotIn(b"(Dibayar)", data)
        self.assertNotIn(b"(Toko Contoh)", data)

    def test_wide_prices_and_totals_are_printed_whole(self):
        lines = [("40 kodi", "Inner EF Pelangi Super Tebal", "Rp10.000.000/kodi", Decimal(400000000)),
                 ("5 pcs", "Box", "Rp1.000", Decimal(1234567890))]
        data = nota_pdf(dict(NOTA, lines=lines, total=Decimal(1634567890)))
        self.check_structure(data)
        text = data.decode("latin-1")
        for piece in ("Rp10.000.000", "/kodi", "Rp400.000.000", "Rp1.234.567.", "890)", "Super Tebal"):
            self.assertIn(piece, text)
        self.assertNotIn("~", text)

    def test_rows_that_wrap_fill_pages_by_their_lines(self):
        lines = [(f"{n} pcs", "Nama barang yang panjang sekali sampai tiga baris", "Rp1.000", Decimal(1000))
                 for n in range(20)]
        data = nota_pdf(dict(NOTA, lines=lines, paid=Decimal(0)))
        self.check_structure(data)
        self.assertEqual(data.count(b"/Type /Page "), 3)  # 3 lines a row, 9 rows (27 lines) a page


if __name__ == "__main__":
    unittest.main()
