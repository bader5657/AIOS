import unittest

from core.app.goods_receipt_form import (
    HELP, TEMPLATE, input_kind, line_total, parse_form, quantity_text, rupiah,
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
                {"name": "Lem Pelangi", "qty": "200", "unit": "kg", "price": "31000", "colly": 40},
                {"name": "Kertas Duplex 60x90", "qty": "1500", "unit": "sheet", "price": "2500", "colly": None},
                {"name": "Benang", "qty": "2.5", "unit": "roll", "price": None, "colly": None},
            ],
        })

    def test_copied_bot_message_with_help_and_optional_fields_empty(self):
        text = HELP + "\n\n" + TEMPLATE.replace("Supplier:", "Supplier:  Toko  Kertas ") + "Kardus | 10 pcs | - | 2 koli"
        snapshot = parse_form(text)
        self.assertEqual(snapshot["supplier"], "Toko Kertas")
        self.assertIsNone(snapshot["document_number"])
        self.assertIsNone(snapshot["document_date"])
        self.assertEqual(snapshot["items"], [
            {"name": "Kardus", "qty": "10", "unit": "pcs", "price": None, "colly": 2}])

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

    def test_number_formatting(self):
        self.assertEqual(rupiah(6200000), "Rp6.200.000")
        self.assertEqual(quantity_text("1500", "sheet"), "1.500 lembar")
        self.assertEqual(quantity_text("2.5", "roll"), "2,5 roll")
        self.assertEqual(line_total({"qty": "2.5", "price": "1001"}), 2503)  # 2502.5 rounds up
        self.assertIsNone(line_total({"qty": "1", "price": None}))


if __name__ == "__main__":
    unittest.main()
