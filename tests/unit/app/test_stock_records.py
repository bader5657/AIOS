"""Riwayat / ubah / hapus produksi dan beli jadi (rencana M1b). Made-up products only."""
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
import unittest
from uuid import uuid4

from core.app.customer_registration import Actor
from core.app.stock_records import (CANCEL_NOT_READY, KEEP, StockRecords, command_kind)

OWNER = Actor(42, 42, "private", False)
ADMIN = Actor(8, 8, "private", False)
KARYAWAN = Actor(7, 7, "private", False)
GROUP = Actor(42, -5, "group", False)
WHEN = datetime(2026, 12, 17, 3, 0, tzinfo=timezone.utc)


class FakeTx:
    def __init__(self, store):
        self.s = store

    def owner(self):
        return (42, True)

    def active_member(self, user_id):
        return {7: ("karyawan", "Budi"), 8: ("admin", "Ani")}.get(user_id)

    def product_stock_ready(self):
        return True

    def stock_cancel_ready(self):
        return self.s["cancel_ready"]

    def units_ready(self):
        return True

    def product_units(self):
        return {}

    def costs_ready(self):
        return True

    def product_stock(self):
        return [(pid, name, None, stock, bundle) for pid, (name, stock, bundle) in self.s["products"].items()]

    def products(self):
        return [(pid, name, None, None, None, None if pid == "p1" else Decimal(1000))
                for pid, (name, _, _) in self.s["products"].items()]

    def product_lines(self):
        return [("p1", 1, "Bahan Uji", "sheet", 1, None)]

    def _row(self, record):
        name, _, bundle = self.s["products"][record["product"]]
        return (record["id"], record["kind"], record["product"], name, record["qty"], record["price"],
                record["unit"], record["size"], WHEN, bundle, record["id"] in self.s["cancelled"])

    def stock_records(self, kind, limit):
        live = [r for r in self.s["records"] if r["kind"] == kind and r["id"] not in self.s["cancelled"]]
        return [self._row(r) for r in live][:limit]

    def stock_record(self, movement_id):
        found = [r for r in self.s["records"] if r["id"] == movement_id]
        return self._row(found[0]) if found else None

    def cancel_stock_record(self, movement_id, reference):
        record = next(r for r in self.s["records"] if r["id"] == movement_id)
        if movement_id in self.s["cancelled"]:
            return ("cancelled",)
        name, stock, bundle = self.s["products"][record["product"]]
        if stock < record["qty"]:
            return ("short", stock)
        self.s["products"][record["product"]] = (name, stock - record["qty"], bundle)
        self.s["cancelled"].add(movement_id)
        self.s["by"].append(reference)
        return ("done", stock, stock - record["qty"])


