from contextlib import contextmanager
from datetime import datetime, timezone
import unittest

from test_goods_receipt import FakeTx
from core.app.business_members import Reply
from core.app.customer_registration import Actor
from core.app.goods_receipt import operator_reference
from core.app.supplier_match import core_name, question_buttons, similar
from core.app.suppliers import QUESTION_LIMIT, Suppliers, command_kind

OWNER = Actor(42, 42, "private", False)
KARYAWAN = Actor(7, 7, "private", False)
ADMIN = Actor(8, 8, "private", False)


class SuppliersTests(unittest.TestCase):
    def setUp(self):
        self.store = {"owner": (42, True), "now": datetime(2026, 12, 5, tzinfo=timezone.utc),
                      "rows": [], "stock": {}, "names": {}, "posted": [],
                      "members": {7: ("karyawan", "Budi"), 8: ("admin", "Ani")}}
        self.opened = 0

        @contextmanager
        def transactions():
            self.opened += 1
            yield FakeTx(self.store)

        self.tx = FakeTx(self.store)
        self.app = Suppliers(transactions)

    def test_only_its_own_commands(self):
        self.assertEqual(command_kind("  Supplier "), "list")
        self.assertEqual(command_kind("daftar   SUPPLIER"), "list")
        for text in ("Supplier: A", "suppliers", "daftar", None, 3):
            self.assertIsNone(command_kind(text))
        self.assertIsNone(self.app.handle(OWNER, "stok"))
        for data in ("sp:baru:1:2", "sp:sama:1", "sp:hapus:1", "sp:baru:0", "pg:admin:7:1", None):
            self.assertIsNone(self.app.decide(OWNER, data))
        self.assertEqual(self.opened, 0)

    def test_empty_list(self):
        self.assertIn("masih kosong", self.app.handle(KARYAWAN, "supplier")[0].text)

    def test_list_counts_and_asks_deciders_only(self):
        self.tx.register_supplier("PT Maju Jaya", "x")
        self.tx.pending_name("Maju-Jaya")
        replies = self.app.handle(OWNER, "supplier")
        self.assertEqual(replies[0].text, "Daftar supplier (1):\n- PT Maju Jaya — 1 surat jalan\n"
                                          "\nBelum ada di daftar: 1 nama. Pilih di pesan berikut.")
        self.assertEqual(replies[1].buttons, question_buttons(2, [(1, "PT Maju Jaya")]))
        self.assertEqual(len(self.app.handle(ADMIN, "supplier")), 2)
        karyawan = self.app.handle(KARYAWAN, "supplier")
        self.assertEqual(len(karyawan), 1)
        self.assertIn("Owner/Admin akan memilih", karyawan[0].text)

    def test_many_waiting_names_are_asked_in_batches(self):
        for number in range(QUESTION_LIMIT + 3):
            self.tx.pending_name(f"Toko {number}")
        replies = self.app.handle(OWNER, "supplier")
        self.assertEqual(len(replies), 1 + QUESTION_LIMIT + 1)
        self.assertIn("dan 3 nama lain", replies[-1].text)

    def test_new_supplier_button(self):
        name_id = self.tx.pending_name("Toko  Baru")
        replies = self.app.decide(ADMIN, f"sp:baru:{name_id}")
        self.assertEqual(replies, [Reply(8, "Toko Baru ditambahkan ke daftar supplier.")])
        self.assertEqual(list(self.store["sp"]["suppliers"].values()), ["Toko Baru"])
        self.assertEqual(self.store["sp"]["names"]["toko baru"]["by"], operator_reference(8))
        again = self.app.decide(OWNER, f"sp:sama:{name_id}:1")
        self.assertEqual(again[0].text, "Toko Baru sudah tercatat sebagai supplier Toko Baru. Tidak ada yang diubah.")

    def test_same_as_button_links_without_a_new_supplier(self):
        self.tx.register_supplier("PT Maju Jaya", "x")
        name_id = self.tx.pending_name("Maju-Jaya")
        replies = self.app.decide(OWNER, f"sp:sama:{name_id}:1")
        self.assertEqual(replies, [Reply(42, "Maju-Jaya dicatat sebagai supplier PT Maju Jaya.")])
        self.assertEqual(len(self.store["sp"]["suppliers"]), 1)
        self.assertEqual(self.store["sp"]["names"]["maju-jaya"]["supplier_id"], 1)
        self.assertIn("tidak ditemukan", self.app.decide(OWNER, "sp:sama:99:1")[0].text)
        other = self.tx.pending_name("Lain")
        self.assertIn("Supplier tidak ditemukan", self.app.decide(OWNER, f"sp:sama:{other}:9")[0].text)
        self.assertIsNone(self.store["sp"]["names"]["lain"]["supplier_id"])

    def test_karyawan_strangers_groups_and_inactive_owner_are_refused(self):
        name_id = self.tx.pending_name("Toko Baru")
        denied = [Reply(7, "Akses ditolak.")]
        self.assertEqual(self.app.decide(KARYAWAN, f"sp:baru:{name_id}"), denied)
        self.assertEqual(self.app.decide(Actor(5, 5, "private", False), f"sp:baru:{name_id}"), [Reply(5, "Akses ditolak.")])
        self.assertEqual(self.app.handle(Actor(5, 5, "private", False), "supplier"), [Reply(5, "Akses ditolak.")])
        self.assertEqual(self.app.decide(Actor(42, -100, "group", False), f"sp:baru:{name_id}"), [Reply(-100, "Akses ditolak.")])
        self.assertEqual(self.app.handle(Actor(42, -100, "group", False), "supplier"), [Reply(-100, "Akses ditolak.")])
        self.store["owner"] = (42, False)
        self.assertEqual(self.app.decide(OWNER, f"sp:baru:{name_id}"), [Reply(42, "Akses ditolak.")])
        self.assertEqual(self.store["sp"]["suppliers"], {})

    def test_similar_names(self):
        self.assertEqual(core_name("PT. Maju-Jaya "), "majujaya")
        self.assertEqual(core_name("CV"), "cv")
        known = [(1, "PT Maju Jaya"), (2, "Sinar Kertas Abadi"), (3, "CV Sinar"), (4, "Box")]
        self.assertEqual(similar("maju jaya", known), [(1, "PT Maju Jaya")])
        self.assertEqual(similar("Sinar Kertas", known), [(2, "Sinar Kertas Abadi"), (3, "CV Sinar")])
        self.assertEqual(similar("Sinar Kertaz Abadi", known), [(2, "Sinar Kertas Abadi"), (3, "CV Sinar")])
        self.assertEqual(similar("Toko Baru", known), [])
        self.assertEqual(similar("Box Indah", known), [])  # too short to count as contained
        self.assertEqual(similar("...", known), [])

    def test_buttons_fit_telegram(self):
        for label, data in question_buttons(10**18 - 1, [(10**18 - 1, "x" * 128), (2, "y")]):
            self.assertLessEqual(len(data.encode()), 64)
            self.assertLessEqual(len(label), 27)


if __name__ == "__main__":
    unittest.main()
