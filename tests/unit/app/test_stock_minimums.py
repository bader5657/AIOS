from contextlib import contextmanager
from decimal import Decimal
import unittest

from core.app.customer_registration import Actor
from core.app.goods_receipt import operator_reference
from core.app.stock_minimums import (
    HOW, INVALID, ONLY_DECIDERS, TEMPLATE, StockMinimums, command_kind, parse_setting,
)

OWNER = Actor(42, 42, "private", False)
ADMIN = Actor(8, 8, "private", False)
KARYAWAN = Actor(7, 7, "private", False)


class FakeTx:
    def __init__(self, store):
        self.s = store

    def owner(self):
        return self.s["owner"]

    def active_member(self, user_id):
        return self.s["members"].get(user_id)

    def active_materials(self):
        return sorted(((i, n, u, q) for i, (n, u, q, active) in self.s["materials"].items() if active),
                      key=lambda m: (m[1].lower(), m[2]))

    def minimums(self):
        return [(i, n, u, q, self.s["minimums"][i]) for i, n, u, q in self.active_materials()
                if i in self.s["minimums"]]

    def set_minimum(self, material_id, quantity, reference):
        self.s["minimums"][material_id] = quantity
        self.s["by"].append(reference)

    def clear_minimum(self, material_id):
        return self.s["minimums"].pop(material_id, None) is not None


