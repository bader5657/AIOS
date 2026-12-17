from contextlib import contextmanager
from decimal import Decimal
import unittest

from core.app.customer_registration import Actor
from core.app.goods_receipt import operator_reference
from core.app.product_stock import (NOT_READY, PRODUCTION_FORM, PRODUCTION_HOW, PURCHASE_FORM, PURCHASE_HOW,
                                    FormError, ProductStock, command_kind, parse_record)

OWNER = Actor(42, 42, "private", False)
ADMIN = Actor(8, 8, "private", False)
KARYAWAN = Actor(7, 7, "private", False)


class FakeTx:
    def __init__(self, store):
        self.s = store

    def owner(self):
        return self.s["owner"]

    def active_member(self, user_id):
        return self.s["members"].get(user_id)

    def product_stock_ready(self):
        return self.s["ready"]

    def costs_ready(self):
        return True

    def units_ready(self):
        return self.s.get("units_ready", True)

    def product_units(self):
        return self.s.get("units", {})

    def product_stock(self):
        bundles = self.s.get("bundles", {})
        return sorted(((i, n, size, q, bundles.get(i)) for i, (n, size, q) in self.s["products"].items()),
                      key=lambda p: p[1].lower())

    def add_product_stock(self, product_id, kind, delta, price, reference, price_unit=None):
        name, size, before = self.s["products"][product_id]
        self.s["products"][product_id] = (name, size, before + delta)
        self.s["moves"].append((product_id, kind, delta, price, reference) + ((price_unit,) if price_unit else ()))
        return before, before + delta

    def set_buy_price(self, product_id, price, unit=None):
        self.s["buy"][product_id] = price if unit in (None, "pcs") else (price, unit)


