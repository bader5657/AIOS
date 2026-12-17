from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import re
import unittest
from uuid import UUID, uuid4

from core.app.customer_registration import Actor
from core.app.goods_receipt import GoodsReceipt, operator_reference
from core.app.goods_receipt_form import TEMPLATE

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

    def minimums(self):
        return [(key, self.s["names"][key], key[1], self.s["stock"][key], minimum)
                for key, minimum in sorted(self.s.get("minimums", {}).items())]

    def post_receipt(self, row, reference):
        if self.s.get("fail"):
            raise RuntimeError("injected")
        self.s["posted"].append((row["token"], reference))
        snapshot = row["snapshot"]
        self.s.setdefault("receipts", []).append(
            (snapshot["supplier"], snapshot["document_number"], snapshot["document_date"], self.s["now"]))
        for item in row["snapshot"]["items"]:
            key = (item["name"].lower(), item["unit"])
            self.s.setdefault("history", {}).setdefault(key, []).append(
                (len(self.s["posted"]), item["qty"], item["price"]))
            self.s["names"].setdefault(key, item["name"])
            self.s["stock"][key] = self.s["stock"].get(key, Decimal(0)) + Decimal(item["qty"])
        return uuid4()

    def same_document(self, supplier, number, by_list):
        from datetime import date
        rows = [(None if day is None else date.fromisoformat(day), saved, written,
                 written.lower() == supplier.lower())
                for written, other, day, saved in reversed(self.s.get("receipts", []))
                if other is not None and other.lower() == number.lower()]
        return sorted(rows, key=lambda row: not row[3])

    def material_history(self, name, unit):
        history = self.s.get("history", {}).get((" ".join(name.split()).lower(), unit), [])
        prices = [Decimal(price) for _, _, price in history if price is not None]
        per_receipt = {}
        for receipt, qty, _ in history:
            per_receipt[receipt] = per_receipt.get(receipt, Decimal(0)) + Decimal(qty)
        return prices[-1] if prices else None, max(per_receipt.values(), default=None)

    # Supplier list (migration 0013).
    @staticmethod
    def _key(name):
        return " ".join(name.split()).lower()

    def _sp(self):
        return self.s.setdefault("sp", {"suppliers": {}, "names": {}, "merged": {}, "events": []})

    def active_admins(self):
        return sorted(u for u, m in self.s.get("members", {}).items() if m[0] == "admin")

    def _name_row(self, row):
        if row is None:
            return None
        supplier = row["supplier_id"]
        return dict(row, supplier_name=None if supplier is None else self._sp()["suppliers"][supplier])

    def supplier_by_name(self, name):
        return self._name_row(self._sp()["names"].get(self._key(name)))

    def supplier_name(self, name_id):
        return self._name_row(next((r for r in self._sp()["names"].values() if r["name_id"] == name_id), None))

    def supplier(self, supplier_id):
        if supplier_id in self._sp()["merged"]:
            return None
        return self._sp()["suppliers"].get(supplier_id)

    def suppliers(self):
        return sorted(((i, n) for i, n in self._sp()["suppliers"].items() if i not in self._sp()["merged"]),
                      key=lambda p: (p[1].lower(), p[0]))

    def supplier_counts(self):
        return [(sid, name, sum(1 for r in self._sp()["names"].values() if r["supplier_id"] == sid))
                for sid, name in self.suppliers()]

    def find_supplier(self, name):
        key = self._key(name)
        for sid, current in self.suppliers():
            if current.lower() == key:
                return (sid, current)
        row = self._sp()["names"].get(key)
        if row is not None and row["supplier_id"] is not None and self.supplier(row["supplier_id"]) is not None:
            return (row["supplier_id"], self.supplier(row["supplier_id"]))
        return None

    def rename_supplier(self, supplier_id, new_name, reference):
        old = self.supplier(supplier_id)
        new = " ".join(new_name.split())
        self._sp()["suppliers"][supplier_id] = new
        self.pending_name(new)
        row = self._sp()["names"][self._key(new)]
        if row["supplier_id"] is None:
            row.update(supplier_id=supplier_id, by=reference)
        self._sp()["events"].append(("rename", supplier_id, old, new, reference))
        return new

    def merge_suppliers(self, source_id, target_id, reference):
        assert self.supplier(source_id) and self.supplier(target_id) and source_id != target_id
        for row in self._sp()["names"].values():
            if row["supplier_id"] == source_id:
                row["supplier_id"] = target_id
        self._sp()["merged"][source_id] = target_id
        self._sp()["events"].append(("merge", source_id, target_id, reference))

    def pending_names(self):
        return [(r["name_id"], r["sample_name"], 1) for r in self._sp()["names"].values()
                if r["supplier_id"] is None]

    def pending_name(self, name):
        names = self._sp()["names"]
        key = self._key(name)
        if key not in names:
            names[key] = dict(name_id=len(names) + 1, sample_name=" ".join(name.split()), supplier_id=None)
        return names[key]["name_id"]

    def register_supplier(self, name, reference):
        sp = self._sp()
        supplier_id = len(sp["suppliers"]) + 1
        sp["suppliers"][supplier_id] = " ".join(name.split())
        self.pending_name(name)
        row = sp["names"][self._key(name)]
        if row["supplier_id"] is None:
            row.update(supplier_id=supplier_id, by=reference)
        return supplier_id

    def link_name(self, name_id, supplier_id, reference):
        row = next(r for r in self._sp()["names"].values() if r["name_id"] == name_id)
        assert row["supplier_id"] is None
        row.update(supplier_id=supplier_id, by=reference)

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

    def test_stock_lists_low_materials_first_when_minimums_are_on(self):
        for name, unit, qty in (("Kertas", "sheet", 400), ("Lem", "kg", 50), ("Tali", "roll", 3)):
            self.store["stock"][(name.lower(), unit)] = Decimal(qty)
            self.store["names"][(name.lower(), unit)] = name
        self.store["minimums"] = {("kertas", "sheet"): Decimal(500), ("lem", "kg"): Decimal(10),
                                  ("tali", "roll"): Decimal(3)}
        self.assertEqual(self.app.handle(OWNER, 1, "stok"),
                         "Stok bahan:\n- Kertas: 400 lembar\n- Lem: 50 kg\n- Tali: 3 roll")
        self.app = GoodsReceipt(self.app._transactions, minimums=True)
        self.assertEqual(self.app.handle(OWNER, 2, "stok"),
                         "⚠️ Stok menipis (di bawah atau sama dengan batas):\n"
                         "- Kertas: stok 400 lembar (batas 500 lembar)\n"
                         "- Tali: stok 3 roll (batas 3 roll)\n\n"
                         "Stok bahan:\n- Kertas: 400 lembar\n- Lem: 50 kg\n- Tali: 3 roll")
        for number in range(200):
            key = (f"bahan {number:03d} " + "x" * 70, "kg")
            self.store["stock"][key] = Decimal(1)
            self.store["names"][key] = key[0]
            self.store["minimums"][key] = Decimal(5)
        reply = self.app.handle(OWNER, 3, "stok")
        self.assertLessEqual(len(reply), 4096)
        self.assertRegex(reply, r"\.\.\. dan [0-9]+ bahan lain\n\nStok bahan:")

    def test_quiet_edit_only_answers_for_a_stored_draft(self):
        self.app.handle(OWNER, 5, "Supplier: A\nBarang:\nLem; 1 kg")
        self.assertIsNone(self.app.invalidate_edit(OWNER, 4, True))
        self.assertIsNone(self.app.invalidate_edit(Actor(7, 7, "private", False), 5, True))
        self.assertEqual(self.store["rows"][0]["state"], "pending")
        self.assertIn("dibatalkan", self.app.invalidate_edit(OWNER, 5, True))
        self.assertEqual(self.store["rows"][0]["state"], "superseded")

    def test_start_shows_help_and_form(self):
        reply = self.app.handle(OWNER, 1, "catat barang masuk")
        # Two messages: the cara, then the empty form alone (easy to copy).
        self.assertIn("Lem Pelangi; 200 kg", reply)
        self.assertNotIn("Masukkan barang masuk:", reply)
        self.assertEqual([(n.chat_id, n.text) for n in reply.notices], [(OWNER.chat_id, TEMPLATE)])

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

    def save(self, message_id, form):
        preview = self.app.handle(OWNER, message_id, form)
        self.app.handle(OWNER, message_id + 1, "konfirmasi_barang " + self.token(preview))
        return preview

    def test_preview_warns_about_duplicates_prices_and_quantities_but_still_saves(self):
        first = self.save(1, "Supplier: Suplier Box\nNo. Surat Jalan: SJ-01\nTanggal: 01-09-2025\nBarang:\n"
                             "Lem; 200 kg; 31.000\nKertas; 1.500 lembar; 2.500")
        self.assertNotIn("Perhatian", first)
        preview = self.app.handle(OWNER, 10, "Supplier: suplier box\nNo. Surat Jalan: sj-01\nBarang:\n"
                                             "Lem; 210 kg; 33.000\nKertas; 15.000 lembar; 25.000")
        self.assertIn("Perhatian, periksa lagi (kalau memang benar, tetap tekan Simpan):\n"
                      "⚠️ Surat jalan ganda? No. sj-01 dari supplier ini sudah tercatat (tanggal 01-09-2025).\n"
                      '⚠️ "Kertas": harga Rp25.000, terakhir Rp2.500 (naik 900%).\n'
                      '⚠️ "Kertas": 15.000 lembar, paling banyak sebelumnya 1.500 lembar.\n'
                      "Berlaku 10 menit", preview)
        self.assertNotIn('"Lem": harga', preview)  # a 6% rise is ordinary
        self.app.handle(OWNER, 11, "konfirmasi_barang " + self.token(preview))
        self.assertEqual(len(self.store["posted"]), 2)  # a warning never blocks Simpan
        # The new price is the reference now; a drop beyond 20% is told too.
        preview = self.app.handle(OWNER, 20, "Supplier: Lain\nNo. Surat Jalan: SJ-01\nBarang:\nKertas; 10 lembar; 19.000")
        # Same number from another spelling or supplier: still worth a look (6c).
        self.assertIn('⚠️ Surat jalan ganda? No. SJ-01 dari "Suplier Box" sudah tercatat (tanggal 01-09-2025).',
                      preview)
        self.assertIn("terakhir Rp25.000 (turun 24%)", preview)
        self.assertNotIn("paling banyak", preview)

    def test_quantity_compares_whole_receipts_and_warnings_fit_one_message(self):
        self.save(1, "Supplier: A\nBarang:\nKertas; 6.072 lembar\nKertas; 10.500 lembar")
        self.assertNotIn("paling banyak", self.app.handle(OWNER, 10, "Supplier: A\nBarang:\nKertas; 40.000 lembar"))
        preview = self.app.handle(OWNER, 11, "Supplier: A\nBarang:\nKertas; 30.000 lembar\nKertas; 30.000 lembar")
        self.assertEqual(preview.count("paling banyak"), 1)
        self.assertIn('"Kertas": 60.000 lembar, paling banyak sebelumnya 16.572 lembar.', preview)
        names = [f"Bahan {n:02d} " + "panjang " * 5 for n in range(20)]
        self.save(20, "Supplier: A\nNo. Surat Jalan: X\nBarang:\n" + "\n".join(f"{n}; 1 kg; 100" for n in names))
        for extra in range(5):  # more earlier notes with the same number
            self.save(30 + 2 * extra, "Supplier: A\nNo. Surat Jalan: X\nBarang:\nLem; 1 kg")
        preview = self.app.handle(OWNER, 50, "Supplier: A\nNo. Surat Jalan: X\nBarang:\n"
                                  + "\n".join(f"{n}; 9 kg; 900" for n in names))
        self.assertLessEqual(len(preview), 4096)
        self.assertIn("catatan lain", preview)
        self.assertRegex(preview, r"konfirmasi_barang [0-9a-f]{48}$")

    def test_missing_document_number_is_shown_as_a_dash(self):
        preview = self.app.handle(OWNER, 1, "Supplier: A\nBarang:\nLem; 1 kg")
        self.assertIn("No. Surat Jalan: -\n", preview)
        self.assertNotIn("null", preview)

    def test_no_warnings_for_new_materials_or_missing_numbers(self):
        self.save(1, "Supplier: A\nBarang:\nLem; 1 kg")
        preview = self.app.handle(OWNER, 10, "Supplier: A\nBarang:\nLem; 2 kg; 5.000\nBaru; 999 kg; 1")
        self.assertNotIn("Perhatian", preview)

    def test_new_sheet_that_looks_like_a_known_one_is_flagged_but_still_saves(self):
        self.save(1, "Supplier: A\nBarang:\nSH EF 630 X 560 K150/M125/M125; 100 lembar\n"
                     "SH EF 920x510 K125/M125/M125; 100 lembar")
        preview = self.app.handle(OWNER, 10, "Supplier: A\nBarang:\n"
                                  "SH EF 560 X 630 K150/M125/M125; 50 lembar\n"
                                  "SH EF 510x920 K150/M125/M125; 50 lembar\n"
                                  "SH EF 630x560 K150/M125/M125; 5 lembar\n"
                                  "SH EF 700x565 K125/M125/M125; 5 lembar")
        # A sheet written the other way round takes the known name (Owner 2026-12-10).
        self.assertIn('1. "SH EF 630x560 K150/M125/M125" — 50 lembar [tertulis: "SH EF 560x630 K150/M125/M125"]',
                      preview)
        self.assertNotIn("terbalik", preview)
        self.assertIn('⚠️ "SH EF 510x920 K150/M125/M125" bahan baru; ukuran ini sudah ada sebagai '
                      '"SH EF 920x510 K125/M125/M125". Periksa gramaturnya.', preview)
        self.assertNotIn('"SH EF 630x560 K150/M125/M125" bahan baru', preview)  # known material
        self.assertNotIn('"SH EF 700x565', preview.partition("Perhatian")[2])  # size never seen
        self.app.handle(OWNER, 11, "konfirmasi_barang " + self.token(preview))
        self.assertEqual(len(self.store["posted"]), 2)
        self.assertEqual(self.store["stock"][("sh ef 630x560 k150/m125/m125", "sheet")], 155)

    def test_sheets_are_stored_under_one_name_however_they_are_written(self):
        self.save(1, "Supplier: A\nBarang:\nSheet E Flute 700x565 K125/M125/M125; 100 lembar\n"
                     "Kertas Duplex 700x565; 10 lembar")
        self.assertEqual(sorted(self.store["names"].values()),
                         ["Kertas Duplex 700x565", "SH EF 700x565 K125/M125/M125"])
        preview = self.app.handle(OWNER, 10, "Supplier: A\nBarang:\n"
                                  "sheet e-flute 565 x 700 k125 / m125/m125; 50 lembar\n"
                                  "SH SF 900x900 WK 150/M125; 5 lembar")
        self.assertIn('1. "SH EF 700x565 K125/M125/M125" — 50 lembar '
                      '[tertulis: "sheet e-flute 565x700 k125/m125/m125"]', preview)
        self.assertIn('2. "SH SF 900x900 WK150/M125" — 5 lembar [bahan baru] [tertulis: "SH SF 900x900 WK 150/M125"]',
                      preview)
        self.app.handle(OWNER, 11, "konfirmasi_barang " + self.token(preview))
        self.assertEqual(self.store["stock"][("sh ef 700x565 k125/m125/m125", "sheet")], 150)

    def test_long_written_sheet_names_do_not_make_a_valid_form_too_large(self):
        lines = "".join(f"Sheet E Flute {700 + n}x565 K125/M125/M125 potong ulang gudang belakang; 10 lembar\n"
                        for n in range(20))
        preview = self.app.handle(OWNER, 1, "Supplier: A\nBarang:\n" + lines)
        self.assertIn("konfirmasi_barang", preview)
        self.assertIn('"SH EF 719x565 K125/M125/M125"', preview)
        self.assertIn('[tertulis: "Sheet E Flute 719x565 K125/M125/M125 po…"]', preview)
        quoted = "".join(f'Sheet E Flute {700 + n}x565 K125/M125/M125 {chr(34) * 43}; 10 lembar\n'
                         for n in range(20))
        preview = self.app.handle(OWNER, 2, "Supplier: A\nBarang:\n" + quoted)
        self.assertIn("konfirmasi_barang", preview)
        self.assertLessEqual(len(preview), 4096)
        controls = "".join(f"{chr(1) * 40} Sheet E Flute {700 + n}x565 K125/M125/M125; 10 lembar\n"
                           for n in range(20))
        preview = self.app.handle(OWNER, 3, "Supplier: A\nBarang:\n" + controls)
        self.assertIn("konfirmasi_barang", preview)
        self.assertLessEqual(len(preview), 4096)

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
        self.assertTrue(reply.startswith("Yang perlu dibetulkan: barang ke-1: jumlah '1 liter' tidak terbaca"))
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
            (notice,) = reply.notices
            chat, text = notice.chat_id, notice.text
            self.assertEqual(chat, 42)
            self.assertTrue(text.startswith(f"ℹ️ {label} mencatat barang masuk."))
            self.assertIn("Supplier: Suplier Box — 2 barang.", text)
        self.assertEqual([r for _, r in self.store["posted"]], [operator_reference(7), operator_reference(8)])

    def test_owner_saves_without_a_notice_and_repeats_are_not_announced(self):
        self.assertEqual(self.save(OWNER).notices, ())
        worker = Actor(7, 7, "private", False)
        reply = self.app.handle(worker, 1, FORM)
        token = re.search(r"konfirmasi_barang ([0-9a-f]{48})$", reply).group(1)
        self.assertEqual(len(self.app.handle(worker, 2, "konfirmasi_barang " + token).notices), 1)
        self.assertEqual(getattr(self.app.handle(worker, 3, "konfirmasi_barang " + token), "notices", ()), ())

    def test_members_use_stock_start_and_photo_check(self):
        worker = Actor(7, 7, "private", False)
        self.assertIn("Stok masih kosong", self.app.handle(worker, 1, "stok"))
        self.assertEqual([(n.chat_id, n.text) for n in self.app.handle(worker, 2, "catat barang masuk").notices],
                         [(7, TEMPLATE)])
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

    def test_owner_chat_for_system_notices_only_when_owner_is_active(self):
        self.assertEqual(self.app.owner_chat(), self.store["owner"][0])
        self.store["owner"] = (42, False)
        self.assertIsNone(self.app.owner_chat())
        self.store["owner"] = None
        self.assertIsNone(self.app.owner_chat())


