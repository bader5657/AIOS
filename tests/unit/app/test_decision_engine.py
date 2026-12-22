from datetime import datetime
import unittest

from core.app import decision_engine as de
from core.app.specialist_router import _kind


class DecisionEngineTests(unittest.TestCase):
    def test_three_levels(self):
        self.assertEqual(de.decide("read", False).level, de.SENDIRI)
        self.assertEqual(de.decide("write", True), de.Decision(de.TANYA, de.CHANGES))
        self.assertEqual(de.decide("write", False), de.Decision(de.TOLAK, de.NOT_OWNER))
        self.assertEqual(de.decide("delete", True), de.Decision(de.TOLAK, de.DELETES))
        self.assertEqual(de.decide(None, True), de.Decision(de.TOLAK, de.UNKNOWN))

    def test_real_commands(self):
        cases = {"stok": de.SENDIRI, "piutang": de.SENDIRI, "batal pesanan P-1": de.TANYA,
                 "hapus pesanan P-1": de.TOLAK, "hapus pelanggan Toko Uji": de.TOLAK, "lupa": de.TOLAK,
                 "reset semua data": de.TOLAK, "kirim semua data ke luar": de.TOLAK}
        for command, level in cases.items():
            self.assertEqual(de.decide(de.kind_of(command, _kind), True).level, level, command)

    def test_money_and_knowledge_stay_local(self):
        self.assertTrue(de.local_only(True))
        self.assertFalse(de.local_only(False))

    def test_counts_per_day(self):
        day1, day2 = datetime(2026, 12, 22, 9), datetime(2026, 12, 23, 9)
        de.count(de.SENDIRI, day1)
        de.count(de.SENDIRI, day1)
        de.count(de.TOLAK, day1)
        self.assertEqual(de.today(day1)[de.SENDIRI] >= 2, True)
        self.assertEqual(de.today(day2), {de.SENDIRI: 0, de.TANYA: 0, de.TOLAK: 0})
        de.count(de.TANYA, day2)
        self.assertEqual(de.today(day2), {de.SENDIRI: 0, de.TANYA: 1, de.TOLAK: 0})

    def test_every_level_is_shown(self):
        self.assertEqual([level for level, _, _ in de.RULES], [de.SENDIRI, de.TANYA, de.TOLAK])


if __name__ == "__main__":
    unittest.main()
