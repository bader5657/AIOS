import unittest

from core.app.goods_receipt_form import input_kind, is_photo_request, parse_form
from core.app.goods_receipt_photo import READING_SCHEMA, TooManyItems, form_from_reading


def reading(**changes):
    value = {
        "readable": True, "problem": None, "supplier": "PT. Universal Jasa Kemas",
        "document_number": "SJ - 26093454", "document_date": "2026-09-19",
        "items": [
            {"name": "SH EF\n700 X 565\nK125/M125/M125", "quantity": 6072, "unit": "lembar",
             "full_colly": 121, "qty_per_colly": 50},
            {"name": "Lem", "quantity": 2.5, "unit": "kg", "full_colly": None, "qty_per_colly": None},
            {"name": "Box", "quantity": 100, "unit": "pcs", "full_colly": 4, "qty_per_colly": None},
        ],
    }
    value.update(changes)
    return value


class GoodsReceiptPhotoTests(unittest.TestCase):
    def test_reading_becomes_a_form_that_the_normal_parser_accepts(self):
        form, problem = form_from_reading(reading())
        self.assertIsNone(problem)
        self.assertIn("Supplier: PT. Universal Jasa Kemas\n", form)
        self.assertIn("Tanggal: 19-09-2026\n", form)
        snapshot = parse_form(form)
        self.assertEqual(snapshot["document_number"], "SJ - 26093454")
        self.assertEqual(snapshot["items"], [
            {"name": "SH EF 700x565 K125/M125/M125", "qty": "6072", "unit": "sheet",
             "price": None, "colly": 121, "per_colly": "50"},
            {"name": "Lem", "qty": "2.5", "unit": "kg", "price": None, "colly": None, "per_colly": None},
            {"name": "Box", "qty": "100", "unit": "pcs", "price": None, "colly": 4, "per_colly": "25"},
        ])

    def test_form_separators_in_read_text_cannot_inject_fields(self):
        form, _ = form_from_reading(reading(
            supplier="A\nTanggal: 01-01-2000", document_number="X; Y",
            items=[{"name": "Lem; 999 kg|Supplier: B", "quantity": 1, "unit": "kg",
                    "full_colly": None, "qty_per_colly": None}]))
        snapshot = parse_form(form)
        self.assertEqual(snapshot["supplier"], "A Tanggal 01-01-2000")
        self.assertEqual(snapshot["document_date"], "2026-09-19")
        self.assertEqual([(i["name"], i["qty"]) for i in snapshot["items"]], [("Lem 999 kg Supplier B", "1")])

    def test_unclear_reading_keeps_items_with_a_warning(self):
        form, problem = form_from_reading(reading(readable=False, problem="Tanggal tidak terbaca."))
        self.assertEqual(problem, "Tanggal tidak terbaca.")
        self.assertIn("Barang:\n", form)
        _, problem = form_from_reading(reading(readable=False))
        self.assertEqual(problem, "Sebagian isi foto kurang jelas.")

    def test_unusable_readings_are_refused(self):
        bad_items = (
            [],
            [{"name": "", "quantity": 1, "unit": "kg", "full_colly": None, "qty_per_colly": None}],
            [{"name": "A", "quantity": 0, "unit": "kg", "full_colly": None, "qty_per_colly": None}],
            [{"name": "A", "quantity": True, "unit": "kg", "full_colly": None, "qty_per_colly": None}],
            [{"name": "A", "quantity": 1, "unit": "ton", "full_colly": None, "qty_per_colly": None}],
        )
        for items in bad_items:
            with self.subTest(items=items), self.assertRaises(ValueError):
                form_from_reading(reading(items=items))
        for value in (None, [], {"items": "x"}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                form_from_reading(value)

    def test_missing_header_fields_stay_blank_for_the_owner(self):
        form, _ = form_from_reading(reading(document_number=None, document_date="19 Sep"))
        self.assertIn("No. Surat Jalan: \nTanggal: \n", form)
        self.assertIsNone(parse_form(form)["document_date"])

    def test_fractions_survive_the_form_round_trip(self):
        items = [{"name": f"A{n}", "quantity": q, "unit": u, "full_colly": c, "qty_per_colly": p}
                 for n, (q, u, c, p) in enumerate((
                     (0.125, "kg", None, None), (2.5, "kg", None, None), (1.234, "roll", None, None),
                     (12.5, "kg", 2, 6.125), (1234.5, "kg", None, None), (0.000001, "kg", None, None)))]
        parsed = parse_form(form_from_reading(reading(items=items))[0])["items"]
        self.assertEqual([i["qty"] for i in parsed], ["0.125", "2.5", "1.234", "12.5", "1234.5", "0.000001"])
        self.assertEqual(parsed[3]["per_colly"], "6.125")

    def test_unit_casing_is_normalized(self):
        items = [{"name": "A", "quantity": 3, "unit": " Lembar ", "full_colly": None, "qty_per_colly": None}]
        self.assertEqual(parse_form(form_from_reading(reading(items=items))[0])["items"][0]["unit"], "sheet")

    def test_more_than_twenty_items_is_refused_not_truncated(self):
        items = [{"name": f"A{n}", "quantity": 1, "unit": "kg", "full_colly": None, "qty_per_colly": None}
                 for n in range(21)]
        with self.assertRaises(TooManyItems) as caught:
            form_from_reading(reading(items=items))
        self.assertEqual(caught.exception.count, 21)
        self.assertEqual(len(parse_form(form_from_reading(reading(items=items[:20]))[0])["items"]), 20)

    def test_schema_is_closed(self):
        self.assertFalse(READING_SCHEMA["additionalProperties"])
        self.assertFalse(READING_SCHEMA["properties"]["items"]["items"]["additionalProperties"])

    def test_triggers(self):
        self.assertEqual(input_kind("Barang Masuk"), "start")
        self.assertTrue(is_photo_request(" barang masuk "))
        self.assertTrue(is_photo_request("catat barang masuk"))
        for caption in (None, "", "foto", "barang masuk kemarin"):
            self.assertFalse(is_photo_request(caption))


if __name__ == "__main__":
    unittest.main()