class StockRecordsTests(unittest.TestCase):
    def setUp(self):
        self.made, self.bought = uuid4(), uuid4()
        self.store = {
            "cancel_ready": True, "cancelled": set(), "by": [],
            "products": {"p1": ("Produk Uji A", 1000, 50), "p2": ("Produk Uji B", 30, None)},
            "records": [
                {"id": self.made, "kind": "PRODUCTION", "product": "p1", "qty": 600, "price": None,
                 "unit": None, "size": None},
                {"id": self.bought, "kind": "PURCHASE", "product": "p2", "qty": 40, "price": Decimal(30000),
                 "unit": "kodi", "size": 20},
            ],
        }

        @contextmanager
        def transactions():
            yield FakeTx(self.store)

        self.app = StockRecords(transactions)

    def say(self, actor, text):
        return self.app.handle(actor, text)

    def press(self, actor, data):
        return self.app.press(actor, data)

    def test_commands(self):
        self.assertEqual(command_kind(" Riwayat  Produksi "), ("riwayat", "PRODUCTION"))
        self.assertEqual(command_kind("hapus beli jadi"), ("hapus", "PURCHASE"))
        self.assertEqual(command_kind("ubah produksi"), ("ubah", "PRODUCTION"))
        for other in ("produksi", "hapus produk Produk Uji A", "hapus produksi lama", None):
            self.assertIsNone(command_kind(other))

    def test_history_shows_live_records_for_every_member(self):
        text = self.say(KARYAWAN, "riwayat produksi")[0].text
        self.assertIn("17-12-2026 · Produk Uji A · +600 pcs (12 ikat)", text)
        bought = self.say(OWNER, "riwayat beli jadi")[0].text
        self.assertIn("Produk Uji B · +40 pcs · harga Rp30.000/kodi", bought)

    def test_only_owner_and_admin_change_records(self):
        self.assertIn("Hanya Owner dan Admin", self.say(KARYAWAN, "hapus produksi")[0].text)
        self.assertEqual(self.press(KARYAWAN, f"src:h:{self.made.hex}")[0].text, "Akses ditolak.")
        self.assertEqual(self.say(GROUP, "hapus produksi")[0].text, "Akses ditolak.")
        self.assertEqual(self.store["cancelled"], set())

    def test_hapus_picks_previews_then_cancels(self):
        picked = self.say(OWNER, "hapus produksi")[0]
        self.assertEqual(picked.buttons[0][0][1], f"sr:h:{self.made.hex}")
        preview = self.press(OWNER, picked.buttons[0][0][1])[0]
        self.assertIn("Stok Produk Uji A: 1.000 pcs (20 ikat) → 400 pcs (8 ikat)", preview.text)
        self.assertEqual(preview.buttons, (("🗑️ Ya, hapus", f"src:h:{self.made.hex}"), ("❌ Batal", KEEP)))
        self.assertEqual(self.store["cancelled"], set())  # nothing happens before Ya
        done = self.press(OWNER, f"src:h:{self.made.hex}")
        self.assertEqual(len(done), 1)
        self.assertIn("dihapus", done[0].text)
        self.assertEqual(self.store["products"]["p1"][1], 400)
        again = self.press(OWNER, f"src:h:{self.made.hex}")[0].text
        self.assertIn("sudah dihapus", again)
        self.assertEqual(self.store["products"]["p1"][1], 400)

    def test_ubah_cancels_then_sends_the_form(self):
        replies = self.press(ADMIN, f"src:u:{self.made.hex}")
        self.assertIn("lama dibatalkan", replies[0].text)
        self.assertIn("Catat hasil produksi", replies[1].text)
        self.assertTrue(replies[2].text.startswith("Produksi:\n"))
        self.assertEqual(replies[-1].chat_id, 42)  # the Owner is told an Admin changed it
        self.assertIn("Ani (Admin) mengubah catatan produksi", replies[-1].text)

    def test_record_no_longer_in_stock_is_not_cancelled(self):
        self.store["products"]["p2"] = ("Produk Uji B", 10, None)
        preview = self.press(OWNER, f"sr:h:{self.bought.hex}")[0]
        self.assertIn("kurang dari jumlah catatan", preview.text)
        self.assertEqual(preview.buttons, ())
        done = self.press(OWNER, f"src:h:{self.bought.hex}")[0]
        self.assertIn("update stok", done.text)
        self.assertEqual(self.store["cancelled"], set())

    def test_before_migration_0033(self):
        self.store["cancel_ready"] = False
        self.assertEqual(self.say(OWNER, "hapus produksi")[0].text, CANCEL_NOT_READY)
        self.assertEqual(self.press(OWNER, f"src:h:{self.made.hex}")[0].text, CANCEL_NOT_READY)
        self.assertIn("Riwayat produksi", self.say(OWNER, "riwayat produksi")[0].text)

    def test_other_buttons_and_unknown_records(self):
        self.assertIsNone(self.press(OWNER, "kb:" + "0" * 32))
        self.assertEqual(self.press(OWNER, KEEP)[0].text, "Tidak ada yang dihapus.")
        self.assertIn("tidak ditemukan", self.press(OWNER, "sr:h:" + uuid4().hex)[0].text)


if __name__ == "__main__":
    unittest.main()
