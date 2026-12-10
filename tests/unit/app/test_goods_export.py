from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
import unittest

from test_xlsx import NS, cells
import io
from uuid import UUID
import xml.etree.ElementTree as ET
import zipfile

from core.app.customer_registration import Actor
from core.app.goods_export import INVALID, ONLY_DECIDERS, Document, GoodsExport, command, command_month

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

    def orders_ready(self):
        return "orders" in self.s

    def export_orders(self, start, end, limit):
        self.s["asked_orders"].append((start, end))
        lines = self.s["orders"]
        return lines if start is None else [x for x in lines if start <= x["day"] < end]

    def last_prices(self):
        return [("SH EF 700x565 K125/M125/M125", "sheet", Decimal(1900), date(2026, 12, 5), "PT. A")]

    def order_prices(self):
        return [("SH EF 700x565 K125/M125/M125", "PT. A", Decimal(1898), date(2026, 12, 1)),
                ("SH EF 700x565 K125/M125/M125", "PT. A", Decimal(1800), date(2026, 10, 1))]


def po(order, number, day, category, width, length, qty, price, received=0, dp=None, cancelled=False, closed=False):
    return {"order_id": UUID(int=order), "day": day, "supplier_name": "PT. A", "document_number": None,
            "dp_requested": None if dp is None else Decimal(dp), "line_number": number, "category": category,
            "width": width, "length": length, "grammage": "K125/M125/M125",
            "material_name": f"SH {category} {width}x{length} K125/M125/M125", "quantity": Decimal(qty),
            "unit_price": None if price is None else Decimal(price), "received": Decimal(received),
            "cancelled": cancelled, "closed": closed}


def formulas(data, sheet):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        root = ET.fromstring(archive.read(f"xl/worksheets/sheet{sheet}.xml"))
    return {cell.get("r"): cell.find("m:f", NS).text for cell in root.iter(f"{{{NS['m']}}}c")
            if cell.find("m:f", NS) is not None}


