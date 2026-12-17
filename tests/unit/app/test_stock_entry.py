"""Catat stok: one form for production and purchases (Owner 2026-12-17). Made-up products only."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import unittest

from core.app.customer_registration import Actor
from core.app.goods_receipt import operator_reference
from core.app.stock_count import StockCount, input_kind
from core.app.stock_entry import HOW, base_unit, parse_entry

OWNER = Actor(42, 42, "private", False)
KARYAWAN = Actor(7, 7, "private", False)
NOW = datetime(2026, 12, 17, tzinfo=timezone.utc)


class FakeTx:
    def __init__(self, s):
        self.s = s

    def owner(self):
        return self.s["owner"]

    def active_member(self, user_id):
        return self.s["members"].get(user_id)

    def clock(self):
        return self.s["now"]

    def product_stock_ready(self):
        return True

    def units_ready(self):
        return True

    def costs_ready(self):
        return True

    def product_units(self):
        return self.s["units"]

    def product_stock(self):
        return sorted(((i, n, size, q, self.s["units"].get(i, (None, None, None))[2])
                       for i, (n, size, q) in self.s["products"].items()), key=lambda p: p[1].lower())

    def products(self):
        return [(i, n, size, None, None, self.s["purchase"].get(i)) for i, n, size, _, _ in self.product_stock()]

    def product_lines(self):
        return [(i, 1, "Bahan Uji", "sheet", 1, None) for i in self.s["made"]]

    def lock_product_stock(self, ids):
        return {i: q for i, (n, size, q) in self.s["products"].items() if i in ids}

    def add_product_stock(self, product_id, kind, delta, price, reference, price_unit=None):
        name, size, before = self.s["products"][product_id]
        self.s["products"][product_id] = (name, size, before + delta)
        self.s["moves"].append((product_id, kind, delta, price, reference))
        return before, before + delta

    def set_buy_price(self, product_id, price, unit=None):
        self.s["buy"][product_id] = price

    def last_count_message_id(self, owner_id):
        return max((r["message_id"] for r in self.s["drafts"] if r["owner_id"] == owner_id), default=0)

    def supersede_count_drafts(self, owner_id):
        for row in self.s["drafts"]:
            if row["owner_id"] == owner_id and row["state"] == "pending":
                row["state"] = "superseded"

    def add_count_draft(self, row):
        self.s["drafts"].append(dict(row, state="pending", count_id=None))

    def count_draft(self, token):
        return next((r for r in self.s["drafts"] if r["token"] == token), None)

    def cancel_count_draft(self, token):
        row = self.count_draft(token)
        if row["state"] == "pending":
            row["state"] = "superseded"

    def finish_count_draft(self, token):
        row = self.count_draft(token)
        assert row["state"] == "pending"
        row["state"] = "superseded"
        row["snapshot"] = dict(row["snapshot"], saved=True)


class StockEntryTests(unittest.TestCase):
    def setUp(self):
        self.store = {
            "owner": (42, True), "now": NOW, "drafts": [], "moves": [], "buy": {},
            "members": {7: ("karyawan", "Budi")},
            # A and B are made here; C and D are bought ready-made; E is sold per ikat without its isi.
            "products": {"a": ("Produk Uji A", "29x16x11 cm", 0), "b": ("Produk Uji B", None, 0),
                         "c": ("Produk Uji C", None, 0), "d": ("Produk Uji D", "10x10 cm", 0),
                         "e": ("Produk Uji E", None, 0)},
            "made": {"a", "b", "e"},
            "purchase": {"c": Decimal(1000), "d": Decimal(2000)},
            "units": {"b": ("ikat", None, 50), "d": (None, "ikat", 25), "e": ("ikat", None, None)},
        }

        @contextmanager
        def transactions():
            yield FakeTx(self.store)

        self.app = StockCount(transactions, products=True)

    def texts(self, actor, message_id, text):
        return self.app.handle(actor, message_id, text)

    def test_catat_stok_sends_the_cara_then_one_form_of_every_product(self):
        self.assertEqual(input_kind("catat  stok"), "entry")
        self.assertEqual(input_kind("Catat stok:\nProduk Uji A: 1"), "entry_form")
        self.assertEqual(input_kind("update stok"), "update")
        how, form = [r.text for r in self.texts(OWNER, 1, "catat stok")]
        self.assertTrue(how.startswith(HOW))
        self.assertEqual(form, "Catat stok:\nProduk Uji A:\nProduk Uji B:\nProduk Uji C:\nProduk Uji D:\n"
                               "Produk Uji E:")
        self.assertNotIn("Produksi:", form)
        self.assertNotIn("Beli jadi:", form)

    def test_base_unit(self):
        units = self.store["units"]
        self.assertEqual([base_unit(i, units) for i in "abcde"], ["pcs", "ikat", "pcs", "ikat", "no_bundle"])

    def test_one_form_with_production_and_purchase_and_base_units(self):
        form = ("Catat stok:\n- produk uji a · 29x16x11 cm: 20\nProduk Uji B: 3\nProduk Uji C: 500 harga 2.000\n"
                "Produk Uji D · 10x10 cm: 4\nProduk Uji E:")
        (preview,) = self.texts(OWNER, 2, form)
        self.assertIn("Akan dicatat:\n🏭 Hasil produksi:\n- Produk Uji A: +20 pcs\n"
                      "- Produk Uji B: +3 ikat isi 50 = 150 pcs\n🛍️ Beli jadi masuk:\n- Produk Uji C: +500 pcs "
                      "(harga Rp2.000 per pcs)\n- Produk Uji D: +4 ikat isi 25 = 100 pcs", preview.text)
        self.assertNotIn("Perlu diperbaiki", preview.text)
        self.assertEqual(self.store["moves"], [])
        (saved,) = self.app.press(OWNER, preview.buttons[0][1])
        self.assertTrue(saved.text.startswith("✅ Catat stok tersimpan:\n🏭 Hasil produksi:"))
        self.assertEqual([(m[0], m[1], m[2]) for m in self.store["moves"]],
                         [("a", "PRODUCTION", 20), ("b", "PRODUCTION", 150), ("c", "PURCHASE", 500),
                          ("d", "PURCHASE", 100)])
        self.assertEqual(self.store["buy"], {"c": Decimal(2000)})
        self.assertEqual({m[4] for m in self.store["moves"]}, {operator_reference(42)})
        # Pressed again: nothing more is saved.
        (again,) = self.app.press(OWNER, preview.buttons[0][1])
        self.assertIn("sudah tersimpan", again.text)
        self.assertEqual(len(self.store["moves"]), 4)

    def test_a_written_unit_wins_over_the_base_unit(self):
        (preview,) = self.texts(OWNER, 2, "Catat stok:\nProduk Uji B: 40 pcs\nProduk Uji A: 2 kodi")
        self.assertIn("- Produk Uji B: +40 pcs", preview.text)
        self.assertIn("- Produk Uji A: +2 kodi = 40 pcs", preview.text)

    def test_an_ikat_product_without_its_isi_is_skipped_with_a_message(self):
        (preview,) = self.texts(OWNER, 2, "Catat stok:\nProduk Uji E: 5\nProduk Uji A: 1")
        self.assertIn("Perlu diperbaiki", preview.text)
        self.assertIn("- \"Produk Uji E: 5\": Produk Uji E belum punya isi per ikat; atur lewat tambah produk "
                      "(Isi ikat: <jumlah>)", preview.text)
        self.app.press(OWNER, preview.buttons[0][1])
        self.assertEqual([m[0] for m in self.store["moves"]], ["a"])

    def test_wrong_lines_never_cancel_the_right_ones_and_simpan_saves_only_akan_dicatat(self):
        form = ("Catat stok:\nProduk Uji A: 10\nUji Ce: 5\nProduk Uji B: banyak\nProduk Uji A: 3\n"
                "Produk Uji B: 2 harga 1.000\nProduk Uji C: 7")
        (preview,) = self.texts(KARYAWAN, 2, form)
        text = preview.text
        akan, fix = text.split("Perlu diperbaiki")
        self.assertIn("- Produk Uji A: +10 pcs", akan)
        self.assertIn("- Produk Uji C: +7 pcs", akan)
        self.assertIn("\"Uji Ce: 5\": produk \"Uji Ce\" tidak ada. Yang mirip: ", fix)
        self.assertIn("Produk Uji C", fix.split("Yang mirip: ")[1].split("\n")[0])
        self.assertIn("\"Produk Uji B: banyak\"", fix)
        self.assertIn("\"Produk Uji A: 3\": Produk Uji A ditulis dua kali", fix)
        self.assertIn("\"Produk Uji B: 2 harga 1.000\": baris", fix)  # a price only for beli jadi
        saved, notice = self.app.press(KARYAWAN, preview.buttons[0][1])
        self.assertEqual([(m[0], m[2]) for m in self.store["moves"]], [("a", 10), ("c", 7)])
        self.assertIn("4 baris yang perlu diperbaiki tidak ikut disimpan", saved.text)
        self.assertEqual(notice.chat_id, 42)
        self.assertTrue(notice.text.startswith("ℹ️ Budi (Karyawan) mencatat stok barang jadi:"))

    def test_nothing_right_shows_only_what_to_fix_and_empty_forms_save_nothing(self):
        (reply,) = self.texts(OWNER, 2, "Catat stok:\nTidak Ada: 5")
        self.assertTrue(reply.text.startswith("Tidak ada yang bisa dicatat.\nPerlu diperbaiki:"))
        self.assertFalse(reply.buttons)
        (reply,) = self.texts(OWNER, 3, "Catat stok:\nProduk Uji A:\nProduk Uji B:")
        self.assertTrue(reply.text.startswith("Belum ada jumlah yang diisi"))
        self.assertEqual(self.store["drafts"], [])

    def test_batal_and_expiry_save_nothing(self):
        (preview,) = self.texts(OWNER, 2, "Catat stok:\nProduk Uji A: 1")
        (cancelled,) = self.app.press(OWNER, preview.buttons[1][1])
        self.assertEqual(cancelled.text, "Catat stok dibatalkan.")
        self.app.press(OWNER, preview.buttons[0][1])
        (preview,) = self.texts(OWNER, 3, "Catat stok:\nProduk Uji A: 1")
        self.store["now"] = NOW + timedelta(minutes=11)
        (late,) = self.app.press(OWNER, preview.buttons[0][1])
        self.assertIn("ketik catat stok", late.text)
        self.assertEqual(self.store["moves"], [])

    def test_a_product_removed_after_the_preview_saves_nothing(self):
        (preview,) = self.texts(OWNER, 2, "Catat stok:\nProduk Uji A: 1\nProduk Uji C: 1")
        del self.store["products"]["c"]
        (reply,) = self.app.press(OWNER, preview.buttons[0][1])
        self.assertIn("Tidak ada yang disimpan", reply.text)
        self.assertEqual(self.store["moves"], [])

    def test_a_changed_isi_ikat_after_the_preview_saves_nothing(self):
        (preview,) = self.texts(OWNER, 2, "Catat stok:\nProduk Uji D: 2 harga 50.000\nProduk Uji A: 1")
        self.store["units"]["d"] = (None, "ikat", 40)
        (reply,) = self.app.press(OWNER, preview.buttons[0][1])
        self.assertIn("isi ikatnya diubah", reply.text)
        self.assertEqual(self.store["moves"], [])

    def test_a_long_list_of_wrong_lines_fits_one_message(self):
        form = "Catat stok:\n" + "\n".join(f"Tidak Ada Nama Panjang Sekali {i:02d}: {i + 1}" for i in range(30))
        (reply,) = self.texts(OWNER, 2, form)
        self.assertLessEqual(len(reply.text), 4096)
        self.assertIn("dipendekkan", reply.text)

    def test_parse_entry_directly(self):
        tx = FakeTx(self.store)
        good, bad = parse_entry("Catat stok:\nProduk Uji D: 2 ikat isi 10\nProduk Uji A 5",
                                tx.product_stock(), {"d": "PURCHASE"}, self.store["units"])
        self.assertEqual([(g["name"], g["pieces"]) for g in good], [("Produk Uji D", 20)])
        self.assertEqual(bad, [("Produk Uji A 5", "tulis nama produk, titik dua, lalu jumlahnya")])


if __name__ == "__main__":
    unittest.main()
