from contextlib import contextmanager
from datetime import date
from decimal import Decimal
import unittest

from core.app.customer_registration import Actor
from core.app.purchase_report import (
    INVALID, MESSAGE_BUDGET, ONLY_DECIDERS, PurchaseReport, command_month, material_key, report,
)

OWNER = Actor(42, 42, "private", False)
ADMIN = Actor(8, 8, "private", False)
KARYAWAN = Actor(7, 7, "private", False)
TODAY = date(2026, 12, 9)
DECEMBER = date(2026, 12, 1)


def item(receipt, supplier, name, qty, unit="sheet", price=None):
    qty = Decimal(qty)
    price = None if price is None else Decimal(price)
    return (receipt, supplier, name, unit, qty, price, None if price is None else qty * price)


LINES = [item("r1", "PT. UNIVERSAL", "SH EF 920x510", "3000", price="1829"),
         item("r1", "PT. UNIVERSAL", "Lem", "2.5", "kg"),
         item("r2", "PT. UNIVERSAL", "SH EF 510x920", "1000", price="1879"),
         item("r3", "CV. Box", "SH SF 600x1000", "500", price="1500")]


class FakeTx:
    def __init__(self, store):
        self.s = store

    def owner(self):
        return (42, True)

    def active_member(self, user_id):
        return {7: ("karyawan", "Budi"), 8: ("admin", "Ani")}.get(user_id)

    def purchase_lines(self, start, end):
        self.s["asked"].append((start, end))
        return self.s["lines"]

    def purchase_total(self, start, end):
        self.s["asked"].append((start, end))
        return self.s["before"]


class PurchaseReportTests(unittest.TestCase):
    def setUp(self):
        self.store = {"asked": [], "lines": [], "before": Decimal(0)}

        @contextmanager
        def transactions():
            yield FakeTx(self.store)

        self.app = PurchaseReport(transactions, today=lambda: TODAY)

    def test_commands(self):
        self.assertEqual(command_month("Laporan  Pembelian", TODAY), (DECEMBER, date(2027, 1, 1)))
        self.assertEqual(command_month("laporan pembelian 1/2027", TODAY), (date(2027, 1, 1), date(2027, 2, 1)))
        for text in ("laporan pembelian november", "laporan pembelian 0-2026", "laporan pembeliannya"):
            self.assertEqual(command_month(text, TODAY), "invalid", text)
        for text in ("laporan", "stok", None, "pembelian"):
            self.assertIsNone(command_month(text, TODAY), text)
        self.assertIsNone(self.app.handle(OWNER, "stok"))

    def test_material_key_treats_reversed_sizes_as_one(self):
        self.assertEqual(material_key("SH EF 920x510", "sheet"), material_key("sh  ef 510×920", "sheet"))
        self.assertNotEqual(material_key("SH EF 920x510", "sheet"), material_key("SH EF 920x510 K150", "sheet"))
        self.assertNotEqual(material_key("Lem", "kg"), material_key("Lem", "pcs"))

    def test_report(self):
        self.assertEqual(report(DECEMBER, LINES, Decimal("6000000")), [
            "🧾 Laporan pembelian Desember 2026",
            "3 surat jalan dari 2 supplier, total Rp8.116.000 (naik 35% dari bulan lalu Rp6.000.000).",
            "⚠️ 1 barang tanpa harga, tidak ikut total (lihat di bawah).",
            "\n🏭 Per supplier",
            "- PT. UNIVERSAL: 2 surat jalan, Rp7.366.000",
            "- CV. Box: 1 surat jalan, Rp750.000",
            "\n📦 Per bahan",
            "- SH EF 920x510: 4.000 lembar, Rp7.366.000, rata-rata Rp1.842/lembar (Rp1.829–Rp1.879) "
            "(termasuk ditulis SH EF 510x920)",
            "- SH SF 600x1000: 500 lembar, Rp750.000, rata-rata Rp1.500/lembar",
            "- Lem: 2,5 kg, harga belum ada",
            "\n⚠️ Tanpa harga (bila perlu: koreksi barang masuk, lalu catat ulang dengan harga)",
            "- Lem: 2,5 kg dari PT. UNIVERSAL",
        ])
        self.assertEqual(report(DECEMBER, LINES[3:], Decimal("750000"))[1],
                         "1 surat jalan dari 1 supplier, total Rp750.000 (sama dengan bulan lalu).")
        self.assertEqual(report(DECEMBER, [], Decimal(5)), ["🧾 Laporan pembelian Desember 2026",
                                                            "Belum ada barang masuk yang tercatat. Bulan lalu Rp5."])

    def test_handle_asks_month_and_previous_month(self):
        self.store["lines"] = LINES
        replies = self.app.handle(ADMIN, "laporan pembelian 1-2026")
        self.assertEqual(replies[0].chat_id, 8)
        self.assertTrue(replies[0].text.startswith("🧾 Laporan pembelian Januari 2026\n3 surat jalan"))
        self.assertEqual(self.store["asked"], [(date(2026, 1, 1), date(2026, 2, 1)),
                                               (date(2025, 12, 1), date(2026, 1, 1))])

    def test_long_report_is_split(self):
        self.store["lines"] = [item(f"r{n}", f"Supplier {n}", f"Bahan {n} " + "x" * 60, "1", price="10")
                               for n in range(200)]
        replies = self.app.handle(OWNER, "laporan pembelian")
        self.assertGreater(len(replies), 2)
        self.assertTrue(all(len(r.text) <= MESSAGE_BUDGET for r in replies))
        self.assertEqual(sum(r.text.count("Bahan ") for r in replies), 200)

    def test_access_and_invalid(self):
        self.assertEqual(self.app.handle(KARYAWAN, "laporan pembelian")[0].text, ONLY_DECIDERS)
        self.assertEqual(self.app.handle(OWNER, "laporan pembelian 13-2026")[0].text, INVALID)
        for actor in (Actor(43, 43, "private", False), Actor(42, -100, "group", False)):
            self.assertEqual(self.app.handle(actor, "laporan pembelian")[0].text, "Akses ditolak.")
        self.assertEqual(self.store["asked"], [])


if __name__ == "__main__":
    unittest.main()