class GoodsExportTests(unittest.TestCase):
    def setUp(self):
        self.store = {"asked": [], "lines": [], "asked_orders": []}

        @contextmanager
        def transactions():
            yield FakeTx(self.store)

        self.app = GoodsExport(transactions, today=lambda: TODAY)

    def test_commands(self):
        self.assertEqual(command("ekspor", TODAY), ("all", date(2026, 12, 1), date(2027, 1, 1)))
        self.assertEqual(command(" Ekspor  2/2024 ", TODAY), ("all", date(2024, 2, 1), date(2024, 3, 1)))
        self.assertEqual(command("ekspor 11-2026", TODAY), ("all", date(2026, 11, 1), date(2026, 12, 1)))
        self.assertEqual(command("ekspor Barang  Masuk 11-2026", TODAY)[0:2], ("receipts", date(2026, 11, 1)))
        self.assertEqual(command("ekspor po", TODAY)[0], "orders")
        self.assertEqual(command("ekspor stok", TODAY)[0], "stock")
        self.assertEqual(command("ekspor harga", TODAY)[0], "prices")
        for text in ("ekspor 13-2026", "ekspor november", "ekspor 11-1999", "ekspor stok 11-2026", "ekspor pelanggan"):
            self.assertEqual(command_month(text, TODAY), "invalid", text)
        for text in ("stok", "eksport", "ekspor:", None, "harga"):
            self.assertIsNone(command_month(text, TODAY), text)
        self.assertIsNone(self.app.handle(OWNER, "stok"))

    def test_file_has_lines_cancelled_marked_and_stock(self):
        self.store["lines"] = [line("r1", "SH EF 600x1000", "6022", "sheet", "1829", colly=6, per=Decimal(1000)),
                               line("r1", "Lem", "2.5", "kg"),
                               line("r2", "Lem", "10", "kg", "31000", cancelled=True, number=None)]
        (document,) = self.app.handle(OWNER, "ekspor")  # no PO tables: receipts and stock only
        self.assertIsInstance(document, Document)
        self.assertEqual((document.chat_id, document.filename), (42, "aios-rekap-2026-12.xlsx"))
        self.assertEqual(document.caption, "Barang masuk Desember 2026: 1 surat jalan, Rp11.014.238 "
                                           "(tanpa yang dibatalkan). Stok saat ini: 1 bahan.")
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
        self.assertEqual(document.caption, "Belum ada barang masuk di November 2026. Stok saat ini: 1 bahan.")
        self.assertEqual(document.filename, "aios-rekap-2026-11.xlsx")
        (document,) = self.app.handle(ADMIN, "ekspor barang masuk 11-2026")
        self.assertEqual(document.filename, "aios-barang-masuk-2026-11.xlsx")
        self.assertEqual(cells(document.data)["A1"][0], "Tanggal SJ")
        (document,) = self.app.handle(ADMIN, "ekspor stok")
        self.assertEqual((document.filename, cells(document.data)["A2"][0]), ("aios-stok-2026-12-09.xlsx", "Lem"))
        (document,) = self.app.handle(ADMIN, "ekspor po")
        self.assertEqual((document.filename, document.caption), ("aios-po-2026-12.xlsx", "Belum ada PO di Desember 2026."))

    def test_one_workbook_with_formulas_like_the_owner_file(self):
        self.store["orders"] = [
            po(1, 1, date(2026, 10, 30), "EF", 700, 565, 6000, 1898, dp=5694000, closed=True),
            po(2, 1, date(2026, 12, 1), "EF", 565, 700, 6000, 1950, received=2000, dp=6000000),
            po(2, 2, date(2026, 12, 1), "SF", 900, 900, 1000, None),
            po(3, 1, date(2026, 12, 2), "EF", 700, 565, 3000, 2000, cancelled=True)]
        (document,) = self.app.handle(OWNER, "ekspor")
        self.assertEqual(document.caption, "PO Desember 2026: 1 PO, Rp11.700.000. Belum ada barang masuk di "
                                           "Desember 2026. Stok saat ini: 1 bahan. Angka yang berumus ikut "
                                           "berubah bila Anda mengubah angka di Excel.")
        with zipfile.ZipFile(io.BytesIO(document.data)) as archive:
            book = ET.fromstring(archive.read("xl/workbook.xml"))
        self.assertEqual([sheet.get("name") for sheet in book.iter(f"{{{NS['m']}}}sheet")],
                         ["Rekap", "PO", "EF", "SF", "Dokumen DP", "Barang masuk", "Stok", "Riwayat PO",
                          "Rekap bulan"])
        rekap, order = cells(document.data, 1), cells(document.data, 2)
        # Rekap: one size whichever way it was written; the cancelled PO is left out.
        self.assertEqual([rekap[f"{c}2"][0] for c in "ABCDEFG"], ["EF", "565x700", "K125/M125/M125", "6000",
                                                                  "2000", "4000", "11700000"])
        self.assertEqual(formulas(document.data, 1)["D2"],
                         'SUMIFS(PO!$J:$J,PO!$F:$F,A2,PO!$G:$G,B2,PO!$H:$H,C2,PO!$O:$O,"<>Dibatalkan")')
        self.assertEqual([rekap[f"{c}4"][0] for c in "ADG"], ["Total", "7000", "11700000"])
        self.assertEqual(formulas(document.data, 1)["D4"], "SUM(D2:D3)")
        self.assertEqual([order[f"{c}2"][0] for c in "AEFGJKLMNO"],
                         ["2026-12", "00000000", "EF", "565x700", "6000", "1950", "11700000", "2000", "4000",
                          "Sebagian (sisa 4.000 lembar)"])
        self.assertEqual(formulas(document.data, 2)["L2"], 'IF(K2="","",J2*K2)')
        self.assertEqual(order["O4"][0], "Dibatalkan")
        self.assertEqual(order["N4"][0], "0")
        self.assertEqual((order.get("K3"), order["L3"][0]), (None, None))  # no price: empty value
        dp = cells(document.data, 5)
        self.assertEqual([dp[f"{c}2"][0] for c in "EFGH"], ["11700000", "6000000", "5850000", "150000"])
        self.assertEqual(formulas(document.data, 5)["H2"], 'IF(F2="","",F2-G2)')
        months = cells(document.data, 9)
        self.assertEqual([months[f"{c}2"][0] for c in "ABCEF"], ["2026-10", "1", "6000", "11388000", "5694000"])
        self.assertEqual([months[f"{c}3"][0] for c in "ABCDEF"],
                         ["2026-12", "1", "6000", "1000", "11700000", "6000000"])
        self.assertIn("'Riwayat PO'!$F:$F,\"EF\"", formulas(document.data, 9)["C2"])
        self.assertEqual(cells(document.data, 8)["O2"][0], "Diterima (lama)")
        with zipfile.ZipFile(io.BytesIO(document.data)) as archive:
            self.assertIn(b'fullCalcOnLoad="1"', archive.read("xl/workbook.xml"))
        (prices,) = self.app.handle(OWNER, "ekspor harga")
        rows = cells(prices.data)
        self.assertEqual([rows[f"{c}2"][0] for c in "CDF"], ["PT. A", "1898", "PO"])  # newest PO price once
        self.assertEqual([rows[f"{c}3"][0] for c in "BDF"], ["lembar", "1900", "Surat jalan"])
        self.assertNotIn("A4", rows)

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
