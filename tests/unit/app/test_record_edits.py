"""Ubah / hapus produk, pesanan dan biaya lewat tombol (rencana M1b-2). Made-up data only."""
from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
import unittest
from uuid import uuid4

from core.app.customer_registration import Actor
from core.app.products import parse_product, product_form
from core.app.record_edits import KEEP, STALE, RecordEdits, command_kind, order_form
from core.app.sales import parse_order

OWNER = Actor(42, 42, "private", False)
ADMIN = Actor(8, 8, "private", False)
KARYAWAN = Actor(7, 7, "private", False)
GROUP = Actor(42, -5, "group", False)


class FakeTx:
    def __init__(self, store):
        self.s = store

    def owner(self):
        return (42, True)

    def active_member(self, user_id):
        return {7: ("karyawan", "Budi"), 8: ("admin", "Ani")}.get(user_id)

    def clock(self):
        return datetime(2026, 12, 17, 3, 0, tzinfo=timezone.utc)

    def units_ready(self):
        return True

    def product_units(self):
        return {self.s["box"]: ("kodi", None, None)}

    def costs_ready(self):
        return True

    def sales_ready(self):
        return True

    def corrections_ready(self):
        return True

    def products(self):
        return [p for p in self.s["products"] if p[0] not in self.s["removed"]]

    def product_lines(self):
        return [(self.s["box"], 1, "Kertas Uji", "sheet", 2, None),
                (self.s["box"], 2, "Lem Uji", "kg", None, Decimal("0.01"))]

    def product_work(self):
        return [(self.s["box"], 1, "Pond Uji", self.s["pond"], 2000)]

    def product_by_name(self, name):
        return next(((p[0], p[1]) for p in self.products() if p[1].casefold() == name.casefold()), None)

    def remove_product(self, product_id, reference):
        self.s["removed"].add(product_id)

    def cost_rates(self):
        return [r for r in self.s["rates"] if r[0] not in self.s["removed"]]

    def remove_cost_rate(self, rate_id):
        self.s["removed"].add(rate_id)

    def sales_summaries(self, customer_id=None, limit=2000):
        return [o for o in self.s["summaries"] if o["number"] not in self.s["cancelled"]]

    def sales_order(self, number):
        order = self.s["orders"].get(number)
        if order is None:
            return None
        return dict(order, cancelled_at=WHEN if number in self.s["cancelled"] else None)

    def sales_order_lines(self, order_id):
        return [(self.s["box"], "Box Uji", 800, Decimal(30000), 0, "kodi", 20, Decimal(40))]

    def sales_notes_of(self, order_id):
        return [(1, "kirim", date(2026, 12, 1), 10)] if order_id == "o2" else []

    def sales_payments_of(self, order_id):
        return []

    def payment_cancel_ready(self):
        return self.s.get("payment_ready", True)

    def recent_sales_payments(self, limit):
        return [(p["id"], 7, "Toko Uji", p["amount"], "transfer", date(2026, 12, 12))
                for p in self.s["payments"] if not p["cancelled"]][:limit]

    def sales_payment(self, payment_id):
        p = next((p for p in self.s["payments"] if p["id"] == payment_id), None)
        if p is None:
            return None
        return {"payment_id": p["id"], "order_id": "o1", "order_number": 7, "customer": "Toko Uji",
                "city": "Kota Uji", "amount": p["amount"], "method": "transfer", "paid_on": date(2026, 12, 12),
                "cancelled": p["cancelled"], "order_cancelled": False}

    def cancel_sales_payment(self, payment_id, reference):
        p = next(p for p in self.s["payments"] if p["id"] == payment_id)
        if p["cancelled"]:
            return False
        p["cancelled"] = True
        return True

    def cancel_sales_order(self, order_id, reference):
        number = next(n for n, o in self.s["orders"].items() if o["order_id"] == order_id)
        self.s["cancelled"].add(number)


WHEN = datetime(2026, 12, 17, 3, 0, tzinfo=timezone.utc)


def summary(number, paid=0, delivered=0):
    return {"number": number, "customer": "Toko Uji", "city": "Kota Uji", "customer_id": "c1",
            "order_date": date(2026, 12, 10), "tempo_days": 30, "direct": False, "total": Decimal(1200000),
            "paid": Decimal(paid), "ordered": 800, "delivered": delivered}