class ProductStockTests(unittest.TestCase):
    def setUp(self):
        self.store = {"owner": (42, True), "ready": True, "moves": [], "buy": {},
                      "members": {7: ("karyawan", "Budi"), 8: ("admin", "Ani")},
                      "products": {"p1": ("Box Nasi", "20x20x8 cm", 500), "p2": ("Kardus Pizza 20", None, 0)}}

        @contextmanager
        def transactions():
            yield FakeTx(self.store)

        self.app = ProductStock(transactions)

    def text(self, actor, command):
        return [reply.text for reply in self.app.handle(actor, command)]

    def test_commands(self):
        self.assertEqual(command_kind(" Stok  Barang "), ("list", None))
        self.assertEqual(command_kind("produksi"), ("help", "PRODUCTION"))
        self.assertEqual(command_kind("Produksi Box Nasi 2.000"), ("record", "PRODUCTION"))
        self.assertEqual(command_kind("Produksi:\nBox Nasi: 2.000"), ("record", "PRODUCTION"))
        self.assertEqual(command_kind("beli jadi Kardus 5"), ("record", "PURCHASE"))
        self.assertEqual(command_kind("Beli jadi:\nKardus: 5"), ("record", "PURCHASE"))
        for text in ("stok", "produk", "produk Box Nasi", "Produk:\nNama: A\nBeli jadi: 3.000", "stok barang x",
                     "produksiku 1", None, ""):
            with self.subTest(text=text):
                self.assertIsNone(command_kind(text))

    def test_lines_are_read_three_ways(self):
        products = FakeTx(self.store).product_stock()
        rows = parse_record("Produksi:\nBox Nasi 2.000\nkardus  pizza 20: 1.500 pcs", products, "PRODUCTION")
        self.assertEqual([(p[0], n[0], price) for p, n, price, _ in rows], [("p1", 2000, None), ("p2", 1500, None)])
        rows = parse_record("beli jadi Kardus Pizza 20; 300 harga Rp2.000", products, "PURCHASE")
        self.assertEqual([(p[0], n[0], price) for p, n, price, _ in rows], [("p2", 300, Decimal(2000))])
        self.assertEqual(parse_record("produksi Kardus Pizza 20 40 pcs", products, "PRODUCTION")[0][1][0], 40)

    def test_unreadable_lines_say_what_to_fix(self):
        products = FakeTx(self.store).product_stock()
        cases = {"produksi Box Nasi": "tulis nama produk lalu jumlahnya", "produksi Kotak 5": "tidak ada",
                 "produksi Box Nasi 1,5": "pcs bulat", "produksi Box Nasi 2.000 harga 5": "hanya untuk beli jadi",
                 "beli jadi Box Nasi 2 harga murah": "tidak terbaca", "Produksi:\nBox Nasi 1\nbox nasi 2": "dua kali",
                 "Produksi:\n" + "Box Nasi 1\n" * 31: "paling banyak 30", "produksi Box Nasi 0": "pcs bulat"}
        for text, hint in cases.items():
            with self.subTest(text=text[:30]), self.assertRaisesRegex(FormError, hint):
                kind = "PURCHASE" if text.startswith("beli") else "PRODUCTION"
                parse_record(text, products, kind)

    def test_production_is_saved_at_once(self):
        (reply,) = self.text(OWNER, "produksi Box Nasi 2.000")
        self.assertEqual(reply, "✅ Produksi tercatat:\n- Box Nasi: +2.000 pcs → stok 2.500 pcs\n"
                                "Ketik stok barang untuk melihat semua. Salah angka: update stok.")
        self.assertEqual(self.store["moves"], [("p1", "PRODUCTION", 2000, None, operator_reference(42))])

    def test_a_purchase_sets_the_buy_price_and_the_owner_is_told(self):
        replies = self.app.handle(KARYAWAN, "Beli jadi:\nKardus Pizza 20: 300 harga 2.000")
        self.assertEqual([r.chat_id for r in replies], [7, 42])
        self.assertIn("- Kardus Pizza 20: +300 pcs → stok 300 pcs (harga Rp2.000 per pcs)", replies[0].text)
        self.assertTrue(replies[1].text.startswith("ℹ️ Budi (Karyawan) mencatat beli jadi:\n- Kardus Pizza 20"))
        self.assertEqual(self.store["buy"], {"p2": Decimal(2000)})

    def test_list_help_and_errors(self):
        (listing,) = self.text(KARYAWAN, "stok barang")
        self.assertTrue(listing.startswith("Stok barang jadi (2 produk):\n- Box Nasi · 20x20x8 cm: 500 pcs\n"
                                           "- Kardus Pizza 20: 0 pcs\n"))
        self.assertTrue(self.text(ADMIN, "produksi")[0].startswith("Catat hasil produksi"))
        error, form = self.text(OWNER, "produksi Kotak 5")
        self.assertTrue(error.startswith("Produksi tidak bisa dibaca: produk \"Kotak\" tidak ada"))
        self.assertEqual(form, PRODUCTION_FORM)
        self.assertEqual(self.store["moves"], [])

    def test_produksi_and_beli_jadi_send_the_cara_then_the_form_alone(self):
        # Two messages: the cara, then the empty form alone (easy to copy).
        for actor in (OWNER, ADMIN, KARYAWAN):
            for command in ("produksi", "Produksi:"):
                self.assertEqual(self.text(actor, command), [PRODUCTION_HOW, PRODUCTION_FORM])
            for command in ("beli jadi", "Beli jadi:"):
                self.assertEqual(self.text(actor, command), [PURCHASE_HOW, PURCHASE_FORM])
        self.assertEqual(PRODUCTION_FORM, "Produksi:\nBox Nasi: 2.000\nInner EF: 40 kodi")
        self.assertEqual(PURCHASE_FORM, "Beli jadi:\nKardus Pizza: 500 harga 2.000\n"
                                        "Inner EF: 16 coli isi 50 harga 75.000")
        self.assertNotIn("Produksi:", PRODUCTION_HOW)
        self.assertNotIn("Beli jadi:", PURCHASE_HOW)
        self.assertEqual(self.store["moves"], [])

    def test_the_forms_read_back_when_filled_in(self):
        self.store["products"]["p3"] = ("Inner EF Contoh", None, 0)
        self.store["bundles"] = {"p3": 50}
        filled = PRODUCTION_FORM.replace("Box Nasi: 2.000", "Box Nasi: 20").replace("Inner EF:", "Inner EF Contoh:")
        (reply,) = self.text(OWNER, filled)
        self.assertIn("- Box Nasi: +20 pcs", reply)
        self.assertIn("- Inner EF Contoh: +40 kodi = 800 pcs", reply)
        filled = PURCHASE_FORM.replace("Kardus Pizza:", "Kardus Pizza 20:").replace("Inner EF:", "Inner EF Contoh:")
        (reply,) = self.text(OWNER, filled)
        self.assertIn("- Kardus Pizza 20: +500 pcs", reply)
        self.assertIn("- Inner EF Contoh: +16 ikat", reply)

    def test_access_and_readiness(self):
        for actor in (Actor(43, 43, "private", False), Actor(42, -100, "group", False)):
            self.assertEqual(self.text(actor, "stok barang"), ["Akses ditolak."])
        self.store["ready"] = False
        self.assertEqual(self.text(OWNER, "produksi Box Nasi 1"), [NOT_READY])
        self.assertEqual(self.store["moves"], [])


    def test_kodi_and_ikat(self):
        self.store["bundles"] = {"p2": 50}
        self.store["units"] = {"p2": ("kodi", "ikat", 50)}
        (reply,) = self.text(OWNER, "produksi Kardus Pizza 20 40 kodi")
        self.assertIn("- Kardus Pizza 20: +40 kodi = 800 pcs → stok 800 pcs (40 kodi · 16 ikat)", reply)
        (reply,) = self.text(OWNER, "beli jadi Kardus Pizza 20 16 coli harga 75.000")
        self.assertIn("+16 ikat isi 50 = 800 pcs → stok 1.600 pcs (80 kodi · 32 ikat) (harga Rp75.000 per ikat)",
                      reply)
        self.assertEqual(self.store["moves"][-1][3:], (Decimal(75000), operator_reference(42), ("ikat", 50)))
        self.assertEqual(self.store["buy"]["p2"], (Decimal(75000), "ikat"))
        self.text(OWNER, "beli jadi Kardus Pizza 20 10 ikat isi 40 harga 60.000")  # not the usual isi
        self.assertEqual(self.store["moves"][-1][3], Decimal(1500))
        self.assertEqual(self.store["buy"]["p2"], Decimal(1500))
        self.text(OWNER, "beli jadi Box Nasi 2 kodi harga 40.000")
        self.assertEqual(self.store["buy"]["p1"], (Decimal(40000), "kodi"))
        self.text(OWNER, "beli jadi Box Nasi 40 harga 30.000 per kodi")
        self.assertEqual(self.store["moves"][-1][2:4], (40, Decimal(30000)))
        self.assertIn("Kardus Pizza 20: 2.000 pcs (100 kodi · 40 ikat) · isi ikat 50", self.text(OWNER, "stok barang")[0])
        self.assertIn("isi ikat Box Nasi belum dicatat", self.text(OWNER, "produksi Box Nasi 2 ikat")[0])
        self.assertIn("- Box Nasi: +120 box → stok", self.text(OWNER, "produksi Box Nasi 120 box")[0])
        self.store["units_ready"] = False  # before migration 0026 a price is kept per piece
        self.text(OWNER, "beli jadi Box Nasi 2 kodi harga 40.000")
        self.assertEqual(self.store["moves"][-1][3:], (Decimal(2000), operator_reference(42)))
        self.assertEqual(self.store["buy"]["p1"], Decimal(2000))


if __name__ == "__main__":
    unittest.main()
