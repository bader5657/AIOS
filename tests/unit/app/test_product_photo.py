from contextlib import contextmanager
from decimal import Decimal
import unittest

from core.app.customer_registration import Actor
from core.app.goods_receipt import operator_reference
from core.app.goods_receipt_photo import TooManyItems
from core.app.product_photo import _sheet, drafts, match_sheet, rows_from_reading, stock_sheets
from core.app.products import ONLY_DECIDERS, Products, photo_caption
from test_products import FakeTx

OWNER = Actor(42, 42, "private", False)
ADMIN = Actor(8, 8, "private", False)
KARYAWAN = Actor(7, 7, "private", False)
EF_A = "SH EF 920x510 K150/M125/M125"
EF_B = "SH EF 540x470 K125/M125/M125"
EF_C = "SH EF 1175x525 K125/M125/M125"
EF_D1 = "SH EF 700x565 K125/M125/M125"
EF_D2 = "SH EF 700x565 K150/M125/M125"


def sheet(size, out="", category="", grammage=""):
    return {"size_text": size, "out_text": out, "category_text": category, "grammage_text": grammage}


READING = {
    "products": [
        {"name_text": "Pelangi", "size_text": "27x13x10", "sheets": [sheet("510x920", "2")]},
        {"name_text": "Estunice", "size_text": "27,5x15x9,5", "sheets": [sheet("540 x 470", "out 1")]},
        {"name_text": "Batik", "size_text": "29x16x11", "sheets": [sheet("117,5x525", "2")]},
        {"name_text": "Banci Batik", "size_text": "29x15,5x9,5", "sheets": [sheet("540x480", "1")]},
        {"name_text": "Boot", "size_text": "30,5x17x11,5", "sheets": [sheet("700x565", "1")]},
        {"name_text": "Jumbo 31", "size_text": "", "sheets": []},
        {"name_text": "", "size_text": "", "sheets": []},
    ],
    "loose_sheets": [sheet("630x550", "1"), sheet("720x565", "")],
    "unclear": ["ukuran Batik: 117,5x525 atau 1175x525"],
}


