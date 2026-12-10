from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import unittest

from core.app.business_members import Reply
from core.app.customer_registration import Actor
from core.app.goods_receipt import operator_reference
from core.app.stock_count import (
    CHANGED, EDITED, INVALID, PRODUCTS_CHANGED, StockCount, input_kind, parse_counts,
)

OWNER = Actor(42, 42, "private", False)
KARYAWAN = Actor(7, 7, "private", False)
ADMIN = Actor(8, 8, "private", False)
START = datetime(2026, 12, 5, tzinfo=timezone.utc)


class FakeTx:
    def __init__(self, store):
        self.s = store

    def owner(self):
        return self.s["owner"]

    def active_member(self, user_id):
        return self.s["members"].get(user_id)

    def clock(self):
        return self.s["now"]

    def active_materials(self):
        return sorted(((i, n, u, q) for i, (n, u, q, active) in self.s["materials"].items() if active),
                      key=lambda m: (m[1].lower(), m[2]))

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

    def count_draft_by_message(self, owner_id, message_id):
        return next((r for r in self.s["drafts"] if (r["owner_id"], r["message_id"]) == (owner_id, message_id)), None)

    def cancel_count_draft(self, token):
        row = self.count_draft(token)
        if row["state"] == "pending":
            row["state"] = "superseded"

    def minimums(self):
        return [(i, n, u, q, self.s["minimums"][i]) for i, (n, u, q, active) in sorted(self.s["materials"].items())
                if active and i in self.s.get("minimums", {})]

    def lock_stock(self, ids):
        return {i: q for i, (n, u, q, active) in self.s["materials"].items() if i in ids and active}

    def product_stock_ready(self):
        return self.s.get("products_ready", False)

    def product_stock(self):
        return sorted(((i, n, None, q, None) for i, (n, q) in self.s.get("products", {}).items()),
                      key=lambda p: p[1].lower())

    def lock_product_stock(self, ids):
        return {i: q for i, (n, q) in self.s["products"].items() if i in ids}

    def post_count(self, row, reference):
        self.s["posted"].append((row["snapshot"]["lines"], reference))
        for line in row["snapshot"]["lines"]:
            if "product_id" in line:
                self.s["products"][line["product_id"]] = (line["name"], int(line["counted"]))
                continue
            name, unit, _, active = self.s["materials"][line["material_id"]]
            self.s["materials"][line["material_id"]] = (name, unit, Decimal(line["counted"]), active)
        return "count-%d" % len(self.s["posted"])

    def consume_count(self, token, count_id):
        row = self.count_draft(token)
        row.update(state="consumed", count_id=count_id)


FORM = "Sisa bahan:\nSH EF 1200x1020: 2.500 lembar\nLem: 12,5\nBenang:\n"