class StockMinimumsTests(unittest.TestCase):
    def setUp(self):
        self.store = {"owner": (42, True), "by": [], "minimums": {},
                      "members": {7: ("karyawan", "Budi"), 8: ("admin", "Ani")},
                      "materials": {"m1": ("SH EF 600x1000", "sheet", Decimal("400"), True),
                                    "m2": ("Lem", "kg", Decimal("12.5"), True),
                                    "m3": ("Lem", "pcs", Decimal("3"), True),
                                    "m4": ("Lama", "kg", Decimal("1"), False)}}

        @contextmanager
        def transactions():
            yield FakeTx(self.store)

        self.app = StockMinimums(transactions)

    def text(self, actor, command):
        return [reply.text for reply in self.app.handle(actor, command)]

    def test_commands(self):
        self.assertEqual(command_kind(" Batas  Stok "), "list")
        self.assertEqual(command_kind("batas"), "list")
        self.assertEqual(command_kind("batas SH EF 600x1000: 500"), "set")
        self.assertEqual(command_kind("atur batas"), "how")
        for text in ("stok", "batasan: 1", "batas lem", "Sisa bahan:\nLem: 1", None, "Supplier: batas"):
            self.assertIsNone(command_kind(text), text)
        self.assertIsNone(self.app.handle(OWNER, "stok"))

    def test_parse_setting(self):
        materials = FakeTx(self.store).active_materials()
        self.assertEqual(parse_setting("batas  sh ef 600x1000 : 1.500", materials),
                         (materials[2], Decimal(1500)))
        self.assertEqual(parse_setting("batas Lem: 2,5 kg", materials), (materials[0], Decimal("2.5")))
        self.assertEqual(parse_setting("batas Lem: 0 pcs", materials), (materials[1], Decimal(0)))
        with self.assertRaisesRegex(LookupError, "beberapa satuan"):
            parse_setting("batas Lem: 5", materials)
        for name in ("Tidak Ada", "Lama"):
            with self.assertRaisesRegex(LookupError, "tidak ada di stok"):
                parse_setting(f"batas {name}: 5", materials)
        for bad in ("batas : 5", "batas Lem:", "batas SH EF 600x1000: 2,5", "batas Lem: 5 meter",
                    "batas Lem: banyak kg", "batas Lem: -1 kg", "batas " + "x" * 300 + ": 1"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse_setting(bad, materials)

    def test_owner_sets_lists_and_removes(self):
        self.assertEqual(self.text(OWNER, "batas stok"), ["Belum ada batas stok.\n\n" + HOW, TEMPLATE])
        (reply,) = self.text(OWNER, "batas SH EF 600x1000: 500")
        self.assertEqual(reply, "Batas stok SH EF 600x1000: 500 lembar. Stok sekarang 400 lembar.\n"
                                "⚠️ Stok sudah menipis: pesan bahan ini.\n"
                                "Ketik batas stok untuk melihat semua batas.")
        self.assertEqual(self.store["by"], [operator_reference(42)])
        (reply,) = self.text(OWNER, "batas lem: 10 kg")
        self.assertNotIn("menipis", reply)
        (listing,) = self.text(OWNER, "batas")
        self.assertTrue(listing.startswith("Batas stok minimum:\n"
                                           "- Lem: batas 10 kg, stok 12,5 kg\n"
                                           "- SH EF 600x1000: batas 500 lembar, stok 400 lembar ⚠️ menipis\n\n"
                                           "Atur batas"))
        self.assertEqual(self.text(OWNER, "batas Lem: 0 kg"), ["Batas stok Lem dihapus.\n"
                                                               "Ketik batas stok untuk melihat semua batas."])
        self.assertEqual(self.text(OWNER, "batas Lem: 0 kg"), ["Lem belum punya batas stok."])
        self.assertEqual(list(self.store["minimums"]), ["m1"])

    def test_atur_batas_sends_the_cara_then_the_form_alone(self):
        # Two messages: the cara, then the empty form alone (easy to copy).
        self.assertEqual(HOW, "Atur batas stok bahan. Kirim form di bawah; satu bahan per baris.")
        self.assertEqual(TEMPLATE, "Batas stok:\nSH EF 600x1000: 500")
        for actor in (OWNER, ADMIN):
            for command in ("atur batas", "Atur  batas stok", "Batas stok:"):
                self.assertEqual(self.text(actor, command), [HOW, TEMPLATE])
        self.assertEqual(self.text(KARYAWAN, "atur batas"), [ONLY_DECIDERS])
        self.assertEqual(self.store["minimums"], {})

    def test_the_form_sets_every_line_or_none(self):
        self.assertEqual(command_kind(TEMPLATE), "form")
        (reply,) = self.text(OWNER, TEMPLATE + "\nLem: 10 kg")
        self.assertEqual(reply, "Batas stok SH EF 600x1000: 500 lembar. Stok sekarang 400 lembar.\n"
                                "⚠️ Stok sudah menipis: pesan bahan ini.\n"
                                "Batas stok Lem: 10 kg. Stok sekarang 12,5 kg.\n"
                                "Ketik batas stok untuk melihat semua batas.")
        self.assertEqual(self.store["minimums"], {"m1": Decimal(500), "m2": Decimal(10)})
        for bad in ("Batas stok:\nLem: 1 kg\nKardus: 5", "Batas stok:\nLem: 1 kg\nLem: banyak kg",
                    "Batas stok:\nLem: 1 kg\nLem: 2 kg"):
            with self.subTest(bad=bad):
                self.text(OWNER, bad)
                self.assertEqual(self.store["minimums"], {"m1": Decimal(500), "m2": Decimal(10)})
        replies = self.app.handle(ADMIN, "Batas stok:\nLem: 0 kg")
        self.assertEqual([r.chat_id for r in replies], [8, 42])
        self.assertEqual(self.store["minimums"], {"m1": Decimal(500)})

    def test_admin_sets_and_the_owner_is_told(self):
        replies = self.app.handle(ADMIN, "batas Lem: 20 kg")
        self.assertEqual([r.chat_id for r in replies], [8, 42])
        self.assertEqual(replies[1].text, "ℹ️ Ani (Admin) mengubah batas stok.\n"
                                          "Batas stok Lem: 20 kg. Stok sekarang 12,5 kg.\n"
                                          "⚠️ Stok sudah menipis: pesan bahan ini.")
        self.assertEqual(self.store["by"], [operator_reference(8)])

    def test_karyawan_sees_but_cannot_change(self):
        self.store["minimums"]["m2"] = Decimal(5)
        (listing,) = self.text(KARYAWAN, "batas stok")
        self.assertEqual(listing, "Batas stok minimum:\n- Lem: batas 5 kg, stok 12,5 kg")
        self.assertEqual(self.text(KARYAWAN, "batas Lem: 1 kg"), [ONLY_DECIDERS])
        self.assertEqual(self.store["minimums"], {"m2": Decimal(5)})

    def test_unreadable_and_unknown(self):
        self.assertEqual(self.text(OWNER, "batas Lem: banyak kg"), [INVALID])
        self.assertIn("tidak ada di stok", self.text(OWNER, "batas Kardus: 5")[0])
        self.assertEqual(self.store["minimums"], {})

    def test_access(self):
        for actor in (Actor(43, 43, "private", False), Actor(42, -100, "group", False),
                      Actor(42, 42, "private", True)):
            self.assertEqual(self.text(actor, "batas stok"), ["Akses ditolak."])
        self.store["owner"] = (42, False)
        self.assertEqual(self.text(OWNER, "batas Lem: 1 kg"), ["Akses ditolak."])
        self.assertEqual(self.store["minimums"], {})

    def test_long_list_fits_one_message(self):
        for number in range(100):
            self.store["materials"][f"x{number}"] = (f"Bahan {number:03d} " + "x" * 60, "kg", Decimal(1), True)
            self.store["minimums"][f"x{number}"] = Decimal(2)
        (listing,) = self.text(OWNER, "batas stok")
        self.assertLessEqual(len(listing), 4096)
        self.assertIn("bahan lain\n\nAtur batas", listing)


if __name__ == "__main__":
    unittest.main()
