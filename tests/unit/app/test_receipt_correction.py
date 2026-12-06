from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import unittest
from uuid import UUID

from core.app.business_members import Reply
from core.app.customer_registration import Actor
from core.app.goods_receipt import operator_reference
from core.app.receipt_correction import KEEP, ReceiptCorrection, command_kind

OWNER = Actor(42, 42, "private", False)
ADMIN = Actor(8, 8, "private", False)
KARYAWAN = Actor(7, 7, "private", False)
SAVED = datetime(2026, 12, 5, 3, tzinfo=timezone.utc)
R1 = UUID("11111111-1111-4111-8111-111111111111")
R2 = UUID("22222222-2222-4222-8222-222222222222")
LEM, KERTAS = "m-lem", "m-kertas"


class FakeTx:
    def __init__(self, store):
        self.s = store

    def owner(self):
        return (42, True)

    def active_member(self, user_id):
        return {7: ("karyawan", "Budi"), 8: ("admin", "Ani")}.get(user_id)

    def clock(self):
        return SAVED + timedelta(days=1)

    def recent_receipts(self, limit):
        rows = [(rid, r["supplier"], r["number"], r["date"], r["saved"], len(r["items"]))
                for rid, r in self.s["receipts"].items() if rid not in self.s["cancelled"]]
        return sorted(rows, key=lambda row: row[4], reverse=True)[:limit]

    def receipts_by_prefix(self, prefix, limit):
        rows = [(rid, r["supplier"], r["number"], r["date"], r["saved"], len(r["items"]))
                for rid, r in self.s["receipts"].items() if rid.hex.startswith(prefix)]
        return sorted(rows, key=lambda row: row[4], reverse=True)[:limit]

    def cancellation(self, receipt_id, lock=False):
        r = self.s["receipts"].get(receipt_id)
        if r is None:
            return None
        items = [dict(receipt_item_id=f"{receipt_id}-{n}", line_number=n, name=name, material_id=mid,
                      qty=Decimal(qty), unit=unit, price=None if price is None else Decimal(price))
                 for n, (name, mid, qty, unit, price) in enumerate(r["items"], 1)]
        materials = []
        for mid in sorted({item["material_id"] for item in items}):
            name, unit = next((i["name"], i["unit"]) for i in items if i["material_id"] == mid)
            materials.append(dict(material_id=mid, name=name, unit=unit, stock=self.s["stock"][mid],
                                  counted_at=self.s["counted"].get(mid),
                                  qty=sum(i["qty"] for i in items if i["material_id"] == mid)))
        return dict(receipt_id=receipt_id, supplier_name=r["supplier"], document_number=r["number"],
                    document_date=r["date"], received_at=r["saved"],
                    cancelled_at=self.s["cancelled"].get(receipt_id), items=items, materials=materials)

    def cancel_receipt(self, plan, reference):
        self.s["cancelled"][plan["receipt_id"]] = self.clock()
        self.s["references"].append(reference)
        for material in plan["materials"]:
            if material["counted_at"] is None:
                self.s["stock"][material["material_id"]] -= material["qty"]


