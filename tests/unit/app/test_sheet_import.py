import unittest
from datetime import date

from core.adapters.telegram.sheet_import import read
from core.app.bca_statement import StatementError
from core.app.document_text import excel_sheets
from core.app.product_photo import rows_from_reading
from core.app.purchase_order_photo import form_from_po_reading
from core.app.sheet_import import SheetError, bank_statement, cents, po_reading, product_reading
from tests.unit.app.test_document_text import excel


def table(*rows):
    return [("Lembar1", [list(row) for row in rows])]


class AmountTests(unittest.TestCase):
    def test_written_amounts(self):
        self.assertEqual(cents("1.000.000,00"), (100000000, None))
        self.assertEqual(cents("1,000,000.00"), (100000000, None))
        self.assertEqual(cents("Rp 250.000"), (25000000, None))
        self.assertEqual(cents("1500000"), (150000000, None))
        self.assertEqual(cents("12500,5"), (1250050, None))
        self.assertEqual(cents("-500.000"), (-50000000, None))
        self.assertEqual(cents("10.000,00 CR"), (1000000, "IN"))
        self.assertEqual(cents("10.000,00DB"), (1000000, "OUT"))
        for text in ("", "abc", "1.2.3,4,5", "01/12"):
            self.assertIsNone(cents(text), text)


class ProductTests(unittest.TestCase):
    def test_a_product_list_becomes_the_photo_reading(self):
        sheets = table(("Daftar produk uji",), ("No", "Nama Barang", "Ukuran", "out 1", "out 2", "Gramatur"),
                       ("1", "Produk Uji A", "29x15,5x9,5", "540x480", "", "K125/M125/M125"),
                       ("2", "Produk Uji B", "20x20x10", "500x400", "250x400", ""),
                       ("", "", "", "", "", ""))
        rows = rows_from_reading(product_reading(sheets))
        self.assertEqual([product["name"] for product in rows["products"]], ["Produk Uji A", "Produk Uji B"])
        self.assertEqual(rows["products"][0]["sheets"],
                         [{"size": "540x480", "out": "1", "category": "", "grammage": "K125/M125/M125"}])
        self.assertEqual([sheet["out"] for sheet in rows["products"][1]["sheets"]], ["1", "2"])
        with self.assertRaises(SheetError):
            product_reading(table(("Tanggal", "Jumlah"), ("1", "2")))

    def test_a_delivery_note_table_and_total_rows_are_not_products(self):
        # Owner 2026-12-21: a surat jalan in Excel sent as a product list became four "products", one "Total".
        with self.assertRaisesRegex(SheetError, "bukan daftar produk"):
            product_reading(table(("No", "Nama Barang", "Kategori", "Ukuran (mm)", "Banyaknya (lbr)"),
                                  ("1", "SH EF 600 X 1000 K125/M125/M125", "EF", "600x1000", "6030"),
                                  ("", "Total", "", "", "6030")))
        reading = product_reading(table(("Nama", "Ukuran"), ("Produk Uji A", "20x20x10"), ("Total", "")))
        self.assertEqual([item["name_text"] for item in reading["products"]], ["Produk Uji A"])
        reading = po_reading(table(("Ukuran", "Jumlah"), ("565x700", "10"), ("Total", "10")))
        self.assertEqual(len(reading["items"]), 1)


class PurchaseOrderTests(unittest.TestCase):
    def test_one_po_with_its_details_above_the_table(self):
        sheets = table(("Supplier:", "Supplier Uji"), ("Tanggal", "46012"), ("No. PO", "PO-UJI-1"), ("DP", "1.000.000"),
                       (), ("Kategori", "Ukuran (mm)", "Gramatur", "Dipesan (lbr)", "Harga/lbr (Rp)"),
                       ("EF", "565x700", "K125/M125/M125", "1000", "1898,5"),
                       ("EF", "500x600", "K150/M125/K150", "500", ""))
        reading = po_reading(sheets)
        self.assertEqual((reading["supplier"], reading["document_number"], reading["date_text"], reading["category"]),
                         ("Supplier Uji", "PO-UJI-1", "21-12-2025", "EF"))
        form, notes = form_from_po_reading(reading)
        self.assertIn("Supplier: Supplier Uji", form)
        self.assertIn("EF 565x700 K125/M125/M125; 1000; 1898,5", form)
        self.assertIn("DP diminta: 1.000.000", form)

    def test_several_pos_or_incomplete_rows_are_refused(self):
        header = ("Supplier", "Tanggal", "Ukuran", "Jumlah")
        with self.assertRaisesRegex(SheetError, "2 PO"):
            po_reading(table(header, ("Supplier Uji", "01-12-2026", "565x700", "10"),
                             ("Supplier Uji", "02-12-2026", "565x700", "10")))
        with self.assertRaisesRegex(SheetError, "tanpa ukuran"):
            po_reading(table(header, ("Supplier Uji", "01-12-2026", "", "10")))