class StockCountTests(unittest.TestCase):
    def setUp(self):
        self.store = {"owner": (42, True), "now": START, "drafts": [], "posted": [],
                      "members": {7: ("karyawan", "Budi"), 8: ("admin", "Ani")},
                      "materials": {"m1": ("SH EF 1200x1020", "sheet", Decimal("3138"), True),
                                    "m2": ("Lem", "kg", Decimal("10"), True),
                                    "m3": ("Benang", "roll", Decimal("4"), True),
                                    "m4": ("Lama", "kg", Decimal("1"), False)}}

        @contextmanager
        def transactions():
            yield FakeTx(self.store)

        self.app = StockCount(transactions)

    def preview(self, actor=OWNER, message_id=5, form=FORM):
        replies = self.app.handle(actor, message_id, form)
        return replies[0]

    def save(self, actor=OWNER, message_id=5, form=FORM):
        preview = self.preview(actor, message_id, form)
        return preview, self.app.press(actor, preview.buttons[0][1])

    def test_commands(self):
        self.assertEqual(input_kind(" Sisa  Bahan "), "start")
        self.assertEqual(input_kind("batal sisa"), "cancel")
        self.assertEqual(input_kind("\n sisa bahan: \nLem: 1"), "form")
        for text in ("stok", "Supplier: A", "sisa", None):
            self.assertIsNone(input_kind(text))
        self.assertIsNone(self.app.handle(OWNER, 1, "stok"))
        self.assertIsNone(self.app.press(OWNER, "bm:" + "a" * 48))

    def test_start_sends_help_and_a_form_of_active_materials(self):
        help_text, form = self.app.handle(KARYAWAN, 1, "sisa bahan")
        self.assertIn("Cara melaporkan sisa bahan", help_text.text)
        self.assertEqual(form.text, "Sisa bahan:\nBenang: 4 roll\nLem: 10 kg\nSH EF 1200x1020: 3.138 lembar")
        self.store["materials"] = {}
        self.assertIn("Belum ada bahan", self.app.handle(OWNER, 2, "sisa bahan")[0].text)

    def test_parse_counts(self):
        materials = FakeTx(self.store).active_materials()
        self.assertEqual(parse_counts(FORM, materials), {"m1": Decimal("2500"), "m2": Decimal("12.5")})
        self.assertEqual(parse_counts("Sisa bahan:\nlem : 0\nbenang: -", materials), {"m2": Decimal(0)})
        for bad in ("Sisa bahan:\nTidak Ada: 1", "Sisa bahan:\nLem: 1\nlem: 2", "Sisa bahan:\nSH EF 1200x1020: 2,5",
                    "Sisa bahan:\nLem: 1 lembar", "Sisa bahan:\nLem 1", "Sisa bahan:\nLama: 1",
                    "Sisa bahan:\nBenang:", "Lem: 1", "Sisa bahan:\nLem: banyak"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse_counts(bad, materials)

    def test_preview_shows_usage_and_surplus_then_saves(self):
        preview = self.preview()
        self.assertEqual(preview.text, "Periksa sisa bahan:\n"
                                       "- Lem: 10 kg → 12,5 kg (selisih lebih 2,5 kg, mohon dicek)\n"
                                       "- SH EF 1200x1020: 3.138 lembar → 2.500 lembar (terpakai 638 lembar)\n"
                                       "Berlaku 10 menit. Setelah Simpan, stok menjadi angka sisa ini.")
        self.assertEqual(preview.buttons[1], ("❌ Batal", "sbx:" + preview.buttons[0][1][3:]))
        self.assertEqual(self.store["posted"], [])
        (saved,) = self.app.press(OWNER, preview.buttons[0][1])
        self.assertTrue(saved.text.startswith("Sisa bahan tersimpan; stok sudah diperbarui.\n- Lem"))
        self.assertEqual(self.store["materials"]["m1"][2], Decimal(2500))
        self.assertEqual(self.store["posted"][0][1], operator_reference(42))
        self.assertIn("sudah tersimpan", self.app.press(OWNER, preview.buttons[0][1])[0].text)
        self.assertEqual(len(self.store["posted"]), 1)

    def test_saved_count_names_counted_materials_now_low(self):
        self.store["minimums"] = {"m1": Decimal(3000), "m2": Decimal(20), "m3": Decimal(5)}
        _, (saved,) = self.save()
        self.assertNotIn("menipis", saved.text)  # minimums off
        self.app = StockCount(self.app._transactions, minimums=True)
        _, replies = self.save(KARYAWAN, 6, "Sisa bahan:\nSH EF 1200x1020: 2.000\nLem: 25")
        low = ("\n⚠️ Stok menipis (di bawah atau sama dengan batas):\n"
               "- SH EF 1200x1020: stok 2.000 lembar (batas 3.000 lembar)\n")
        # Benang (4 of 5) is low too, but was not counted.
        self.assertIn(low + "Ketik stok", replies[0].text)
        self.assertTrue(replies[1].text.endswith(low.rstrip("\n")))
        self.assertEqual([r.chat_id for r in replies], [7, 42])

    def test_karyawan_saves_and_the_owner_is_told_with_surplus_warning(self):
        _, replies = self.save(KARYAWAN)
        self.assertEqual([r.chat_id for r in replies], [7, 42])
        self.assertTrue(replies[1].text.startswith("ℹ️ Budi (Karyawan) melaporkan sisa bahan.\n"))
        self.assertIn("Ada selisih lebih", replies[1].text)
        _, replies = self.save(ADMIN, form="Sisa bahan:\nBenang: 3")
        self.assertNotIn("selisih lebih", replies[1].text)

    def test_stock_changed_after_preview_is_refused(self):
        preview = self.preview()
        name, unit, _, active = self.store["materials"]["m1"]
        self.store["materials"]["m1"] = (name, unit, Decimal(4000), active)  # a receipt meanwhile
        self.assertEqual(self.app.press(OWNER, preview.buttons[0][1]), [Reply(42, CHANGED)])
        self.assertEqual(self.store["posted"], [])
        self.assertEqual(self.store["drafts"][0]["state"], "superseded")

    def test_expired_cancelled_foreign_and_stale_previews(self):
        preview = self.preview()
        self.assertEqual(self.app.press(KARYAWAN, preview.buttons[0][1]), [Reply(7, "Konfirmasi tidak valid.")])
        self.assertIn("Form lama", self.app.handle(OWNER, 4, FORM)[0].text)
        self.store["now"] += timedelta(minutes=10)
        self.assertIn("tidak berlaku", self.app.press(OWNER, preview.buttons[0][1])[0].text)
        self.store["now"] = START
        preview = self.preview(message_id=6)
        self.assertEqual(self.app.press(OWNER, preview.buttons[1][1]), [Reply(42, "Laporan sisa bahan dibatalkan.")])
        self.assertIn("tidak berlaku", self.app.press(OWNER, preview.buttons[0][1])[0].text)
        self.assertEqual(self.store["posted"], [])
        self.assertEqual(self.app.handle(OWNER, 7, "batal sisa"), [Reply(42, "Laporan sisa bahan dibatalkan.")])

    def test_an_old_previews_cancel_does_not_cancel_the_newer_form(self):
        old = self.preview(message_id=5)
        new = self.preview(message_id=6)
        self.assertEqual(self.app.press(OWNER, old.buttons[1][1])[0].text, "Pratinjau ini sudah tidak berlaku.")
        self.assertEqual(self.app.press(KARYAWAN, new.buttons[1][1])[0].text, "Konfirmasi tidak valid.")
        self.assertTrue(self.app.press(OWNER, new.buttons[0][1])[0].text.startswith("Sisa bahan tersimpan"))
        self.assertIn("tidak bisa dibatalkan", self.app.press(OWNER, new.buttons[1][1])[0].text)

    def test_editing_the_form_cancels_its_preview(self):
        preview = self.preview(message_id=5)
        self.assertIsNone(self.app.invalidate_edit(OWNER, 4))  # not a count form
        self.assertIsNone(self.app.invalidate_edit(KARYAWAN, 5))  # someone else's message id
        self.assertEqual(self.app.invalidate_edit(OWNER, 5), [Reply(42, EDITED)])
        self.assertIn("tidak berlaku", self.app.press(OWNER, preview.buttons[0][1])[0].text)
        self.assertEqual(self.store["posted"], [])
        _, saved = self.save(message_id=8)
        self.assertIn("sudah tersimpan", self.app.invalidate_edit(OWNER, 8)[0].text)
        self.assertIsNone(self.app.invalidate_edit(Actor(42, -100, "group", False), 8))

    def test_long_names_stay_within_one_telegram_message(self):
        self.store["materials"] = {f"m{i}": (f"{i:02d} " + "Bahan panjang sekali " * 4, "kg", Decimal(1000 + i), True)
                                   for i in range(60)}
        replies = self.app.handle(OWNER, 1, "sisa bahan")
        form = replies[1].text
        self.assertLessEqual(len(form), 3300)
        self.assertIn("bahan lain yang tidak muat", replies[2].text)
        shown = form.count("\n")
        self.assertEqual(replies[2].text.split()[1], str(60 - shown))
        everything = "Sisa bahan:\n" + "\n".join(f"{n.strip()}: 1" for n, *_ in self.store["materials"].values())
        self.assertRaises(ValueError, parse_counts, everything, FakeTx(self.store).active_materials())  # too long
        part = "Sisa bahan:\n" + "\n".join(f"{n.strip()}: 1" for n, *_ in list(self.store["materials"].values())[:40])
        (preview,) = self.app.handle(OWNER, 2, part)
        self.assertLessEqual(len(preview.text), 4096)
        self.assertIn("bahan lain (ikut disimpan)", preview.text)
        saved = self.app.press(OWNER, preview.buttons[0][1])
        self.assertEqual(len(self.store["posted"][0][0]), 40)
        self.assertTrue(all(len(reply.text) <= 4096 for reply in saved))

    def test_invalid_form_and_access(self):
        self.assertEqual(self.app.handle(OWNER, 5, "Sisa bahan:\nTidak Ada: 1"), [Reply(42, INVALID)])
        self.assertEqual(self.app.handle(Actor(5, 5, "private", False), 1, "sisa bahan"), [Reply(5, "Akses ditolak.")])
        self.assertEqual(self.app.handle(Actor(42, -100, "group", False), 1, "sisa bahan"), [Reply(-100, "Akses ditolak.")])
        self.store["owner"] = (42, False)
        self.assertEqual(self.app.handle(KARYAWAN, 1, "sisa bahan"), [Reply(7, "Akses ditolak.")])

    def test_buttons_fit_telegram(self):
        for _, data in self.preview().buttons:
            self.assertLessEqual(len(data.encode()), 64)


class UpdateStockTests(StockCountTests):
    """Stok barang jadi (No 10a): one form for products and materials."""

    def setUp(self):
        super().setUp()
        self.store.update(products_ready=True, products={"p1": ("Box Nasi", 1500), "p2": ("Lem", 3)})

        @contextmanager
        def transactions():
            yield FakeTx(self.store)

        self.app = StockCount(transactions, products=True)

    def test_update_stok_form_lists_products_then_materials(self):
        self.assertEqual(input_kind("update  stok"), "update")
        self.assertTrue(self.app.handle(OWNER, 1, "sisa bahan")[1].text.startswith("Sisa bahan:\nBenang"))
        self.assertEqual(input_kind("Update stok:\nBox Nasi: 1"), "form")
        help_text, form = (reply.text for reply in self.app.handle(OWNER, 1, "update stok"))
        self.assertTrue(help_text.startswith("Cara update stok barang jadi dan bahan"))
        self.assertEqual(form, "Update stok:\nBarang jadi:\nBox Nasi: 1.500 pcs\nLem: 3 pcs\nBahan:\n"
                               "Benang: 4 roll\nLem: 10 kg\nSH EF 1200x1020: 3.138 lembar")
        self.store["products_ready"] = False
        self.assertTrue(self.app.handle(OWNER, 2, "update stok")[1].text.startswith("Sisa bahan:\n"))

    def test_products_and_materials_are_saved_together(self):
        form = "Update stok:\nBarang jadi:\nBox Nasi: 1.200 pcs\nLem: 5\nBahan:\nLem: 8 kg\nBenang:"
        preview, (saved,) = self.save(form=form)
        self.assertEqual(preview.text, "Periksa update stok:\n- Box Nasi: 1.500 pcs → 1.200 pcs (berkurang 300 pcs)\n"
                                       "- Lem: 3 pcs → 5 pcs (bertambah 2 pcs, mohon dicek)\n"
                                       "- Lem: 10 kg → 8 kg (terpakai 2 kg)\n"
                                       "Berlaku 10 menit. Setelah Simpan, stok menjadi angka sisa ini.")
        self.assertTrue(saved.text.startswith("Update stok tersimpan; stok sudah diperbarui.\n"))
        self.assertTrue(saved.text.endswith("Ketik stok barang atau stok untuk melihat stok."))
        self.assertEqual(self.store["products"], {"p1": ("Box Nasi", 1200), "p2": ("Lem", 5)})
        self.assertEqual(self.store["materials"]["m2"][2], Decimal(8))

    def test_without_sections_a_name_is_a_material_first(self):
        preview = self.preview(form="Sisa bahan:\nLem: 9\nBox Nasi: 1.000")
        self.assertIn("- Lem: 10 kg → 9 kg", preview.text)
        self.assertIn("- Box Nasi: 1.500 pcs → 1.000 pcs (berkurang 500 pcs)", preview.text)

    def test_a_karyawan_update_tells_the_owner(self):
        _, (saved, notice) = self.save(KARYAWAN, form="Update stok:\nBarang jadi:\nBox Nasi: 1.600")
        self.assertEqual(notice.chat_id, 42)
        self.assertTrue(notice.text.startswith("ℹ️ Budi (Karyawan) melaporkan update stok.\n- Box Nasi"))

    def test_a_product_changed_after_the_preview_is_refused(self):
        preview = self.preview(form="Update stok:\nBarang jadi:\nBox Nasi: 1.000")
        self.store["products"]["p1"] = ("Box Nasi", 2000)  # production recorded meanwhile
        self.assertEqual([r.text for r in self.app.press(OWNER, preview.buttons[0][1])], [PRODUCTS_CHANGED])
        self.assertEqual(self.store["posted"], [])

    def test_bad_product_lines(self):
        for form in ("Update stok:\nBarang jadi:\nKardus: 1", "Update stok:\nBarang jadi:\nBox Nasi: 1,5",
                     "Update stok:\nBarang jadi:\nBox Nasi: 1 kg", "Update stok:\nBox Nasi: 1\nBox Nasi: 2"):
            with self.subTest(form=form):
                self.assertEqual(self.preview(form=form).text, INVALID)


    def test_products_may_be_counted_in_kodi(self):
        preview = self.preview(form="Update stok:\nBarang jadi:\nBox Nasi: 70 kodi\nLem: 0")
        self.assertIn("- Box Nasi: 1.500 pcs → 1.400 pcs (berkurang 100 pcs)", preview.text)
        self.assertIn("- Lem: 3 pcs → 0 pcs", preview.text)


if __name__ == "__main__":
    unittest.main()
