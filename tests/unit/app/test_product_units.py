from decimal import Decimal
import unittest

from core.app.product_units import (
    UnitError, parse_amount, per_piece, pieces_text, split_price_unit, units_text,
)


class ProductUnitsTests(unittest.TestCase):
    def test_amounts_in_pieces_kodi_and_ikat(self):
        self.assertEqual(parse_amount("800"), (800, "pcs", 1, Decimal(800)))
        self.assertEqual(parse_amount("2.000 lbr"), (2000, "lembar", 1, Decimal(2000)))
        self.assertEqual(parse_amount("120 box"), (120, "box", 1, Decimal(120)))
        self.assertEqual(parse_amount("120 dus"), (120, "box", 1, Decimal(120)))
        self.assertEqual(parse_amount("40 kodi"), (800, "kodi", 20, Decimal(40)))
        self.assertEqual(parse_amount("50 kd"), (1000, "kodi", 20, Decimal(50)))
        self.assertEqual(parse_amount("16 coli", 50), (800, "ikat", 50, Decimal(16)))
        self.assertEqual(parse_amount("16 Ikat isi 40 lbr", 50), (640, "ikat", 40, Decimal(16)))
        self.assertEqual(parse_amount("2,5 kodi"), (50, "kodi", 20, Decimal("2.5")))
        self.assertEqual(parse_amount("0", zero=True)[0], 0)

    def test_amounts_that_cannot_be_read(self):
        for raw, bundle, hint in (("16 ikat", None, "isi ikat"), ("1,5", None, "pcs bulat"), ("0", None, "pcs bulat"),
                                  ("40 kg", None, "40 kodi"), ("40 kodi isi 50", None, "hanya untuk ikat"),
                                  ("2 ikat isi 0", None, "tidak masuk akal"), ("dua", None, "tulis mis.")):
            with self.subTest(raw=raw):
                with self.assertRaisesRegex(UnitError, hint):
                    parse_amount(raw, bundle)

    def test_texts_and_prices(self):
        self.assertEqual(units_text(Decimal(40), "kodi", 20), "40 kodi")
        self.assertEqual(units_text(Decimal("2.5"), "kodi", 20), "2,5 kodi")
        self.assertEqual(units_text(Decimal(16), "ikat", 50), "16 ikat isi 50")
        self.assertEqual(pieces_text(800, 50, kodi=True), "800 pcs (40 kodi · 16 ikat)")
        self.assertEqual(pieces_text(800), "800 pcs")
        self.assertEqual(pieces_text(810, 50, kodi=True), "810 pcs")
        self.assertEqual(split_price_unit("30.000 per kodi"), ("30.000", "kodi"))
        self.assertEqual(split_price_unit("75.000/coli"), ("75.000", "ikat"))
        self.assertEqual(split_price_unit("2.500"), ("2.500", "pcs"))
        with self.assertRaises(UnitError):
            split_price_unit("2.500 per kg")
        self.assertEqual(per_piece(30000, "kodi", None), Decimal(1500))
        self.assertEqual(per_piece(75000, "ikat", 50), Decimal(1500))
        self.assertIsNone(per_piece(75000, "ikat", None))
        self.assertEqual(per_piece(2500, None, None), Decimal(2500))


if __name__ == "__main__":
    unittest.main()