class ReceiptCorrectionTests(unittest.TestCase):
    def setUp(self):
        self.store = {"stock": {LEM: Decimal(250), KERTAS: Decimal(1500)}, "counted": {}, "cancelled": {},
                      "references": [], "receipts": {
                          R1: dict(supplier="Suplier Box", number="SJ-01", date=date(2025, 9, 1), saved=SAVED,
                                   items=[("Lem", LEM, "200", "kg", "31000"), ("Kertas", KERTAS, "1500", "sheet", None)]),
                          R2: dict(supplier="Lain", number=None, date=None, saved=SAVED - timedelta(days=2),
                                   items=[("Lem", LEM, "50", "kg", None)])}}

        @contextmanager
        def transactions():
            yield FakeTx(self.store)

        self.app = ReceiptCorrection(transactions)

    def test_commands(self):
        for text in ("koreksi barang masuk", "Batalkan  Barang Masuk", "koreksi barang masuk 11111111"):
            self.assertEqual(command_kind(text), "command")
        for text in ("barang masuk", "koreksi", "koreksi barang masuk xyz", None):
            self.assertIsNone(command_kind(text))
        self.assertIsNone(self.app.handle(OWNER, "stok"))
        self.assertIsNone(self.app.press(OWNER, "sp:baru:1"))

    def test_list_newest_first_with_a_button_each(self):
        (reply,) = self.app.handle(OWNER, "koreksi barang masuk")
        self.assertIn("Pilih surat jalan yang salah", reply.text)
        self.assertEqual(reply.buttons, ((("01-09 · SJ-01 · Suplier Box", "kb:" + R1.hex),),
                                         (("03-12 · tanpa no. · Lain", "kb:" + R2.hex),)))
        for _, data in (row[0] for row in reply.buttons):
            self.assertLessEqual(len(data.encode()), 64)

    def test_preview_then_cancel_takes_stock_back_and_owner_is_told_of_an_admin(self):
        (preview,) = self.app.press(ADMIN, "kb:" + R1.hex)
        self.assertEqual(preview.text.splitlines()[:7], [
            "Batalkan surat jalan ini?", 'Supplier: "Suplier Box"', "No. Surat Jalan: SJ-01 · Tanggal: 01-09-2025",
            "No. catatan: 11111111 · dicatat 05-12-2026", "Barang:", '1. "Lem" — 200 kg × Rp31.000',
            '2. "Kertas" — 1.500 lembar'])
        self.assertIn("Akibat ke stok:\n- Kertas: 1.500 lembar → 0 lembar\n- Lem: 250 kg → 50 kg", preview.text)
        self.assertEqual(preview.buttons, (("🗑 Batalkan surat jalan", "kbc:" + R1.hex), ("❌ Tidak", KEEP)))
        self.assertEqual(self.store["cancelled"], {})
        replies = self.app.press(ADMIN, preview.buttons[0][1])
        self.assertEqual([r.chat_id for r in replies], [8, 42])
        self.assertEqual(replies[0].text, "Surat jalan SJ-01 dari Suplier Box dibatalkan.\nStok:\n"
                                          "- Kertas: 1.500 lembar → 0 lembar\n- Lem: 250 kg → 50 kg\n"
                                          "Catat surat jalan yang benar dengan: barang masuk")
        self.assertTrue(replies[1].text.startswith("ℹ️ Ani (Admin) membatalkan surat jalan SJ-01 dari Suplier Box "
                                                   "(No. catatan 11111111)."))
        self.assertEqual(self.store["stock"][LEM], Decimal(50))
        self.assertEqual(self.store["references"], [operator_reference(8)])
        # Pressing again, or picking it again, changes nothing.
        self.assertIn("sudah dibatalkan", self.app.press(ADMIN, preview.buttons[0][1])[0].text)
        self.assertIn("sudah dibatalkan", self.app.press(OWNER, "kb:" + R1.hex)[0].text)
        self.assertEqual(self.store["stock"][LEM], Decimal(50))
        self.assertNotIn("SJ-01", str(self.app.handle(OWNER, "koreksi barang masuk")[0].buttons))

    def test_a_material_counted_after_the_note_keeps_its_stock(self):
        self.store["counted"][KERTAS] = SAVED + timedelta(hours=5)
        (preview,) = self.app.press(OWNER, "kb:" + R1.hex)
        self.assertIn("- Kertas: stok tetap 1.500 lembar (sudah ada laporan sisa bahan 05-12-2026; "
                      "stok mengikuti hitungan itu)", preview.text)
        (done,) = self.app.press(OWNER, preview.buttons[0][1])  # the Owner is not told of their own
        self.assertEqual(self.store["stock"], {LEM: Decimal(50), KERTAS: Decimal(1500)})
        self.assertIn("stok tetap 1.500 lembar", done.text)

    def test_stock_below_the_note_cannot_be_cancelled(self):
        self.store["stock"][LEM] = Decimal(30)
        (preview,) = self.app.press(OWNER, "kb:" + R2.hex)
        self.assertIn("Tidak bisa dibatalkan: stok Lem sekarang lebih kecil", preview.text)
        self.assertEqual(preview.buttons, ())
        self.assertIn("Tidak bisa", self.app.press(OWNER, "kbc:" + R2.hex)[0].text)
        self.assertEqual(self.store["cancelled"], {})

    def test_find_by_number_and_unknown_notes(self):
        (preview,) = self.app.handle(OWNER, "koreksi barang masuk 22222222")
        self.assertIn("No. catatan: 22222222", preview.text)
        self.assertIn("tidak ditemukan", self.app.handle(OWNER, "koreksi barang masuk abcdef12")[0].text)
        self.assertIn("tidak ditemukan", self.app.press(OWNER, "kb:" + "f" * 32)[0].text)
        self.assertEqual(self.app.press(OWNER, KEEP), [Reply(42, "Tidak ada yang dibatalkan.")])
        self.store["receipts"].clear()
        self.assertIn("Belum ada barang masuk", self.app.handle(OWNER, "koreksi barang masuk")[0].text)

    def test_only_owner_and_admins_in_private(self):
        self.assertIn("Hanya Owner dan Admin", self.app.handle(KARYAWAN, "koreksi barang masuk")[0].text)
        self.assertEqual(self.app.press(KARYAWAN, "kbc:" + R1.hex), [Reply(7, "Akses ditolak.")])
        self.assertEqual(self.app.handle(Actor(5, 5, "private", False), "koreksi barang masuk"),
                         [Reply(5, "Akses ditolak.")])
        self.assertEqual(self.app.press(Actor(42, -100, "group", False), "kbc:" + R1.hex),
                         [Reply(-100, "Akses ditolak.")])
        self.assertEqual(self.store["cancelled"], {})

    def test_long_notes_fit_one_message(self):
        self.store["receipts"][R1]["items"] = [(f"Bahan {n:02d} " + "panjang " * 8, f"m{n}", "1", "kg", "100")
                                               for n in range(20)]
        self.store["stock"].update({f"m{n}": Decimal(5) for n in range(20)})
        (preview,) = self.app.press(OWNER, "kb:" + R1.hex)
        self.assertLessEqual(len(preview.text), 4096)
        self.assertIn("baris lain", preview.text)

    def test_many_short_materials_fit_one_message(self):
        self.store["receipts"][R1]["items"] = [(f"Bahan {n:02d} " + "panjang " * 8, f"m{n}", "10", "kg", "100")
                                               for n in range(20)]
        self.store["stock"].update({f"m{n}": Decimal(5) for n in range(20)})
        (preview,) = self.app.press(OWNER, "kb:" + R1.hex)
        self.assertLessEqual(len(preview.text), 4096)
        self.assertIn("dan 17 bahan lain", preview.text)
        self.assertEqual(preview.buttons, ())

    def test_shared_prefix_lists_the_notes_and_longer_prefix_finds_one(self):
        r3 = UUID("11111111-9999-4111-8111-111111111111")
        self.store["receipts"][r3] = dict(supplier="Lain", number="SJ-09", date=None, saved=SAVED,
                                          items=[("Lem", LEM, "1", "kg", None)])
        (choose,) = self.app.handle(OWNER, "koreksi barang masuk 11111111")
        self.assertIn("pilih surat jalannya", choose.text)
        self.assertEqual({row[0][1] for row in choose.buttons}, {"kb:" + R1.hex, "kb:" + r3.hex})
        (preview,) = self.app.handle(OWNER, "koreksi barang masuk 111111119999")
        self.assertIn("SJ-09", preview.text)


if __name__ == "__main__":
    unittest.main()
