from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
import unittest

from test_xlsx import cells

from core.app.customer_registration import Actor
from core.app.goods_export import INVALID, ONLY_DECIDERS, Document, GoodsExport, command_month

OWNER = Actor(42, 42, "private", False)
ADMIN = Actor(8, 8, "private", False)
KARYAWAN = Actor(7, 7, "private", False)
TODAY = date(2026, 12, 9)


def line(receipt, name, qty, unit, price=None, cancelled=False, number="SJ-1", colly=0, per=None):
    total = None if price is None else Decimal(qty) * Decimal(price)
    return (receipt, date(2026, 12, 5), datetime(2026, 12, 5, 7, 11, tzinfo=timezone.utc), "PT. A", number, name,
            Decimal(qty), unit, colly, per, None if price is None else Decimal(price), total, cancelled)


class FakeTx:
    def __init__(self, store):
        self.s = store

    def owner(self):
        return (42, True)

    def active_member(self, user_id):
        return {7: ("karyawan", "Budi"), 8: ("admin", "Ani")}.get(user_id)

    def export_lines(self, start, end, limit):
        self.s["asked"].append((start, end, limit))
        return self.s["lines"][:limit]

    def stock(self):
        return [("Lem", Decimal("2.5"), "kg")]


class GoodsExportTests(unittest.TestCase):
    def setUp(self):
        self.store = {"asked": [], "lines": []}

        @contextmanager
        def transactions():
            yield FakeTx(self.store)

        self.app = GoodsExport(transactions, today=lambda: TODAY)

    def test_commands(self):
        self.assertEqual(command_month("ekspor", TODAY), (date(2026, 12, 1), date(2027, 1, 1)))
        self.assertEqual(command_month(" Ekspor  2/2024 ", TODAY), (date(2024, 2, 1), date(2024, 3, 1)))
        self.assertEqual(command_month("ekspor 11-2026", TODAY), (date(2026, 11, 1), date(2026, 12, 1)))
        for text in ("ekspor 13-2026", "ekspor november", "ekspor 11-1999"):
            self.assertEqual(command_month(text, TODAY), "invalid", text)
        for text in ("stok", "eksport", "ekspor:", None, "harga"):
            self.assertIsNone(command_month(text, TODAY), text)
        self.assertIsNone(self.app.handle(OWNER, "stok"))

    def test_file_has_lines_cancelled_marked_and_stock(self):
        self.store["lines"] = [line("r1", "SH EF 600x1000", "6022", "sheet", "1829", colly=6, per=Decimal(1000)),
                               line("r1", "Lem", "2.5", "kg"),
                               line("r2", "Lem", "10", "kg", "31000", cancelled=True, number=None)]
        (document,) = self.app.handle(OWNER, "ekspor")
        self.assertIsInstance(document, Document)
        self.assertEqual((document.chat_id, document.filename), (42, "aios-barang-masuk-2026-12.xlsx"))
        self.assertEqual(document.caption, "Barang masuk Desember 2026: 1 surat jalan, total Rp11.014.238 "
                                           "(tanpa yang dibatalkan). Lembar Stok: stok saat ini.")
        self.assertEqual(self.store["asked"], [(date(2026, 12, 1), date(2027, 1, 1), 20001)])
        sheet = {key: value for key, (value, _) in cells(document.data).items()}
        self.assertEqual([sheet[f"{c}2"] for c in "ABCDEFGHIJKL"],
                         ["46361", "46361", "14:11", "PT. A", "SJ-1", "SH EF 600x1000", "6022", "lembar", "6",
                          "1000", "1829", "11014238"])
        self.assertNotIn("M2", sheet)
        self.assertNotIn("K3", sheet)  # no price
        self.assertEqual((sheet.get("E4"), sheet["M4"]), (None, "dibatalkan"))
        self.assertEqual(sheet["M1"], "Status")
        self.assertEqual({k: v for k, (v, _) in cells(document.data, 2).items()},
                         {"A1": "Bahan", "B1": "Stok", "C1": "Satuan", "A2": "Lem", "B2": "2.5", "C2": "kg"})

    def test_empty_month_and_other_month(self):
        (document,) = self.app.handle(ADMIN, "ekspor 11-2026")
        self.assertEqual(document.chat_id, 8)
        self.assertEqual(document.caption, "Belum ada barang masuk di November 2026. Lembar Stok: stok saat ini.")
        self.assertEqual(document.filename, "aios-barang-masuk-2026-11.xlsx")

    def test_too_many_lines(self):
        self.store["lines"] = [line("r", "Lem", "1", "kg")] * 20001
        (reply,) = self.app.handle(OWNER, "ekspor")
        self.assertEqual(reply.text, "Terlalu banyak baris (lebih dari 20.000) untuk satu file.")

    def test_access_and_invalid(self):
        self.assertEqual(self.app.handle(KARYAWAN, "ekspor")[0].text, ONLY_DECIDERS)
        self.assertEqual(self.app.handle(OWNER, "ekspor 13-2026")[0].text, INVALID)
        for actor in (Actor(43, 43, "private", False), Actor(42, -100, "group", False)):
            self.assertEqual(self.app.handle(actor, "ekspor")[0].text, "Akses ditolak.")
        self.assertEqual(self.store["asked"], [])


if __name__ == "__main__":
    unittest.main()
