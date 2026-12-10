from contextlib import contextmanager
from datetime import date
from decimal import Decimal
import unittest

from core.app.customer_registration import Actor
from core.app.material_usage import INVALID, ONLY_DECIDERS, MaterialUsage, command_month, report

OWNER = Actor(42, 42, "private", False)
ADMIN = Actor(8, 8, "private", False)
KARYAWAN = Actor(7, 7, "private", False)
TODAY = date(2026, 12, 10)
ROWS = [("c1", "SH EF 700x545", "sheet", Decimal(-300)), ("c1", "Lem Pelangi", "kg", Decimal("-2.5")),
        ("c2", "SH EF 700x545", "sheet", Decimal(-200)), ("c2", "Tali", "roll", Decimal(4)),
        ("c3", None, None, None)]  # a count that changed nothing


class FakeTx:
    def __init__(self, store):
        self.s = store

    def owner(self):
        return (42, True)

    def active_member(self, user_id):
        return {7: ("karyawan", "Budi"), 8: ("admin", "Ani")}.get(user_id)

    def usage_lines(self, start, end):
        self.s["asked"].append((start, end))
        return self.s["rows"]


class MaterialUsageTests(unittest.TestCase):
    def setUp(self):
        self.store = {"asked": [], "rows": ROWS}

        @contextmanager
        def transactions():
            yield FakeTx(self.store)

        self.app = MaterialUsage(transactions, today=lambda: TODAY)

    def text(self, actor, command="pemakaian"):
        return "\n".join(reply.text for reply in self.app.handle(actor, command))

    def test_commands(self):
        self.assertEqual(command_month("Pemakaian", TODAY), (date(2026, 12, 1), date(2027, 1, 1)))
        self.assertEqual(command_month("pemakaian bahan 6-2026", TODAY), (date(2026, 6, 1), date(2026, 7, 1)))
        self.assertEqual(command_month("pemakaian 11/2026", TODAY), (date(2026, 11, 1), date(2026, 12, 1)))
        for text in ("pemakaian kemarin", "pemakaian 13-2026", "pemakaian 1-1999"):
            self.assertEqual(command_month(text, TODAY), "invalid")
        for text in ("stok", "sisa bahan", None, "laporan pemakaian"):
            self.assertIsNone(command_month(text, TODAY))

    def test_month_usage_per_material(self):
        text = self.text(ADMIN)
        self.assertEqual(text, "📉 Pemakaian bahan Desember 2026 (sampai 10-12-2026)\nDari 3 laporan sisa bahan.\n\n"
                               "- SH EF 700x545: 500 lembar\n- Lem Pelangi: 2,5 kg\n\n"
                               "⚠️ Lebih dari stok sistem (mohon dicek, tidak dihitung pemakaian):\n- Tali: 4 roll")
        self.assertEqual(self.store["asked"], [(date(2026, 12, 1), date(2027, 1, 1))])
        self.assertTrue(self.text(OWNER, "pemakaian 11-2026").startswith("📉 Pemakaian bahan November 2026\n"))

    def test_access_and_empty(self):
        self.assertEqual(self.text(KARYAWAN), ONLY_DECIDERS)
        self.assertEqual(self.text(OWNER, "pemakaian minggu ini"), INVALID)
        self.assertEqual(self.text(Actor(9, 9, "private", False)), "Akses ditolak.")
        self.assertEqual(self.app.handle(Actor(42, -5, "group", False), "pemakaian")[0].text, "Akses ditolak.")
        self.assertIsNone(self.app.handle(OWNER, "stok"))
        self.store["rows"] = []
        self.assertIn("Belum ada laporan sisa bahan", self.text(OWNER))
        self.assertIn("Tidak ada bahan yang berkurang", "\n".join(report(date(2026, 12, 1), ROWS[3:], TODAY)))
        self.assertIn("Dari 1 laporan sisa bahan.\nTidak ada bahan yang berkurang", "\n".join(report(date(2026, 12, 1), ROWS[4:], TODAY)))


if __name__ == "__main__":
    unittest.main()