class RecordEditsTests(unittest.TestCase):
    def setUp(self):
        self.box, self.lid, self.pond, self.cut = uuid4(), uuid4(), uuid4(), uuid4()
        order = {"order_id": "o1", "order_number": 7, "customer_id": "c1", "customer": "Toko Uji",
                 "city": "Kota Uji", "order_date": date(2026, 12, 10), "tempo_days": 30, "direct": False,
                 "note": "Catatan uji"}
        self.store = {
            "box": self.box, "pond": self.pond, "removed": set(), "cancelled": set(),
            "products": [(self.box, "Box Uji", "20x20", Decimal(30000), "lem", None),
                         (self.lid, "Tutup Uji", None, None, None, Decimal(500))],
            "rates": [(self.pond, "Pond Uji", Decimal(100000), False, None),
                      (self.cut, "Potong Uji", Decimal(90000), False, None)],
            "summaries": [summary(7), summary(8, delivered=10), summary(9, paid=5000)],
            "orders": {7: order, 8: dict(order, order_id="o2", order_number=8)},
            "payments": [{"id": uuid4(), "amount": Decimal(5000), "cancelled": False}],
        }

        @contextmanager
        def transactions():
            yield FakeTx(self.store)

        self.app = RecordEdits(transactions)

    def test_command_kinds(self):
        self.assertEqual(command_kind("Ubah  Produk"), ("p", "u"))
        self.assertEqual(command_kind("hapus produk"), ("p", "h"))
        self.assertEqual(command_kind("ubah produk Box Uji"), ("p", "show"))
        self.assertEqual(command_kind("hapus pesanan"), ("o", "h"))
        self.assertEqual(command_kind("hapus biaya"), ("c", "h"))
        self.assertIsNone(command_kind("hapus produk Box Uji"))
        self.assertIsNone(command_kind("batal pesanan P-7"))
        self.assertIsNone(command_kind("ubah produk\nNama: x"))

    def test_product_form_round_trips(self):
        product = self.store["products"][0]
        form = product_form(product, FakeTx(self.store).product_lines(), FakeTx(self.store).product_work(),
                            ("kodi", None, None))
        self.assertIn("Harga jual: 30.000 per kodi", form)
        self.assertIn("Kertas Uji; out 2", form)
        self.assertIn("Lem Uji; 0,01 kg", form)
        materials = [("m1", "Kertas Uji", "sheet", 0), ("m2", "Lem Uji", "kg", 0)]
        rates = [(self.pond, "Pond Uji", Decimal(100000), False, None)]
        parsed = parse_product(form, materials, rates)
        self.assertEqual((parsed["name"], parsed["size"], parsed["price"], parsed["sale_unit"], parsed["joining"]),
                         ("Box Uji", "20x20", Decimal(30000), "kodi", "lem"))
        self.assertEqual([(m[0], out, qty) for m, out, qty in parsed["lines"]],
                         [("m1", 2, None), ("m2", None, Decimal("0.01"))])
        self.assertEqual([(r[0], n) for r, n in parsed["work"]], [(self.pond, 2000)])

    def test_bought_product_form_round_trips(self):
        form = product_form(self.store["products"][1], [], [], None)
        self.assertIn("Beli jadi: 500", form)
        parsed = parse_product(form, [], [])
        self.assertEqual((parsed["buy"], parsed["price"], parsed["lines"]), (Decimal(500), None, []))

    def test_ubah_produk_picks_then_sends_the_filled_form(self):
        reply = self.app.handle(OWNER, "ubah produk")[0]
        self.assertEqual([row[0][1] for row in reply.buttons], [f"me:p:u:{self.box.hex}", f"me:p:u:{self.lid.hex}"])
        note, form = self.app.press(OWNER, f"me:p:u:{self.box.hex}")
        self.assertIn("Nama jangan diganti", note.text)
        self.assertTrue(form.text.startswith("Produk:\nNama: Box Uji"))
        self.assertEqual(self.app.handle(OWNER, "ubah produk box uji")[1].text, form.text)
        self.assertIn("tidak ada", self.app.handle(OWNER, "ubah produk Lain")[0].text)

    def test_hapus_produk_asks_then_removes_and_tells_the_owner(self):
        reply = self.app.handle(ADMIN, "hapus produk")[0]
        self.assertEqual(reply.buttons[0][0][1], f"me:p:h:{self.box.hex}")
        ask = self.app.press(ADMIN, f"me:p:h:{self.box.hex}")[0]
        self.assertEqual(ask.buttons, (("🗑️ Ya, hapus", f"mec:p:h:{self.box.hex}"), ("❌ Batal", KEEP)))
        self.assertNotIn(self.box, self.store["removed"])
        done = self.app.press(ADMIN, f"mec:p:h:{self.box.hex}")
        self.assertIn(self.box, self.store["removed"])
        self.assertIn("dihapus", done[0].text)
        self.assertEqual(done[1].chat_id, 42)
        self.assertEqual(self.app.press(ADMIN, f"mec:p:h:{self.box.hex}")[0].text, STALE)
        self.assertEqual(self.app.press(ADMIN, f"mec:p:u:{self.lid.hex}")[0].text, STALE)

    def test_only_owner_and_admin_change_and_never_in_a_group(self):
        self.assertIn("Hanya Owner dan Admin", self.app.handle(KARYAWAN, "hapus produk")[0].text)
        self.assertIn("Hanya Owner dan Admin", self.app.press(KARYAWAN, f"mec:p:h:{self.box.hex}")[0].text)
        self.assertIn("Hanya Owner", self.app.handle(ADMIN, "hapus biaya")[0].text)
        self.assertEqual(self.app.handle(GROUP, "hapus produk")[0].text, "Akses ditolak.")
        self.assertEqual(self.store["removed"], set())

    def test_hapus_pesanan_lists_only_orders_without_nota_or_payment(self):
        reply = self.app.handle(OWNER, "hapus pesanan")[0]
        self.assertEqual([row[0][1] for row in reply.buttons], ["me:o:h:7"])
        ask = self.app.press(OWNER, "me:o:h:7")[0]
        self.assertIn("P-0007", ask.text)
        self.assertEqual(ask.buttons[0][1], "mec:o:h:7")
        self.assertIn("dihapus", self.app.press(OWNER, "mec:o:h:7")[0].text)
        self.assertEqual(self.store["cancelled"], {7})
        self.assertEqual(self.app.press(OWNER, "mec:o:h:7")[0].text, STALE)
        self.assertIn("sudah punya nota", self.app.press(OWNER, "mec:o:h:8")[0].text)
        self.assertEqual(self.store["cancelled"], {7})

    def test_ubah_pesanan_cancels_then_sends_the_old_order_as_a_form(self):
        replies = self.app.press(ADMIN, "mec:o:u:7")
        self.assertEqual(self.store["cancelled"], {7})
        form = replies[1].text
        self.assertEqual(form.splitlines()[:5], ["Pesanan:", "Pelanggan: Toko Uji (Kota Uji)", "Tanggal: 10-12-2026",
                                                 "Tempo: 30 hari", "Catatan: Catatan uji"])
        self.assertIn("Box Uji; 40 kodi; Rp30.000", form)
        self.assertEqual(replies[2].chat_id, 42)
        parsed = parse_order(form, [("c1", "Toko Uji", "Kota Uji")], self.store["products"], date(2026, 12, 17),
                             units={self.box: ("kodi", None, None)})
        self.assertEqual(parsed["lines"][0][1:4], (800, Decimal(30000), "kodi"))
        self.assertEqual((parsed["date"], parsed["tempo"]), (date(2026, 12, 10), 30))

    def test_order_form_for_pieces_and_cash(self):
        order = {"customer": "Toko Uji", "city": "Kota Uji", "order_date": date(2026, 12, 10), "tempo_days": 0,
                 "note": None}
        form = order_form(order, [("p", "Tutup Uji", 2000, Decimal(500), 0, "pcs", 1, Decimal(2000))])
        self.assertIn("Tempo: tunai", form)
        self.assertIn("Tutup Uji; 2.000 pcs; Rp500", form)

    def test_hapus_biaya_refuses_a_cost_still_used(self):
        reply = self.app.handle(OWNER, "hapus biaya")[0]
        self.assertEqual(len(reply.buttons), 2)
        self.assertIn("masih dipakai di produk: Box Uji", self.app.press(OWNER, f"me:c:h:{self.pond.hex}")[0].text)
        self.assertEqual(self.app.press(OWNER, f"me:c:h:{self.cut.hex}")[0].buttons[0][1], f"mec:c:h:{self.cut.hex}")
        self.assertIn("dihapus", self.app.press(OWNER, f"mec:c:h:{self.cut.hex}")[0].text)
        self.assertEqual(self.store["removed"], {self.cut})

    def test_keep_and_foreign_data(self):
        self.assertEqual(self.app.press(OWNER, KEEP)[0].text, "Tidak ada yang diubah.")
        self.assertIsNone(self.app.press(OWNER, "sr:h:" + "0" * 32))
        self.assertIsNone(self.app.handle(OWNER, "produk"))
        self.assertEqual(self.app.press(OWNER, "me:o:h:" + "0" * 32)[0].text, STALE)

    # 🧾 Pembayaran → 🗑️ Hapus (migration 0035).

    def test_hapus_pembayaran_asks_then_cancels(self):
        payment = self.store["payments"][0]["id"]
        (pick,) = self.app.handle(ADMIN, "hapus pembayaran")
        self.assertEqual([row[0][1] for row in pick.buttons], [f"me:b:h:{payment.hex}"])
        self.assertIn("P-0007", pick.buttons[0][0][0])
        (ask,) = self.app.press(ADMIN, f"me:b:h:{payment.hex}")
        self.assertEqual(ask.buttons, (("🗑️ Ya, hapus", f"mec:b:h:{payment.hex}"), ("❌ Batal", KEEP)))
        self.assertFalse(self.store["payments"][0]["cancelled"])
        done = self.app.press(ADMIN, f"mec:b:h:{payment.hex}")
        self.assertTrue(self.store["payments"][0]["cancelled"])
        self.assertIn("Pembayaran dihapus", done[0].text)
        self.assertEqual(done[-1].chat_id, 42)
        self.assertEqual(self.app.press(ADMIN, f"mec:b:h:{payment.hex}")[0].text, STALE)
        self.assertIn("Belum ada pembayaran", self.app.handle(OWNER, "hapus bayar")[0].text)

    def test_only_deciders_and_only_after_the_migration(self):
        self.assertIn("Hanya Owner dan Admin", self.app.handle(KARYAWAN, "hapus pembayaran")[0].text)
        self.assertEqual(self.app.press(OWNER, "me:b:u:" + "a" * 32)[0].text, STALE)
        self.store["payment_ready"] = False
        self.assertIn("migrasi 0035", self.app.handle(OWNER, "hapus pembayaran")[0].text)



if __name__ == "__main__":
    unittest.main()
