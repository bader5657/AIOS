from contextlib import contextmanager
from datetime import date
from decimal import Decimal
import unittest

from core.app.customer_registration import Actor
from core.app.price_history import ONLY_DECIDERS, PriceHistory, command_kind, find

OWNER = Actor(42, 42, "private", False)
ADMIN = Actor(8, 8, "private", False)
KARYAWAN = Actor(7, 7, "private", False)
MATERIALS = [("m1", "Lem", "kg"), ("m2", "Lem", "pcs"), ("m3", "SH EF 600x1000", "sheet"),
             ("m4", "SH EF 600x1000 250gr", "sheet")]


class FakeTx:
    def __init__(self, store):
        self.s = store

    def owner(self):
        return (42, True)

    def active_member(self, user_id):
        return {7: ("karyawan", "Budi"), 8: ("admin", "Ani")}.get(user_id)

    def all_materials(self):
        return MATERIALS

    def price_history(self, material_id, limit):
        self.s["limits"].append(limit)
        return self.s["history"].get(material_id, [])[:limit]

    def last_prices(self):
        return self.s["last"]


def row(day, price, qty="100", supplier="PT. A", number="SJ-1"):
    return (date(2026, 12, day), supplier, number, Decimal(price), Decimal(qty))


class PriceHistoryTests(unittest.TestCase):
    def setUp(self):
        self.store = {"history": {}, "last": [], "limits": []}

        @contextmanager
        def transactions():
            yield FakeTx(self.store)

        self.app = PriceHistory(transactions)

    def text(self, actor, command):
        return [reply.text for reply in self.app.handle(actor, command)]

    def test_commands(self):
        self.assertEqual(command_kind(" Harga "), "")
        self.assertEqual(command_kind("harga  sh ef 600x1000"), "sh ef 600x1000")
        for text in ("stok", "hargai lem", "harga:", "Supplier: harga", None):
            self.assertIsNone(command_kind(text), text)
        self.assertIsNone(self.app.handle(OWNER, "stok"))

    def test_find(self):
        self.assertEqual(find(MATERIALS, "sh ef  600x1000"), [MATERIALS[2]])  # exact beats partial
        self.assertEqual(find(MATERIALS, "250GR"), [MATERIALS[3]])
        self.assertEqual(find(MATERIALS, "600x"), MATERIALS[2:])
        self.assertEqual(find(MATERIALS, "lem kg"), [MATERIALS[0]])
        self.assertEqual(find(MATERIALS, "lem"), MATERIALS[:2])
        self.assertEqual(find(MATERIALS, "kardus"), [])

    def test_history_newest_first_with_changes(self):
        self.store["history"]["m3"] = [row(9, "1879", "3000", number=None), row(5, "1829", "6022"),
                                       row(2, "1829"), row(1, "2000", supplier="CV. B")]
        (reply,) = self.text(OWNER, "harga sh ef 600x1000")
        self.assertEqual(reply, "Riwayat harga SH EF 600x1000 (per lembar), terbaru di atas:\n"
                                "- 09-12-2026 · PT. A · tanpa no.: Rp1.879 (naik 3%), 3.000 lembar\n"
                                "- 05-12-2026 · PT. A · SJ-1: Rp1.829 (sama), 6.022 lembar\n"
                                "- 02-12-2026 · PT. A · SJ-1: Rp1.829 (turun 9%), 100 lembar\n"
                                "- 01-12-2026 · CV. B · SJ-1: Rp2.000, 100 lembar\n"
                                "Terendah Rp1.829, tertinggi Rp2.000 dari 4 surat jalan.")
        self.assertEqual(self.store["limits"], [21])

    def test_long_history_shows_the_newest_twenty(self):
        self.store["history"]["m3"] = [row(1 + n % 28, str(2000 - 10 * n)) for n in range(21)]
        (reply,) = self.text(ADMIN, "harga SH EF 600x1000")
        lines = reply.split("\n")
        self.assertEqual(len(lines), 22)
        self.assertIn("Rp1.810 (naik 1%)", lines[20])  # compared with the 21st, which is not shown
        self.assertEqual(lines[-1], "Terendah Rp1.810, tertinggi Rp2.000 dari 20 surat jalan terakhir.")

    def test_several_matches_unknown_and_empty(self):
        (reply,) = self.text(OWNER, "harga 600x")
        self.assertEqual(reply, "Ada 2 bahan dengan nama \"600x\":\n- SH EF 600x1000 (lembar)\n"
                                "- SH EF 600x1000 250gr (lembar)\nTulis nama lengkapnya: harga <nama bahan>.")
        self.assertIn("tidak ditemukan", self.text(OWNER, "harga kardus")[0])
        self.assertEqual(self.text(OWNER, "harga lem"), ["Belum ada harga tercatat untuk Lem (kg).",
                                                         "Belum ada harga tercatat untuk Lem (pcs)."])
        self.assertIn("terlalu panjang", self.text(OWNER, "harga " + "x" * 200)[0])

    def test_every_unit_of_one_name_is_shown(self):
        MATERIALS.append(("m5", "Lem", "pack"))
        self.addCleanup(MATERIALS.pop)
        self.assertEqual(len(self.text(OWNER, "harga lem")), 3)

    def test_overview(self):
        self.assertIn("Belum ada harga", self.text(OWNER, "harga")[0])
        self.store["last"] = [("Lem", "kg", Decimal("31000"), date(2026, 12, 5), "Suplier Box")]
        self.assertEqual(self.text(OWNER, "harga"), [
            "Harga terakhir per bahan:\n- Lem: Rp31.000/kg (05-12-2026, Suplier Box)\n\n"
            "Riwayat satu bahan: harga <nama bahan>, misalnya \"harga SH EF 600x1000\"."])

    def test_access(self):
        self.assertEqual(self.text(KARYAWAN, "harga lem"), [ONLY_DECIDERS])
        for actor in (Actor(43, 43, "private", False), Actor(42, -100, "group", False)):
            self.assertEqual(self.text(actor, "harga"), ["Akses ditolak."])
        self.assertEqual(self.store["limits"], [])


if __name__ == "__main__":
    unittest.main()
