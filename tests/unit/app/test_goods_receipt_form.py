import unittest
from decimal import Decimal

from core.app.goods_receipt_form import (
    FormError, HELP, TEMPLATE, colly_layout, colly_text, input_kind, line_total, parse_form, quantity_text, rupiah,
)

FORM = (
    "Supplier: Suplier Box\n"
    "No. Surat Jalan: 0123\n"
    "Tanggal: 01-09-2025\n"
    "Barang:\n"
    "Lem Pelangi; 200 kg; 31.000; 40 coli\n"
    "Kertas Duplex 60x90; 1.500 lembar; Rp2.500,-\n"
    "Benang; 2,5 roll\n"
)


class GoodsReceiptFormTests(unittest.TestCase):
    def test_input_kinds(self):
        self.assertEqual(input_kind("  Catat Barang Masuk "), "start")
        self.assertEqual(input_kind("batal barang"), "cancel")
        self.assertEqual(input_kind("STOK"), "stock")
        self.assertEqual(input_kind("konfirmasi_barang abc"), "confirm")
        self.assertEqual(input_kind(FORM), "form")
        self.assertEqual(input_kind("Supplier: x\nrusak"), "form")
        for text in ("halo", "Nama: Ani", "stok kertas", None, 5):
            self.assertIsNone(input_kind(text))

    def test_full_form_snapshot(self):
        self.assertEqual(parse_form(FORM), {
            "supplier": "Suplier Box",
            "document_number": "0123",
            "document_date": "2025-09-01",
            "items": [
                {"name": "Lem Pelangi", "qty": "200", "unit": "kg", "price": "31000", "colly": 40, "per_colly": "5"},
                {"name": "Kertas Duplex 60x90", "qty": "1500", "unit": "sheet", "price": "2500", "colly": None, "per_colly": None},
                {"name": "Benang", "qty": "2.5", "unit": "roll", "price": None, "colly": None, "per_colly": None},
            ],
        })

    def test_copied_bot_message_with_help_and_optional_fields_empty(self):
        text = HELP + "\n\n" + TEMPLATE.replace("Supplier:", "Supplier:  Toko  Kertas ") + "Kardus | 10 pcs | - | 2 koli"
        snapshot = parse_form(text)
        self.assertEqual(snapshot["supplier"], "Toko Kertas")
        self.assertIsNone(snapshot["document_number"])
        self.assertIsNone(snapshot["document_date"])
        self.assertEqual(snapshot["items"], [
            {"name": "Kardus", "qty": "10", "unit": "pcs", "price": None, "colly": 2, "per_colly": "5"}])

    def test_invalid_forms_are_rejected(self):
        bad = (
            "Barang:\nLem; 1 kg",                                   # no supplier
            "Supplier: A\nBarang:",                                 # no items
            "Supplier: A\nBarang:\nLem; 1 liter",                   # unknown unit
            "Supplier: A\nBarang:\nLem; 0 kg",                      # zero
            "Supplier: A\nBarang:\nKertas; 2,5 lembar",            # fractional sheet
            "Supplier: A\nBarang:\nLem; 10 kg; 5.000; 3 coli",     # not divisible
            "Supplier: A\nBarang:\nLem; 10 kg; 5.000; 6.000",      # two prices
            "Supplier: A\nTanggal: 31-02-2025\nBarang:\nLem; 1 kg",
            "Supplier: A\nSupplier: B\nBarang:\nLem; 1 kg",
            "Supplier: A\nAlamat: x\nBarang:\nLem; 1 kg",
            "Supplier: A\nBarang:\n" + "\n".join(f"B{i}; 1 kg" for i in range(21)),
            "Supplier: A\nBarang:\nLem; 1 kg; 12.34",
            "x" * 3501,
        )
        for text in bad:
            with self.subTest(text=text[:40]), self.assertRaises(ValueError):
                parse_form(text)

    def test_sheet_sizes_and_gramatur_have_one_spelling(self):
        form = ("Supplier: S\nBarang:\n"
                "Sheet E Flute 540 X 920  K125 / M125/M125; 3.000 lbr; Rp 1.934\n"
                "Box 2 x 3; 2 pcs\n")
        items = parse_form(form)["items"]
        self.assertEqual(items[0]["name"], "Sheet E Flute 540x920 K125/M125/M125")
        self.assertEqual((items[0]["qty"], items[0]["unit"], items[0]["price"]), ("3000", "sheet", "1934"))
        # Only an x between digits is a size; words keep their letters.
        self.assertEqual(items[1]["name"], "Box 2x3")

    def test_printed_delivery_note_lines(self):
        # As printed on real delivery notes: comma thousands, full colly plus one loose colly.
        form = ("Supplier: Pabrik Sheet\nNo. Surat Jalan: SJ-1\nTanggal: 19-09-2026\nBarang:\n"
                "SH EF 700 X 565 K125/M125/M125; 6,072 Lbr; 1.936; 121 coly @ 50 Lbr\n"
                "SH EF 700 X 565 K125/M125/M125; 10,500 Lbr; ; 210 coly @ 50\n"
                "Lem; 1,5 kg\n")
        items = parse_form(form)["items"]
        self.assertEqual(items[0], {"name": "SH EF 700x565 K125/M125/M125", "qty": "6072", "unit": "sheet",
                                    "price": "1936", "colly": 121, "per_colly": "50"})
        self.assertEqual((items[1]["qty"], items[1]["colly"], items[1]["per_colly"]), ("10500", 210, "50"))
        self.assertEqual(items[2]["qty"], "1.5")  # kg keeps the decimal comma
        self.assertEqual(colly_text(items[0]), "121 coli @ 50 lembar + 1 coli 22 lembar")
        self.assertEqual(colly_layout(items[0]), (121, Decimal(50), Decimal(22)))
        self.assertEqual(colly_text(items[1]), "210 coli @ 50 lembar")

    def test_colly_that_do_not_match_the_quantity_are_rejected(self):
        for line in ("A; 6072 lbr; 122 coli",           # uneven split needs @
                     "A; 6000 lbr; 121 coli @ 50",      # colly exceed the quantity
                     "A; 6100 lbr; 121 coli @ 50",      # loose part bigger than a colly
                     "A; 100 lbr; 2 coli @ 33,5",       # fractional sheets
                     "A; 100 kg; 2 coli @ 40 lbr"):     # unit differs
            with self.subTest(line=line), self.assertRaises(ValueError):
                parse_form("Supplier: S\nBarang:\n" + line)

    def test_malformed_separators_are_rejected(self):
        for quantity in ("1.2,3 kg", "12.34,5 kg", "1,2,3 kg", "1.234,5.6 kg"):
            with self.subTest(quantity=quantity), self.assertRaises(ValueError):
                parse_form("Supplier: S\nBarang:\nA; " + quantity)
        self.assertEqual(parse_form("Supplier: S\nBarang:\nA; 1.234,5 kg")["items"][0]["qty"], "1234.5")

    def test_number_formatting(self):
        self.assertEqual(rupiah(6200000), "Rp6.200.000")
        self.assertEqual(quantity_text("1500", "sheet"), "1.500 lembar")
        self.assertEqual(quantity_text("2.5", "roll"), "2,5 roll")
        self.assertEqual(line_total({"qty": "2.5", "price": "1001"}), 2503)  # 2502.5 rounds up
        self.assertIsNone(line_total({"qty": "1", "price": None}))


