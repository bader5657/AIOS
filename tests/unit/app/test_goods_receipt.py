from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import re
import unittest
from uuid import UUID, uuid4

from core.app.customer_registration import Actor
from core.app.goods_receipt import GoodsReceipt, operator_reference

OWNER = Actor(42, 42, "private", False)
FORM = "Supplier: Suplier Box\nBarang:\nLem Pelangi; 200 kg; 31.000; 40 coli\nKertas; 10 lembar"


class FakeTx:
    def __init__(self, store):
        self.s = store

    def owner(self):
        return self.s["owner"]

    def active_member(self, user_id):
        return self.s.get("members", {}).get(user_id)

    def clock(self):
        return self.s["now"]

    def last_message_id(self, owner_id):
        return max((r["message_id"] for r in self.s["rows"] if r["owner_id"] == owner_id), default=0)

    def supersede_pending(self, owner_id):
        for r in self.s["rows"]:
            if r["owner_id"] == owner_id and r["state"] == "pending":
                r["state"] = "superseded"

    def by_message(self, owner_id, message_id):
        return next((r for r in self.s["rows"] if (r["owner_id"], r["message_id"]) == (owner_id, message_id)), None)

    def by_token(self, token):
        return next((r for r in self.s["rows"] if r["token"] == token), None)

    def add_confirmation(self, row):
        self.s["rows"].append(dict(row))

    def material_state(self, name, unit):
        key = (name.lower(), unit)
        if key not in self.s["stock"]:
            return None
        return key not in self.s.get("inactive", set())

    def stock(self):
        return [(self.s["names"][key], qty, key[1]) for key, qty in sorted(self.s["stock"].items())]

    def post_receipt(self, row, reference):
        if self.s.get("fail"):
            raise RuntimeError("injected")
        self.s["posted"].append((row["token"], reference))
        for item in row["snapshot"]["items"]:
            key = (item["name"].lower(), item["unit"])
            self.s["names"].setdefault(key, item["name"])
            self.s["stock"][key] = self.s["stock"].get(key, Decimal(0)) + Decimal(item["qty"])
        return uuid4()

    def consume(self, token, receipt_id):
        row = self.by_token(token)
        row["state"], row["receipt_id"] = "consumed", receipt_id