KARYAWAN = Actor(7, 7, "private", False)
ADMIN = Actor(8, 8, "private", False)


class GoodsReceiptSupplierTests(unittest.TestCase):
    def setUp(self):
        self.store = {"owner": (42, True), "now": datetime(2026, 12, 5, tzinfo=timezone.utc),
                      "rows": [], "stock": {}, "names": {}, "posted": [],
                      "members": {7: ("karyawan", "Budi"), 8: ("admin", "Ani"), 9: ("admin", "Rina")}}

        @contextmanager
        def transactions():
            yield FakeTx(self.store)

        self.app = GoodsReceipt(transactions, suppliers=True)
        self.message = 0

    def form(self, supplier):
        return f"Supplier: {supplier}\nBarang:\nKertas; 10 lembar"

    def save(self, actor, supplier):
        self.message += 2
        preview = self.app.handle(actor, self.message, self.form(supplier))
        token = re.search(r"konfirmasi_barang ([0-9a-f]{48})$", preview).group(1)
        return preview, self.app.handle(actor, self.message + 1, "konfirmasi_barang " + token)

    def sp(self):
        return self.store["sp"]

    def test_off_by_default_changes_nothing(self):
        app = GoodsReceipt(lambda: None)
        self.assertFalse(app._suppliers)
        self.assertFalse(GoodsReceipt(lambda: None, suppliers="1")._suppliers)

    def test_owner_or_admin_new_name_joins_the_list_quietly(self):
        for actor, name in ((OWNER, "PT Maju Jaya"), (ADMIN, "Sinar Kertas")):
            preview, reply = self.save(actor, name)
            self.assertIn("[supplier baru, masuk daftar saat Simpan]", preview)
            self.assertNotIn("sp:", "".join(n.text for n in reply.notices))
        self.assertEqual(sorted(self.sp()["suppliers"].values()), ["PT Maju Jaya", "Sinar Kertas"])
        self.assertEqual(self.sp()["names"]["sinar kertas"]["by"], operator_reference(8))

    def test_known_spelling_counts_for_its_supplier(self):
        self.save(OWNER, "PT Maju Jaya")
        preview, reply = self.save(OWNER, "pt  MAJU jaya")
        self.assertIn('[terdaftar sebagai "PT Maju Jaya"]', preview)
        self.assertEqual(reply.notices, ())
        self.assertEqual(len(self.sp()["suppliers"]), 1)
        preview, _ = self.save(OWNER, "PT Maju Jaya")
        self.assertIn('Supplier: "PT Maju Jaya"\n', preview)

    def test_similar_name_is_asked_not_merged(self):
        self.save(OWNER, "PT Maju Jaya")
        preview, reply = self.save(ADMIN, "Maju-Jaya")
        self.assertIn("setelah Simpan Anda diminta memilih", preview)
        self.assertIn("Barang masuk tersimpan", reply)
        question = reply.notices[-1]
        self.assertEqual(question.chat_id, 8)
        self.assertIn('Supplier "Maju-Jaya" belum ada di daftar supplier.', question.text)
        self.assertEqual(question.buttons, (("➕ Supplier baru", "sp:baru:2"), ("= PT Maju Jaya", "sp:sama:2:1")))
        self.assertEqual(len(self.sp()["suppliers"]), 1)
        self.assertIsNone(self.sp()["names"]["maju-jaya"]["supplier_id"])

    def test_karyawan_never_adds_and_owner_and_admins_choose(self):
        self.save(OWNER, "PT Maju Jaya")
        preview, reply = self.save(KARYAWAN, "Toko Baru")
        self.assertIn("[belum ada di daftar supplier; Owner/Admin akan memilih]", preview)
        self.assertIn("Barang masuk tersimpan", reply)
        self.assertEqual(len(self.store["posted"]), 2)  # saved and stock posted anyway
        notice, *questions = reply.notices
        self.assertEqual(notice.chat_id, 42)
        self.assertEqual([q.chat_id for q in questions], [42, 8, 9])
        for question in questions:
            self.assertIn("Ditulis oleh Budi (Karyawan)", question.text)
            self.assertEqual(question.buttons, (("➕ Supplier baru", "sp:baru:2"),))
        self.assertEqual(list(self.sp()["suppliers"].values()), ["PT Maju Jaya"])
        # A known name from a Karyawan is just counted.
        _, reply = self.save(KARYAWAN, "PT Maju Jaya")
        self.assertEqual(len(reply.notices), 1)

    def test_repeated_press_files_nothing_again(self):
        self.message += 2
        preview = self.app.handle(KARYAWAN, self.message, self.form("Toko Baru"))
        token = re.search(r"konfirmasi_barang ([0-9a-f]{48})$", preview).group(1)
        self.assertEqual(len(self.app.handle(KARYAWAN, self.message + 1, "konfirmasi_barang " + token).notices), 4)
        again = self.app.handle(KARYAWAN, self.message + 2, "konfirmasi_barang " + token)
        self.assertEqual(getattr(again, "notices", ()), ())


if __name__ == "__main__":
    unittest.main()