class ProductPhotoTests(unittest.TestCase):
    def setUp(self):
        materials = {"m1": (EF_A, "sheet", Decimal(400), True), "m2": (EF_B, "sheet", Decimal(10), True),
                     "m3": (EF_C, "sheet", Decimal(10), True), "m4": (EF_D1, "sheet", Decimal(10), True),
                     "m5": (EF_D2, "sheet", Decimal(10), True), "m6": ("Lem", "kg", Decimal(1), True)}
        self.store = {"owner": (42, True), "by": [], "products": {}, "rates": {}, "costs_ready": True,
                      "receipt_prices": [], "order_prices": [], "materials": materials,
                      "members": {7: ("karyawan", "Budi"), 8: ("admin", "Ani")}}
        self.now = [0.0]

        @contextmanager
        def transactions():
            yield FakeTx(self.store)

        self.app = Products(transactions, clock=lambda: self.now[0])

    def test_caption(self):
        self.assertTrue(photo_caption(" Baca  Produk "))
        for text in ("baca nota", "produk", None, "baca produk lagi"):
            self.assertFalse(photo_caption(text), text)

    def test_reading_is_checked_and_empty_rows_dropped(self):
        rows = rows_from_reading(READING)
        self.assertEqual([row["name"] for row in rows["products"]],
                         ["Pelangi", "Estunice", "Batik", "Banci Batik", "Boot", "Jumbo 31"])
        self.assertEqual(rows["products"][1]["sheets"][0]["out"], "1")
        for bad in (None, {"products": "x"}, {"products": [{"name_text": "", "sheets": []}]},
                    {"products": [{"name_text": "A", "sheets": "x"}]}):
            with self.assertRaises(ValueError):
                rows_from_reading(bad)
        with self.assertRaises(TooManyItems):
            rows_from_reading({"products": [{"name_text": "A", "size_text": "", "sheets": []}] * 31})

    def test_sheets_match_by_size_either_way_and_say_why_not(self):
        sheets = stock_sheets(FakeTx(self.store).active_materials())
        read = [_sheet(one) for one in (
            sheet("510x920"), sheet("117,5x525"), sheet("540x480"), sheet("700x565"),
            sheet("700x565", grammage="k150 / m125/m125"), sheet("700x565", category="SF"), sheet("besar"))]
        results = [match_sheet(one, sheets) for one in read]
        self.assertEqual(results[0], (EF_A, None))
        self.assertIn("di stok ada 1175x525", results[1][1])
        self.assertEqual(results[2], (None, "lembar 540x480 belum ada di stok"))
        self.assertIn("ada 2 di stok", results[3][1])
        self.assertEqual(results[4], (EF_D2, None))
        self.assertIn("belum ada di stok", results[5][1])
        self.assertIn("tidak terbaca", results[6][1])

    def test_drafts_never_change_an_existing_product(self):
        self.store["products"]["p1"] = {"name": "Pelangi", "active": True}
        found = drafts(rows_from_reading(READING), FakeTx(self.store).active_materials(), {"pelangi"})
        self.assertIn("sudah ada", found[0]["problems"][0])
        self.assertEqual(found[1]["problems"], [])
        self.assertEqual(found[1]["form"], "Produk:\nNama: Estunice\nUkuran: 27,5x15x9,5\nHarga jual: -\n"
                                           f"Bahan:\n{EF_B}; out 1")
        self.assertEqual(found[5]["problems"], ["lembarnya tidak tertulis di baris ini"])
        self.assertTrue(found[3]["form"].endswith("SH EF 540x480 ?; out 1"))

    def preview(self, actor=OWNER):
        return self.app.prepare_photo(actor, rows_from_reading(READING))

    def test_preview_lists_every_row_and_simpan_saves_only_the_complete_ones(self):
        replies = self.preview()
        forms, preview = replies[:-1], replies[-1]
        self.assertEqual([reply.text.splitlines()[1] for reply in forms],
                         ["Nama: Batik", "Nama: Banci Batik", "Nama: Boot", "Nama: Jumbo 31"])
        self.assertTrue(preview.text.startswith("Periksa produk dari foto (6 barang):\n"
                                                f"✅ Pelangi · 27x13x10 · {EF_A} out 2\n"), preview.text)
        self.assertIn("⚠️ Lembar ini tidak jelas milik barang mana: 630x550 (out 1), 720x565.", preview.text)
        self.assertIn("Kurang jelas di foto: ukuran Batik", preview.text)
        self.assertIn("Simpan menyimpan 2 produk", preview.text)
        (save, _), (cancel, _) = preview.buttons
        self.assertEqual((save, cancel), ("✅ Simpan", "❌ Batal"))
        token = preview.buttons[0][1]
        self.assertEqual(self.store["products"], {})  # nothing before Simpan
        (done,) = self.app.press(OWNER, token)
        self.assertTrue(done.text.startswith("✅ 2 produk tersimpan: Pelangi, Estunice."), done.text)
        saved = sorted((p["name"], p["size"], p["price"], p["lines"]) for p in self.store["products"].values())
        self.assertEqual(saved, [("Estunice", "27,5x15x9,5", None, [("m2", 1, None)]),
                                 ("Pelangi", "27x13x10", None, [("m1", 2, None)])])
        self.assertEqual(self.store["by"], [operator_reference(42)] * 2)
        (again,) = self.app.press(OWNER, token)
        self.assertIn("sudah tidak berlaku", again.text)

    def test_batal_expiry_strangers_and_karyawan(self):
        token = self.preview()[-1].buttons[1][1]
        self.assertEqual(self.app.press(OWNER, token)[0].text, "Dibatalkan, tidak ada yang disimpan.")
        token = self.preview()[-1].buttons[0][1]
        self.assertIn("sudah tidak berlaku", self.app.press(ADMIN, token)[0].text)
        self.now[0] = 15 * 60
        self.assertIn("lewat 15 menit", self.app.press(OWNER, token)[0].text)
        self.assertEqual(self.store["products"], {})
        self.assertEqual(self.app.prepare_photo(KARYAWAN, rows_from_reading(READING))[0].text, ONLY_DECIDERS)
        self.assertFalse(self.app.authorized(KARYAWAN))
        self.assertTrue(self.app.authorized(ADMIN))
        self.assertFalse(self.app.authorized(Actor(42, -5, "group", False)))
        self.assertIsNone(self.app.press(OWNER, "jn:" + "a" * 32))

    def test_admin_save_tells_the_owner_and_stock_changes_are_rechecked(self):
        token = self.preview(ADMIN)[-1].buttons[0][1]
        self.store["materials"]["m2"] = (EF_B, "sheet", Decimal(10), False)  # gone from stock meanwhile
        done, notice = self.app.press(ADMIN, token)
        self.assertIn("✅ 1 produk tersimpan: Pelangi.", done.text)
        self.assertIn("Tidak disimpan: Estunice: bahan", done.text)
        self.assertEqual((notice.chat_id, notice.text), (42, "ℹ️ Ani (Admin) menambah produk dari foto: Pelangi."))

    def test_a_long_list_keeps_the_preview_in_one_message_with_its_button(self):
        long_name = "Box " + "x" * 70
        reading = {"products": [{"name_text": f"{long_name} {n}", "size_text": "1" * 40,
                                 "sheets": [sheet("510x920", "2")]} for n in range(30)],
                   "loose_sheets": [], "unclear": []}
        preview = self.app.prepare_photo(OWNER, rows_from_reading(reading))[-1]
        self.assertLessEqual(len(preview.text), 4096)
        self.assertIn("barang lain", preview.text)
        self.assertIn("Simpan menyimpan 30 produk", preview.text)
        self.assertIn("✅ 30 produk tersimpan", self.app.press(OWNER, preview.buttons[0][1])[0].text)

    def test_a_failed_save_keeps_the_draft_for_another_press(self):
        token = self.preview()[-1].buttons[0][1]
        broken = [True]
        save = FakeTx.save_product

        def failing(tx, *args, **kwargs):
            if broken[0]:
                raise RuntimeError("database down")
            return save(tx, *args, **kwargs)

        FakeTx.save_product = failing
        self.addCleanup(setattr, FakeTx, "save_product", save)
        with self.assertRaises(RuntimeError):
            self.app.press(OWNER, token)
        broken[0] = False
        self.assertIn("2 produk tersimpan", self.app.press(OWNER, token)[0].text)

    def test_a_row_with_too_many_sheets_is_refused_not_cut(self):
        reading = {"products": [{"name_text": "Besar", "size_text": "",
                                 "sheets": [sheet("510x920", "1")] * 21}], "loose_sheets": [], "unclear": []}
        (found,) = drafts(rows_from_reading(reading), FakeTx(self.store).active_materials(), set())
        self.assertIn("lebih dari 20 lembar; tulis lewat form", found["problems"])

    def test_no_button_without_a_complete_product(self):
        reading = {"products": [{"name_text": "Jumbo 31", "size_text": "", "sheets": []}],
                   "loose_sheets": [], "unclear": []}
        replies = self.app.prepare_photo(OWNER, rows_from_reading(reading))
        self.assertIn("tidak ada tombol Simpan", replies[-1].text)
        self.assertFalse(replies[-1].buttons)


class ReadingInstructionTests(unittest.TestCase):
    def test_no_real_names_for_the_ai_to_copy(self):
        # Owner 2026-12-21: a photo the local AI could not read came back with the instructions' example
        # product name. The readers' instructions hold no product or customer names any more.
        from core.app.product_photo import PRODUCT_READING_INSTRUCTIONS
        from core.app.sales_photo import SALES_READING_INSTRUCTIONS
        for text in (PRODUCT_READING_INSTRUCTIONS, SALES_READING_INSTRUCTIONS):
            for name in ("Banci", "Batik", "Irfan", "Daleman", "Pelangi"):
                self.assertNotIn(name, text)
            self.assertIn("never from these instructions", text)


if __name__ == "__main__":
    unittest.main()
