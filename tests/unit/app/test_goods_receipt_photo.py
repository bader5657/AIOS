import unittest

from core.app.goods_receipt_form import input_kind, is_photo_request, parse_form
from core.app.goods_receipt_photo import READING_SCHEMA, TooManyItems, form_from_reading


def item(name, quantity_text, packing_text=""):
    return {"name": name, "quantity_text": quantity_text, "packing_text": packing_text}


def reading(**changes):
    # SJ-26070256 as the local model read it, with the second packing note complete.
    value = {
        "supplier": "PT. UNIVERSAL JASA KEMAS", "document_number": "SJ-26070256",
        "date_text": "02 Jul 2026",
        "items": [
            item("SH EF 630 X 560 K150/M125/M125", "6,250 Lbr", "(125 coly @ 50 Lbr)"),
            item("SH EF 1200 X 1020\nK125/M125/M125", "3,138 Lbr", "(62 coly @ 50 Lbr)(1 coly @ 38 Lbr)"),
        ],
    }
    value.update(changes)
    return value


class GoodsReceiptPhotoTests(unittest.TestCase):
    def test_unclear_notes_become_a_reminder_to_check_the_paper(self):
        form, problem = form_from_reading(reading(unclear=["harga baris 2: 1829 atau 1839", "tanggal; | x", 7, ""]))
        self.assertEqual(problem, "Kurang jelas di foto: harga baris 2 1829 atau 1839; tanggal x. "
                                  "Cocokkan dengan kertasnya.")
        self.assertNotIn("1839", form)  # notes never reach the form
        _, problem = form_from_reading(reading(document_number="", unclear=["a"] * 9))
        self.assertTrue(problem.startswith("Tidak terbaca: nomor surat jalan. Isi sendiri bila perlu. "
                                           "Kurang jelas di foto: a; a; a; a; a."))
        for value in ([], None, "tanggal"):
            self.assertIsNone(form_from_reading(reading(unclear=value))[1])
        self.assertNotIn("unclear", READING_SCHEMA["required"])

    def test_copied_text_becomes_a_form_that_the_normal_parser_accepts(self):
        form, problem = form_from_reading(reading())
        self.assertIsNone(problem)
        self.assertIn("Supplier: PT. UNIVERSAL JASA KEMAS\n", form)
        self.assertIn("SH EF 1200 X 1020 K125/M125/M125; 3,138 lembar; ; 62 coli @ 50", form)
        snapshot = parse_form(form)
        self.assertEqual((snapshot["document_number"], snapshot["document_date"]), ("SJ-26070256", "2026-07-02"))
        self.assertEqual(snapshot["items"], [
            {"name": "SH EF 630x560 K150/M125/M125", "qty": "6250", "unit": "sheet",
             "price": None, "colly": 125, "per_colly": "50"},
            {"name": "SH EF 1200x1020 K125/M125/M125", "qty": "3138", "unit": "sheet",
             "price": None, "colly": 62, "per_colly": "50"},
        ])

    def test_missing_packing_note_still_missing_loose_colly(self):
        # The model dropped "(1 coly @ 38 Lbr)" on the real note; the total still fits.
        form, _ = form_from_reading(reading(items=[item("A", "3,138 Lbr", "(62 coly @ 50 Lbr)")]))
        self.assertEqual(parse_form(form)["items"][0]["colly"], 62)

    def test_units_and_decimal_amounts(self):
        items = [item("Lem", "2,5 Kg"), item("Box", "100 pcs", "(4 coli @ 25)"), item("Tali", "3 Rol."),
                 item("Plastik", "1.250 Lembar"), item("Isi", "12 bks")]
        parsed = parse_form(form_from_reading(reading(items=items))[0])["items"]
        self.assertEqual([(i["qty"], i["unit"]) for i in parsed],
                         [("2.5", "kg"), ("100", "pcs"), ("3", "roll"), ("1250", "sheet"), ("12", "pack")])
        self.assertEqual(parsed[1]["per_colly"], "25")

    def test_printed_dates_in_common_shapes(self):
        for text, expected in (("02 Jul 2026", "02-07-2026"), ("2 Agustus 2026", "02-08-2026"),
                               ("19-Sep-2026", "19-09-2026"), ("10/06/2026", "10-06-2026"),
                               ("2026-07-02", "02-07-2026"), ("5 Des. 2026", "05-12-2026")):
            with self.subTest(text=text):
                self.assertIn(f"Tanggal: {expected}\n", form_from_reading(reading(date_text=text))[0])

    def test_unreadable_header_fields_stay_blank_with_a_warning(self):
        form, problem = form_from_reading(reading(document_number="", date_text="31 Feb 2026"))
        self.assertIn("No. Surat Jalan: \nTanggal: \n", form)
        self.assertEqual(problem, "Tidak terbaca: nomor surat jalan, tanggal. Isi sendiri bila perlu.")
        self.assertIsNone(parse_form(form)["document_date"])
        # Supplier is required: the Owner sees the form and adds it before saving.
        form, problem = form_from_reading(reading(supplier=" "))
        self.assertIn("Supplier: \n", form)
        self.assertEqual(problem, "Tidak terbaca: supplier. Isi sendiri bila perlu.")

    def test_form_separators_in_read_text_cannot_inject_fields(self):
        form, _ = form_from_reading(reading(
            supplier="A\nTanggal: 01-01-2000", document_number="X; Y",
            items=[item("Lem; 999 kg|Supplier: B", "1 kg", "x; 9 coli")]))
        snapshot = parse_form(form)
        self.assertEqual(snapshot["supplier"], "A Tanggal 01-01-2000")
        self.assertEqual(snapshot["document_date"], "2026-07-02")
        self.assertEqual([(i["name"], i["qty"], i["colly"]) for i in snapshot["items"]],
                         [("Lem 999 kg Supplier B", "1", None)])

    def test_unusable_readings_are_refused(self):
        bad_items = ([], [item("", "1 kg")], [item("A", "1 ton")], [item("A", "Lbr")], [item("A", "banyak")],
                     ["A"])
        for items in bad_items:
            with self.subTest(items=items), self.assertRaises(ValueError):
                form_from_reading(reading(items=items))
        for value in (None, [], {"items": "x"}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                form_from_reading(value)

    def test_more_than_twenty_items_is_refused_not_truncated(self):
        items = [item(f"A{n}", "1 kg") for n in range(21)]
        with self.assertRaises(TooManyItems) as caught:
            form_from_reading(reading(items=items))
        self.assertEqual(caught.exception.count, 21)
        self.assertEqual(len(parse_form(form_from_reading(reading(items=items[:20]))[0])["items"]), 20)

    def test_schema_is_closed_and_asks_only_for_copied_text(self):
        self.assertFalse(READING_SCHEMA["additionalProperties"])
        row = READING_SCHEMA["properties"]["items"]["items"]
        self.assertFalse(row["additionalProperties"])
        self.assertEqual({p["type"] for p in row["properties"].values()}, {"string"})

    def test_triggers(self):
        self.assertEqual(input_kind("Barang Masuk"), "start")
        self.assertTrue(is_photo_request(" barang masuk "))
        self.assertTrue(is_photo_request("catat barang masuk"))
        for caption in (None, "", "foto", "barang masuk kemarin"):
            self.assertFalse(is_photo_request(caption))


if __name__ == "__main__":
    unittest.main()