class GoodsReceiptTests(unittest.TestCase):
    def setUp(self):
        self.store = {"owner": (42, True), "now": datetime(2026, 12, 5, tzinfo=timezone.utc),
                      "rows": [], "stock": {}, "names": {}, "posted": []}

        @contextmanager
        def transactions():
            yield FakeTx(self.store)

        self.app = GoodsReceipt(transactions)

    def token(self, reply):
        return re.search(r"konfirmasi_barang ([0-9a-f]{48})$", reply).group(1)

    def test_inactive_material_is_refused_before_preview(self):
        self.store["stock"][("lem", "kg")] = Decimal(5)
        self.store["names"][("lem", "kg")] = "Lem"
        self.store["inactive"] = {("lem", "kg")}
        reply = self.app.handle(OWNER, 1, "Supplier: A\nBarang:\nLem; 1 kg")
        self.assertIn("dinonaktifkan", reply)
        self.assertNotIn("konfirmasi_barang", reply)
        self.assertEqual(self.store["rows"], [])

    def test_stock_reply_stays_within_telegram_limit(self):
        for number in range(200):
            key = (f"bahan {number:03d} " + "x" * 70, "kg")
            self.store["stock"][key] = Decimal(number + 1)
            self.store["names"][key] = key[0]
        reply = self.app.handle(OWNER, 1, "stok")
        self.assertLessEqual(len(reply), 4096)
        self.assertRegex(reply, r"\.\.\. dan [0-9]+ bahan lain$")

    def test_quiet_edit_only_answers_for_a_stored_draft(self):
        self.app.handle(OWNER, 5, "Supplier: A\nBarang:\nLem; 1 kg")
        self.assertIsNone(self.app.invalidate_edit(OWNER, 4, True))
        self.assertIsNone(self.app.invalidate_edit(Actor(7, 7, "private", False), 5, True))
        self.assertEqual(self.store["rows"][0]["state"], "pending")
        self.assertIn("dibatalkan", self.app.invalidate_edit(OWNER, 5, True))
        self.assertEqual(self.store["rows"][0]["state"], "superseded")

    def test_start_shows_help_and_form(self):
        reply = self.app.handle(OWNER, 1, "catat barang masuk")
        self.assertIn("Masukkan barang masuk:", reply)
        self.assertIn("Lem Pelangi; 200 kg", reply)

    def test_preview_then_confirm_posts_once_and_retry_is_stable(self):
        preview = self.app.handle(OWNER, 1, FORM)
        self.assertIn('1. "Lem Pelangi" — 200 kg (40 coli @ 5 kg) × Rp31.000 = Rp6.200.000 [bahan baru]', preview)
        self.assertIn('2. "Kertas" — 10 lembar [bahan baru]', preview)
        self.assertIn("Total: Rp6.200.000 (sebagian tanpa harga)", preview)
        self.assertEqual(self.store["posted"], [])
        token = self.token(preview)
        first = self.app.handle(OWNER, 2, "konfirmasi_barang " + token)
        again = self.app.handle(OWNER, 3, "konfirmasi_barang " + token)
        self.assertIn("stok bertambah", first)
        self.assertEqual(first, again)
        self.assertEqual(len(self.store["posted"]), 1)
        self.assertEqual(self.store["stock"][("lem pelangi", "kg")], Decimal(200))
        stock = self.app.handle(OWNER, 4, "stok")
        self.assertIn("- Kertas: 10 lembar", stock)
        self.assertIn("- Lem Pelangi: 200 kg", stock)
        # Known material is no longer marked new.
        self.assertNotIn("[bahan baru]", self.app.handle(OWNER, 5, "Supplier: X\nBarang:\nlem pelangi; 1 kg"))

    def test_operator_reference_matches_migration_0005_pattern(self):
        reference = operator_reference(42)
        self.assertRegex(reference, r"^operator:[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
        self.assertEqual(reference, operator_reference(42))
        self.assertNotEqual(reference, operator_reference(43))
        UUID(reference.partition(":")[2])

    def test_newer_draft_or_cancel_supersedes_pending(self):
        old = self.token(self.app.handle(OWNER, 1, FORM))
        self.app.handle(OWNER, 2, "Supplier: B\nBarang:\nLem; 1 kg")
        self.assertIn("tidak berlaku", self.app.handle(OWNER, 3, "konfirmasi_barang " + old))
        newer = self.token(self.app.handle(OWNER, 4, FORM))
        self.assertEqual(self.app.handle(OWNER, 5, "batal barang"), "Draft barang masuk dibatalkan.")
        self.assertIn("tidak berlaku", self.app.handle(OWNER, 6, "konfirmasi_barang " + newer))
        self.assertEqual(self.store["posted"], [])

    def test_invalid_replacement_cancels_pending_and_shows_template(self):
        token = self.token(self.app.handle(OWNER, 1, FORM))
        reply = self.app.handle(OWNER, 2, "Supplier: A\nBarang:\nLem; 1 liter")
        self.assertIn("tidak valid", reply)
        self.assertIn("Masukkan barang masuk:", reply)
        self.assertIn("tidak berlaku", self.app.handle(OWNER, 3, "konfirmasi_barang " + token))

    def test_stale_and_retried_draft_messages(self):
        reply = self.app.handle(OWNER, 5, FORM)
        self.assertEqual(self.app.handle(OWNER, 5, FORM), reply)  # Telegram retry
        self.assertIn("Draft lama", self.app.handle(OWNER, 4, FORM))
        self.assertEqual(len(self.store["rows"]), 1)

    def test_expired_confirmation_does_not_post(self):
        token = self.token(self.app.handle(OWNER, 1, FORM))
        self.store["now"] += timedelta(minutes=10)
        self.assertIn("kedaluwarsa", self.app.handle(OWNER, 2, "konfirmasi_barang " + token))
        self.assertEqual(self.store["posted"], [])

    def test_failed_posting_leaves_confirmation_pending_for_retry(self):
        token = self.token(self.app.handle(OWNER, 1, FORM))
        self.store["fail"] = True
        with self.assertRaises(RuntimeError):
            self.app.handle(OWNER, 2, "konfirmasi_barang " + token)
        self.store["fail"] = False
        self.assertIn("stok bertambah", self.app.handle(OWNER, 3, "konfirmasi_barang " + token))

    def test_access_is_denied_to_anyone_but_the_active_owner_in_private_chat(self):
        token = self.token(self.app.handle(OWNER, 1, FORM))
        denied = (
            (Actor(43, 43, "private", False), "stok"),
            (Actor(42, -100, "group", False), "stok"),
            (Actor(42, 42, "private", True), "stok"),
            (Actor(43, 43, "private", False), "konfirmasi_barang " + token),
        )
        for actor, text in denied:
            with self.subTest(actor=actor):
                self.assertEqual(self.app.handle(actor, 9, text), "Akses ditolak.")
        self.store["owner"] = (42, False)
        self.assertEqual(self.app.handle(OWNER, 10, "stok"), "Akses ditolak.")
        self.assertEqual(self.store["posted"], [])

    def test_confirmation_must_follow_its_draft_and_be_well_formed(self):
        token = self.token(self.app.handle(OWNER, 5, FORM))
        self.assertEqual(self.app.handle(OWNER, 5, "konfirmasi_barang " + token), "Akses ditolak.")
        self.assertEqual(self.app.handle(OWNER, 6, "konfirmasi_barang xyz"), "Konfirmasi tidak valid.")
        self.assertEqual(self.app.handle(OWNER, 6, "konfirmasi_barang " + "0" * 48), "Konfirmasi tidak valid.")

    def test_edit_of_latest_draft_cancels_it(self):
        token = self.token(self.app.handle(OWNER, 1, FORM))
        self.assertIn("Edit tidak disimpan", self.app.invalidate_edit(OWNER, 1))
        self.assertIn("tidak berlaku", self.app.handle(OWNER, 2, "konfirmasi_barang " + token))

    def test_unrelated_text_is_not_handled(self):
        self.assertIsNone(self.app.handle(OWNER, 1, "halo"))
        self.assertIn("kosong", self.app.handle(OWNER, 1, "stok"))



class GoodsReceiptMemberTests(unittest.TestCase):
    def setUp(self):
        self.store = {"owner": (42, True), "now": datetime(2026, 12, 5, tzinfo=timezone.utc),
                      "rows": [], "stock": {}, "names": {}, "posted": [],
                      "members": {7: ("karyawan", "Budi"), 8: ("admin", "Ani")}}

        @contextmanager
        def transactions():
            yield FakeTx(self.store)

        self.app = GoodsReceipt(transactions)

    def save(self, actor, first=1):
        token = re.search(r"konfirmasi_barang ([0-9a-f]{48})$", self.app.handle(actor, first, FORM)).group(1)
        return self.app.handle(actor, first + 1, "konfirmasi_barang " + token)

    def test_karyawan_and_admin_save_and_the_owner_is_told(self):
        for actor, label in ((Actor(7, 7, "private", False), "Budi (Karyawan)"),
                             (Actor(8, 8, "private", False), "Ani (Admin)")):
            reply = self.save(actor)
            self.assertIn("Barang masuk tersimpan", reply)
            chat, text = reply.notice
            self.assertEqual(chat, 42)
            self.assertTrue(text.startswith(f"ℹ️ {label} mencatat barang masuk."))
            self.assertIn("Supplier: Suplier Box — 2 barang.", text)
        self.assertEqual([r for _, r in self.store["posted"]], [operator_reference(7), operator_reference(8)])

    def test_owner_saves_without_a_notice_and_repeats_are_not_announced(self):
        self.assertIsNone(getattr(self.save(OWNER), "notice", None))
        worker = Actor(7, 7, "private", False)
        reply = self.app.handle(worker, 1, FORM)
        token = re.search(r"konfirmasi_barang ([0-9a-f]{48})$", reply).group(1)
        self.assertIsNotNone(self.app.handle(worker, 2, "konfirmasi_barang " + token).notice)
        self.assertIsNone(getattr(self.app.handle(worker, 3, "konfirmasi_barang " + token), "notice", None))

    def test_members_use_stock_start_and_photo_check(self):
        worker = Actor(7, 7, "private", False)
        self.assertIn("Stok masih kosong", self.app.handle(worker, 1, "stok"))
        self.assertIn("Supplier:", self.app.handle(worker, 2, "catat barang masuk"))
        self.assertTrue(self.app.authorized(worker, 3))

    def test_a_member_cannot_press_someone_elses_preview(self):
        token = re.search(r"konfirmasi_barang ([0-9a-f]{48})$", self.app.handle(OWNER, 1, FORM)).group(1)
        self.assertEqual(self.app.handle(Actor(7, 7, "private", False), 2, "konfirmasi_barang " + token),
                         "Akses ditolak.")
        self.assertEqual(self.store["posted"], [])

    def test_unknown_role_or_inactive_owner_denies_members(self):
        self.store["members"][9] = ("owner", "Palsu")
        self.assertEqual(self.app.handle(Actor(9, 9, "private", False), 1, "stok"), "Akses ditolak.")
        self.store["owner"] = (42, False)
        self.assertEqual(self.app.handle(Actor(7, 7, "private", False), 1, "stok"), "Akses ditolak.")
        self.assertFalse(self.app.authorized(Actor(7, 7, "private", False), 2))


if __name__ == "__main__":
    unittest.main()
