from contextlib import contextmanager
from datetime import date
from decimal import Decimal
import unittest

from test_sales import ADMIN, KARYAWAN, NOW, OWNER, FakeTx
from core.app.customer_registration import Actor
from core.app.goods_receipt_photo import TooManyItems
from core.app.sales import Sales, photo_kind
from core.app.sales_photo import form_from_sales_reading, money

READING = {"customer": "Irfan", "place": "Daleman/Japan", "date_text": "10/12/26", "total_text": "3.550.000",
           "unclear": ["harga baris 2: 47.000 atau 41.000"], "items": [
               {"name_text": "Inner EF Pelangi", "quantity_text": "40 kodi", "price_text": "30.000",
                "total_text": "1.200.000"},
               {"name_text": "Inner EF Lea", "quantity_text": "50kd", "price_text": "Rp 47.000,-",
                "total_text": "2.350.000"}]}


class SalesPhotoReadingTests(unittest.TestCase):
    def test_the_daily_nota_becomes_an_order_form(self):
        form, notes, written = form_from_sales_reading(READING)
        self.assertEqual(form, "Pesanan:\nPelanggan: Irfan\nTanggal: 10-12-2026\nBarang:\n"
                               "Inner EF Pelangi; 40 kodi; 30.000\nInner EF Lea; 50 kodi; 47.000")
        self.assertEqual(notes, ["Tempat di nota: Daleman/Japan.",
                                 "⚠️ Kurang jelas di foto: harga baris 2 47.000 atau 41.000. Cocokkan dengan kertasnya."])
        self.assertEqual(written, {"lines": [Decimal(1200000), Decimal(2350000)], "total": Decimal(3550000),
                                   "place": "Daleman/Japan"})
        self.assertEqual(notes, form_from_sales_reading(READING, today=date(2026, 12, 20))[1])
        (far,) = [n for n in form_from_sales_reading(dict(READING, date_text="09/06/26"), today=date(2026, 12, 10))[1]
                  if "30 hari" in n]
        self.assertEqual(far, "⚠️ Tanggal di nota terbaca 09-06-2026, lebih dari 30 hari dari hari ini. "
                              "Cocokkan dengan kertasnya; bila salah, ganti baris Tanggal.")
        form, _, _ = form_from_sales_reading(READING, direct=True)
        self.assertTrue(form.startswith("Jual langsung:\nPelanggan: Irfan\nTanggal: 10-12-2026\nBayar: tunai\n"))

    def test_amounts_units_and_missing_fields(self):
        self.assertEqual([money(v) for v in ("Rp 1.200.000", "30.000,-", "30rb", "2,5 rb", "2500", "", "abc", "1.2.3")],
                         [Decimal(1200000), Decimal(30000), Decimal(30000), Decimal(2500), Decimal(2500),
                          None, None, None])
        reading = {"customer": "", "place": "", "date_text": "", "total_text": "", "items": [
            {"name_text": "Box", "quantity_text": "16 coli @50", "price_text": "", "total_text": ""},
            {"name_text": "Tutup", "quantity_text": "banyak", "price_text": "", "total_text": ""},
            {"name_text": "", "quantity_text": "", "price_text": "", "total_text": ""}]}
        form, notes, written = form_from_sales_reading(reading)
        self.assertTrue(form.endswith("Barang:\nBox; 16 coli isi 50\nTutup; ?"))
        self.assertTrue(notes[0].startswith("⚠️ Tidak terbaca: pelanggan, tanggal."))
        self.assertIn("⚠️ Jumlah baris 2 (Tutup) tidak terbaca; isi sendiri.", notes)
        self.assertEqual(written["lines"], [None, None])
        for bad in (None, {"items": "x"}, {"items": [1]}, {"items": [{"name_text": ""}]}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                form_from_sales_reading(bad)
        with self.assertRaises(TooManyItems):
            form_from_sales_reading({"items": [{}] * 31})

    def test_the_isi_coli_columns(self):
        def item(quantity, coli, per_coli):
            return {"name_text": "Inner EF Pelangi", "quantity_text": quantity, "coli_text": coli,
                    "per_coli_text": per_coli, "price_text": "", "total_text": ""}
        reading = {"customer": "Irfan", "place": "", "date_text": "09-06-2026", "total_text": "", "items": [
            item("40 kd", "16", "50"), item("16 coli", "", "40"), item("", "10", "100"), item("40 kd", "16", "40")]}
        form, notes, _ = form_from_sales_reading(reading)
        self.assertTrue(form.endswith("Inner EF Pelangi; 40 kodi\nInner EF Pelangi; 16 coli isi 40\n"
                                      "Inner EF Pelangi; 10 coli isi 100\nInner EF Pelangi; 40 kodi"))
        self.assertIn("Tanggal: 09-06-2026", form)
        self.assertEqual(notes, [])  # Banyaknya counts; Isi coli is a packing note (Owner 2026-12-10)
        reading["items"] = [item("800 lbr", "16", "50"), item("120 bx", "", "")]
        form, _, _ = form_from_sales_reading(reading)
        self.assertTrue(form.endswith("Barang:\nInner EF Pelangi; 800 lembar\nInner EF Pelangi; 120 box"))

    def test_captions(self):
        self.assertFalse(photo_kind("Baca nota"))
        self.assertFalse(photo_kind("pesanan:"))
        self.assertTrue(photo_kind("jual langsung"))
        self.assertIsNone(photo_kind("catat po"))
        self.assertIsNone(photo_kind(None))


class SalesPhotoPreviewTests(unittest.TestCase):
    def setUp(self):
        self.store = {"owner": (42, True), "ready": True, "now": NOW, "orders": [], "notes": [], "payments": [],
                      "members": {7: ("karyawan", "Budi"), 8: ("admin", "Ani")},
                      "customers": [("c1", "Irfan", "Daleman"), ("c2", "Irfan", "Klaten"), ("c3", "Toko Jaya", "Malang")],
                      "products": {"p3": ("Inner EF Pelangi", Decimal(30000)), "p4": ("Inner EF Lea", None)},
                      "units": {"p3": ("kodi", None, 50)}, "stock": {}}
        self.time = [0.0]

        @contextmanager
        def transactions():
            yield FakeTx(self.store)

        self.app = Sales(transactions, clock=lambda: self.time[0])

    def preview(self, actor=KARYAWAN, reading=READING):
        form, notes, written = form_from_sales_reading(reading)
        return self.app.prepare_read(actor, form, notes, written)

    def test_preview_then_simpan_saves_once(self):
        form, preview = self.preview()
        self.assertIn("Pelanggan: Irfan (Daleman)", form.text)  # two Irfans: the town on the nota decides
        self.assertTrue(preview.text.startswith("Periksa pesanan dari foto:\nIrfan (Daleman) · 10-12-2026 · tempo 30 hari\n"
                                                "- Inner EF Pelangi: 40 kodi (800 pcs) × Rp30.000/kodi = Rp1.200.000\n"
                                                "- Inner EF Lea: 50 kodi (1.000 pcs) × Rp47.000/kodi = Rp2.350.000\n"
                                                "Total: Rp3.550.000\n"))
        self.assertNotIn("di nota Rp", preview.text)
        self.assertEqual(self.store["orders"], [])
        token = preview.buttons[0][1]
        saved = self.app.press(KARYAWAN, token)
        self.assertTrue(saved[0].text.startswith("✅ Pesanan tersimpan."))
        self.assertEqual(saved[1].chat_id, 42)
        self.assertEqual(len(self.store["orders"]), 1)
        self.assertIn("sudah tidak berlaku", self.app.press(KARYAWAN, token)[0].text)
        self.assertEqual(len(self.store["orders"]), 1)

    def test_sums_that_differ_and_close_names_are_warned(self):
        reading = dict(READING, total_text="3.500.000", items=[
            dict(READING["items"][0], name_text="Inner Ef Pelangy", total_text="1.100.000"), READING["items"][1]])
        _, preview = self.preview(reading=reading)
        self.assertIn("⚠️ \"Inner Ef Pelangy\" dibaca sebagai produk Inner EF Pelangi.", preview.text)
        self.assertIn("⚠️ Inner EF Pelangi: di nota Rp1.100.000, dihitung Rp1.200.000.", preview.text)
        self.assertIn("⚠️ Total di nota Rp3.500.000, dihitung Rp3.550.000.", preview.text)
        self.assertEqual(len(preview.buttons), 2)

    def test_what_cannot_be_saved_has_no_button(self):
        for reading, problem in ((dict(READING, customer="Budi Santoso"), "belum terdaftar"),
                                 (dict(READING, place=""), "ada 2 pelanggan bernama"),
                                 (dict(READING, items=[dict(READING["items"][0], name_text="Kardus Mie")]), "tidak ada")):
            with self.subTest(problem=problem):
                (reply,) = self.preview(reading=reading)
                self.assertIn("❌ Belum bisa disimpan:", reply.text)
                self.assertIn(problem, reply.text)
                self.assertFalse(reply.buttons)

    def test_cancel_expiry_other_people_and_one_draft_each(self):
        _, first = self.preview()
        _, second = self.preview()
        self.assertIn("sudah tidak berlaku", self.app.press(KARYAWAN, first.buttons[0][1])[0].text)
        self.assertIn("sudah tidak berlaku", self.app.press(ADMIN, second.buttons[0][1])[0].text)
        self.assertIn("Dibatalkan", self.app.press(KARYAWAN, second.buttons[1][1])[0].text)
        _, third = self.preview()
        self.time[0] = 15 * 60
        self.assertIn("lewat 15 menit", self.app.press(KARYAWAN, third.buttons[0][1])[0].text)
        self.assertEqual(self.store["orders"], [])
        self.assertIsNone(self.app.press(KARYAWAN, "po:" + "a" * 48))
        self.assertEqual(self.app.press(Actor(7, -5, "group", False), third.buttons[0][1])[0].text, "Akses ditolak.")

    def test_access(self):
        self.assertTrue(self.app.authorized(OWNER))
        self.assertFalse(self.app.authorized(Actor(99, 99, "private", False)))
        self.assertFalse(self.app.authorized(Actor(7, -5, "group", False)))
        self.store["ready"] = False
        self.assertFalse(self.app.authorized(OWNER))
        self.assertIn("belum dipasang", self.preview()[0].text)


if __name__ == "__main__":
    unittest.main()
