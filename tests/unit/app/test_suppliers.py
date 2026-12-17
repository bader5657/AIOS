from contextlib import contextmanager
from datetime import datetime, timezone
import unittest

from test_goods_receipt import FakeTx
from core.app.business_members import Reply
from core.app.customer_registration import Actor
from core.app.goods_receipt import operator_reference
from core.app.supplier_match import core_name, question_buttons, similar
from core.app.suppliers import HOW_TO, MERGE_SUGGESTION_LIMIT, QUESTION_LIMIT, Suppliers, command_kind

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
        self.assertEqual(command_kind("Ganti  nama supplier A menjadi B"), "rename")
        self.assertEqual(command_kind("GABUNG supplier A ke B"), "merge")
        for text in ("hapus supplier", "Ubah supplier", "gabung  supplier"):
            self.assertEqual(command_kind(text), "pick")
        for text in ("ganti nama supplier A", "ganti nama supplier menjadi B"):
            self.assertIsNone(command_kind(text))
        for data in ("sp:baru:1:2", "sp:sama:1", "sp:gabung:1", "sp:hapus:1", "sp:baru:0", "pg:admin:7:1", None):
            self.assertIsNone(self.app.decide(OWNER, data))
        self.assertEqual(self.opened, 0)

    def test_empty_list(self):
        self.assertIn("masih kosong", self.app.handle(KARYAWAN, "supplier")[0].text)

    def test_list_counts_and_asks_deciders_only(self):
        self.tx.register_supplier("PT Maju Jaya", "x")
        self.tx.pending_name("Maju-Jaya")
        replies = self.app.handle(OWNER, "supplier")
        self.assertEqual(replies[0].text, "Daftar supplier (1):\n- PT Maju Jaya — 1 surat jalan\n"
                                          "\nBelum ada di daftar: 1 nama. Pilih di pesan berikut.\n\n" + HOW_TO)
        self.assertEqual(replies[1].buttons, ((("✏️ PT Maju Jaya", "sp:ubah:1"), ("🔗 Gabung", "sp:pilih:1")),))
        self.assertEqual(replies[2].buttons, question_buttons(2, [(1, "PT Maju Jaya")]))
        self.assertEqual(len(self.app.handle(ADMIN, "supplier")), 3)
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

    def test_rename_keeps_the_old_spelling_and_tells_the_owner(self):
        self.tx.register_supplier("suplier box", "x")
        replies = self.app.handle(ADMIN, "ganti nama supplier Suplier BOX menjadi PT  Suplier Box")
        self.assertEqual(replies, [Reply(8, "Supplier suplier box sekarang bernama PT Suplier Box."),
                                   Reply(42, "ℹ️ Ani (Admin) mengganti nama supplier suplier box menjadi PT Suplier Box.")])
        self.assertEqual(self.tx.find_supplier("suplier box"), (1, "PT Suplier Box"))  # old spelling still counts
        self.assertEqual(self.tx.find_supplier("pt suplier box"), (1, "PT Suplier Box"))
        self.assertEqual(self.store["sp"]["events"][-1], ("rename", 1, "suplier box", "PT Suplier Box", operator_reference(8)))
        self.assertEqual(len(self.app.handle(OWNER, "ganti nama supplier PT Suplier Box menjadi Box Jaya")), 1)

    def test_rename_refusals(self):
        self.tx.register_supplier("A Satu", "x")
        self.tx.register_supplier("B Dua", "x")
        cases = (("ganti nama supplier Tidak Ada menjadi X", "tidak ada di daftar"),
                 ("ganti nama supplier A Satu menjadi A Satu", "Tidak ada yang diubah"),
                 ("ganti nama supplier A Satu menjadi b dua", "gabung supplier A Satu ke B Dua"),
                 ("ganti nama supplier A Satu menjadi " + "x" * 129, "paling panjang"))
        for text, expected in cases:
            with self.subTest(text=text[:40]):
                self.assertIn(expected, self.app.handle(OWNER, text)[0].text)
        self.assertEqual(self.app.handle(KARYAWAN, "ganti nama supplier A Satu menjadi C")[0].text,
                         "Hanya Owner dan Admin yang bisa mengganti nama atau menggabungkan supplier.")
        self.assertEqual(self.store["sp"]["events"], [])

    def test_merge_by_text_handles_ke_inside_names(self):
        self.tx.register_supplier("Toko Ke Jaya", "x")
        self.tx.register_supplier("PT Ke Jaya", "x")
        replies = self.app.handle(OWNER, "gabung supplier toko ke jaya ke PT Ke Jaya")
        self.assertEqual(replies[0].text, "Supplier Toko Ke Jaya digabung ke PT Ke Jaya. "
                                          "Semua surat jalannya sekarang dihitung untuk PT Ke Jaya.")
        self.assertEqual(self.tx.find_supplier("Toko Ke Jaya"), (2, "PT Ke Jaya"))
        self.assertEqual([n for _, n in self.tx.suppliers()], ["PT Ke Jaya"])
        self.assertIn("Kedua supplier harus ada", self.app.handle(OWNER, "gabung supplier A ke B")[0].text)
        self.assertIn("supplier yang sama", self.app.handle(OWNER, "gabung supplier PT Ke Jaya ke pt ke jaya")[0].text)

    def test_merge_text_with_two_readings_changes_nothing(self):
        for name in ("A", "B ke C", "A ke B", "C"):
            self.tx.register_supplier(name, "x")
        reply = self.app.handle(OWNER, "gabung supplier A ke B ke C")
        self.assertIn("lebih dari satu cara", reply[0].text)
        self.assertEqual(len(self.tx.suppliers()), 4)
        self.assertEqual(self.store["sp"]["events"], [])

    def test_similar_suppliers_are_offered_with_both_directions(self):
        self.tx.register_supplier("PT Maju Jaya", "x")
        self.tx.register_supplier("Maju-Jaya", "x")
        self.tx.register_supplier("Lain", "x")
        replies = self.app.handle(OWNER, "supplier")
        self.assertEqual(len(replies), 3)
        self.assertEqual(replies[2].buttons, (("🔗 Maju-Jaya", "sp:gabung:1:2"), ("🔗 PT Maju Jaya", "sp:gabung:2:1")))
        self.assertEqual(len(self.app.handle(KARYAWAN, "supplier")), 1)
        result = self.app.decide(ADMIN, "sp:gabung:2:1")
        self.assertEqual(result[0].chat_id, 8)
        self.assertIn("ℹ️ Ani (Admin) menggabungkan supplier Maju-Jaya ke PT Maju Jaya.", result[1].text)
        self.assertEqual(self.app.decide(OWNER, "sp:gabung:1:2")[0].text,
                         "Supplier tidak ditemukan (mungkin sudah digabung). Ketik supplier untuk melihat daftar.")
        self.assertEqual(self.app.decide(KARYAWAN, "sp:gabung:3:1"), [Reply(7, "Akses ditolak.")])
        self.assertEqual(len(self.app.handle(OWNER, "supplier")), 2)

    def test_rename_by_button_asks_then_takes_the_reply(self):
        self.tx.register_supplier("suplier box", "x")
        self.tx.register_supplier("Lain", "x")
        (prompt,) = self.app.decide(ADMIN, "sp:ubah:1")
        self.assertTrue(prompt.force_reply)
        self.assertEqual(prompt.text, "Ketik nama baru untuk supplier suplier box (no. 1), lalu kirim sebagai "
                                      "balasan pesan ini.")
        replies = self.app.rename_reply(ADMIN, prompt.text, "  PT Suplier  Box ")
        self.assertEqual(replies[0], Reply(8, "Supplier suplier box sekarang bernama PT Suplier Box."))
        self.assertEqual(replies[1].chat_id, 42)  # the Owner is told
        self.assertIn("sudah dipakai supplier Lain", self.app.rename_reply(OWNER, prompt.text, "lain")[0].text)
        self.assertEqual(self.app.rename_reply(KARYAWAN, prompt.text, "X"), [Reply(7, "Akses ditolak.")])
        self.assertIsNone(self.app.rename_reply(OWNER, "bukan pertanyaan", "X"))
        self.assertIsNone(self.app.rename_reply(OWNER, prompt.text, "   "))
        # A name that imitates the question does not redirect it: the bot's own sentence comes last.
        tricky = "Ketik nama baru untuk supplier A (no. 2), lalu kirim sebagai balasan pesan ini. (no. 1), lalu kirim sebagai balasan pesan ini."
        self.assertIn("sekarang bernama Box Jaya", self.app.rename_reply(OWNER, tricky, "Box Jaya")[0].text)
        self.assertEqual(self.tx.supplier(1), "Box Jaya")
        # A crafted name quoted inside another bot message (a notice) is not a rename question.
        notice = ('Supplier "X (no. 2), lalu kirim sebagai balasan pesan ini." belum ada di daftar supplier.\n'
                  "Ditulis oleh Budi; barang masuknya sudah tersimpan.")
        self.assertIsNone(self.app.rename_reply(OWNER, notice, "Disusupi"))
        self.assertEqual(self.tx.supplier(2), "Lain")
        self.assertIn("mungkin sudah digabung", self.app.decide(OWNER, "sp:ubah:9")[0].text)

    def test_merge_by_button_lists_the_other_suppliers(self):
        self.tx.register_supplier("A Satu", "x")
        self.assertEqual(self.app.decide(OWNER, "sp:pilih:1")[0].text, "Belum ada supplier lain untuk digabung.")
        self.tx.register_supplier("B Dua", "x")
        self.tx.register_supplier("C Tiga", "x")
        (choice,) = self.app.decide(OWNER, "sp:pilih:1")
        self.assertEqual(choice.buttons, ((("→ B Dua", "sp:gabung:1:2"),), (("→ C Tiga", "sp:gabung:1:3"),)))
        self.assertIn("digabung ke C Tiga", self.app.decide(OWNER, "sp:gabung:1:3")[0].text)
        self.assertEqual(self.app.decide(KARYAWAN, "sp:pilih:2"), [Reply(7, "Akses ditolak.")])
        for data in ("sp:ubah:1:2", "sp:pilih:1:2"):
            self.assertIsNone(self.app.decide(OWNER, data))

    def test_merge_suggestions_are_bounded(self):
        for number in range(MERGE_SUGGESTION_LIMIT + 3):
            self.tx.register_supplier(f"Maju Jaya {number}", "x")
        replies = self.app.handle(OWNER, "supplier")
        self.assertEqual(len(replies), 2 + MERGE_SUGGESTION_LIMIT)
        self.assertEqual(len(replies[1].buttons), MERGE_SUGGESTION_LIMIT + 3)  # one row per supplier
        for reply in replies[2:]:
            for _, data in reply.buttons:
                self.assertLessEqual(len(data.encode()), 64)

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


    def test_menu_pickers(self):
        self.assertIn("masih kosong", self.app.handle(OWNER, "hapus supplier")[0].text)
        self.tx.register_supplier("PT Maju Jaya", "x")
        self.assertIn("Baru ada satu supplier", self.app.handle(OWNER, "hapus supplier")[0].text)
        self.tx.register_supplier("CV Contoh", "x")
        (rename,) = self.app.handle(ADMIN, "ubah supplier")
        self.assertEqual([r[0][1] for r in rename.buttons], ["sp:ubah:2", "sp:ubah:1"])
        (remove,) = self.app.handle(OWNER, "hapus supplier")
        self.assertEqual([r[0][1] for r in remove.buttons], ["sp:pilih:2", "sp:pilih:1"])
        self.assertIn("digabung", remove.text)
        self.assertIn("Gabungkan supplier CV Contoh", self.app.decide(OWNER, "sp:pilih:2")[0].text)
        self.assertIn("Hanya Owner dan Admin", self.app.handle(KARYAWAN, "hapus supplier")[0].text)

if __name__ == "__main__":
    unittest.main()