class BankTests(unittest.TestCase):
    def test_debit_credit_and_balance(self):
        statement, pending = bank_statement(table(
            ("Tanggal", "Keterangan", "Debet", "Kredit", "Saldo"),
            ("01/12/2026", "Saldo awal", "", "", "1.000.000,00"),
            ("02/12/2026", "Transfer dari Toko Uji", "", "250.000,00", "1.250.000,00"),
            ("05/12/2026", "Bayar Supplier Uji", "100.000,00", "", "1.150.000,00")))
        self.assertEqual((statement.year, statement.month, statement.opening, statement.closing), (2026, 12,
                                                                                                    100000000, 115000000))
        self.assertEqual([(row.day, row.kind, row.cents) for row in statement.rows],
                         [(date(2026, 12, 2), "IN", 25000000), (date(2026, 12, 5), "OUT", 10000000)])
        self.assertEqual(pending, 0)

    def test_internet_banking_layout_with_a_side_column_and_summary(self):
        statement, pending = bank_statement(table(
            ("No. rekening", ":", "0000"), ("Periode", ":", "01/11/2026 - 30/11/2026"), (),
            ("Tanggal Transaksi", "Keterangan", "Cabang", "Jumlah", "", "Saldo"),
            ("'03/11", "TRSF E-BANKING CR Toko Uji", "'0000", "200,000.00", "CR", "700,000.00"),
            ("'04/11", "BIAYA ADM", "'0000", "10,000.00", "DB", "690,000.00"),
            ("PEND", "TRSF PENDING", "'0000", "5,000.00", "DB", ""),
            ("Saldo Awal", ":", "500,000.00"), ("Mutasi Kredit", ":", "200,000.00", "1"),
            ("Mutasi Debet", ":", "10,000.00", "1"), ("Saldo Akhir", ":", "690,000.00")))
        self.assertEqual((statement.month, statement.opening, statement.closing, statement.credit, statement.debit),
                         (11, 50000000, 69000000, 20000000, 1000000))
        self.assertEqual(pending, 1)

    def test_figures_that_do_not_add_up_are_refused(self):
        header = ("Tanggal", "Keterangan", "Debet", "Kredit", "Saldo")
        with self.assertRaisesRegex(StatementError, "tertulis"):
            bank_statement(table(header, ("01-12-2026", "Masuk", "", "100", "100"),
                                 ("02-12-2026", "Keluar", "50", "", "60"), ("03-12-2026", "Masuk", "", "10", "60")))
        with self.assertRaisesRegex(StatementError, "satu bulan"):
            bank_statement(table(header, ("30-11-2026", "Masuk", "", "100", "100"),
                                 ("01-12-2026", "Masuk", "", "100", "200")))
        with self.assertRaisesRegex(StatementError, "saldo"):
            bank_statement(table(("Tanggal", "Keterangan", "Debet", "Kredit"), ("01-12-2026", "Masuk", "", "100")))
        with self.assertRaisesRegex(StatementError, "Debet atau di Kredit"):
            bank_statement(table(header, ("01-12-2026", "Dua-duanya", "10", "10", "0")))


class FileTests(unittest.TestCase):
    def test_an_excel_product_list_and_refusals(self):
        data = excel('<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c>'
                     '<c r="C1" t="s"><v>3</v></c></row>'
                     '<row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2" t="s"><v>4</v></c><c r="C2"><v>540.5</v></c></row>',
                     shared=("Nama", "Ukuran", "Produk Uji A", "out 1", "20x20x10"))
        self.assertEqual(excel_sheets(data)[0][1][1][2], "540,5")
        kind, rows = read("produk", "produk.xlsx", data)
        self.assertEqual(kind, "produk")
        self.assertEqual(rows["products"][0]["name"], "Produk Uji A")
        self.assertEqual(read("produk", "lama.xls", b"\xd0\xcf\x11\xe0lama")[0], "error")
        kind, text = read("po", "po.csv", "Nama,Harga\nProduk Uji A,10\n".encode())
        self.assertEqual(kind, "error")
        self.assertIn("Tabel PO tidak ditemukan", text)
        kind, text = read("bank", "mutasi.csv", "Tanggal,Keterangan,Debet,Kredit\n01-12-2026,Masuk,,100\n".encode())
        self.assertEqual(kind, "error")
        self.assertTrue(text.startswith("❌ Mutasi tidak diimpor"))
        many = "Nama,Ukuran\n" + "".join(f"Produk Uji {n},20x20x10\n" for n in range(40))
        self.assertIn("paling banyak 30", read("produk", "banyak.csv", many.encode())[1])


if __name__ == "__main__":
    unittest.main()