class FormErrorHintTests(unittest.TestCase):
    def hint(self, text):
        with self.assertRaises(FormError) as caught:
            parse_form(text)
        return caught.exception.hint

    def test_hint_names_the_item_and_shows_the_colly_sum(self):
        hint = self.hint("Supplier: A\nBarang:\nLem; 1 kg\nSH EF 630x560; 5.138 lembar; 62 coli @ 50")
        self.assertEqual(hint, "barang ke-2: 62 coli @ 50 lembar = 3.100 lembar, padahal jumlahnya 5.138 lembar; "
                               "sisa harus 0 sampai kurang dari isi satu coli")

    def test_other_hints(self):
        cases = {
            "Barang:\nLem; 1 kg": "Supplier wajib diisi",
            "Supplier: A\nBarang:": "belum ada barang di bawah 'Barang:'",
            "Supplier: A\nBarang:\nLem; 1 liter": "barang ke-1: jumlah '1 liter' tidak terbaca; satuan kg, lembar, pcs, roll atau pack",
            "Supplier: A\nBarang:\nLem": "barang ke-1: tulis nama dan jumlah dipisah titik koma, mis. 'Lem; 200 kg'",
            "Supplier: A\nBarang:\nKertas; 10,5 lembar": "barang ke-1: jumlah lembar harus bulat",
            "Supplier: A\nBarang:\nKertas; 10 lembar; abc": "barang ke-1: 'abc' tidak terbaca sebagai harga atau coli",
            "Supplier: A\nTanggal: 31-02-2026\nBarang:\nLem; 1 kg": "tanggal '31-02-2026' tidak terbaca; tulis 01-09-2025",
            "Supplier: A\nhalo\nBarang:\nLem; 1 kg": "baris 'halo' tidak dikenal",
            "Supplier: A\nSupplier: B\nBarang:\nLem; 1 kg": "Supplier ditulis dua kali",
        }
        for text, hint in cases.items():
            with self.subTest(text=text):
                self.assertEqual(self.hint(text), hint)

    def test_long_written_values_are_cut(self):
        value = ("\tx" * 1500)[:3000]
        hint = self.hint("Supplier: A\nBarang:\nLem; " + value + " kg")
        self.assertEqual(hint, "barang ke-1: jumlah '" + "x " * 15 + "…' tidak terbaca; "
                               "satuan kg, lembar, pcs, roll atau pack")
        self.assertLessEqual(len(FormError("y" * 5000).hint), 300)


if __name__ == "__main__":
    unittest.main()
