import unittest
from contextlib import contextmanager
from decimal import Decimal

from core.app.customer_registration import Actor
from core.app.order_plan import HOW, NOTHING, ONLY_DECIDERS, OrderPlan, command, plan, text

A, B, C = "prod-a", "prod-b", "prod-c"
SHEET_ID, GLUE_ID = "m-sheet", "m-glue"


class FakeTx:
    def __init__(self, lines=None):
        self.lines = lines if lines is not None else [
            (12, "Toko Uji", A, 1000, 200),   # 800 left
            (12, "Toko Uji", B, 100, 0),
            (13, "Toko Uji Dua", A, 200, 0),  # 200 left
            (14, "Toko Uji", C, 50, 50),      # sent
        ]

    def owner(self):
        return (42, True)

    def active_member(self, user_id):
        return {7: ("karyawan", "Karyawan Uji"), 8: ("admin", "Admin Uji")}.get(user_id)

    def sales_ready(self):
        return True

    def product_stock_ready(self):
        return True

    def plan_order_lines(self):
        return self.lines

    def product_stock(self):
        return [(A, "Produk Uji A", "20x20x10", 300, None), (B, "Produk Uji B", "10x10x5", 500, 25),
                (C, "Produk Uji C", "5x5x5", 0, None)]

    def product_lines(self):
        return [(A, 1, "SH EF 600x1000 K125/M125/M125", "sheet", 4, None),
                (A, 2, "Lem Uji", "kg", None, Decimal("0.01"))]

    def plan_materials(self):
        return [(SHEET_ID, "SH EF 600x1000 K125/M125/M125", "sheet", Decimal(100)),
                (GLUE_ID, "Lem Uji", "kg", Decimal(20))]

    def open_order_lines(self, tolerance):
        return [{"material_name": "SH EF 600x1000 k125/m125/m125", "quantity": 100, "received": 50}]

    def usual_suppliers(self):
        return {SHEET_ID: "Supplier Uji"}


def handler(tx):
    @contextmanager
    def transactions():
        yield tx
    return OrderPlan(transactions)


def ask(text_, user=42, tx=None):
    (reply,) = handler(tx or FakeTx()).handle(Actor(user, user, "private", False), text_)
    return reply.text


class CommandTests(unittest.TestCase):
    def test_commands(self):
        self.assertEqual(command("rencana"), ("all",))
        self.assertEqual(command("Rencana  pesanan"), ("all",))
        self.assertEqual(command("rencana P-12"), ("order", "P-0012"))
        self.assertEqual(command("rencana p12"), ("order", "P-0012"))
        self.assertEqual(command("rencana 1.500 Produk Uji A"), ("what_if", "1.500", "Produk Uji A"))
        self.assertEqual(command("rencana 500 pcs Produk Uji A"), ("what_if", "500 pcs", "Produk Uji A"))
        self.assertEqual(command("Rencana Produk Uji A 500"), ("what_if", "500", "Produk Uji A"))
        self.assertEqual(command("rencana Produk Uji A 1.200 pcs"), ("what_if", "1.200 pcs", "Produk Uji A"))
        self.assertEqual(command("Rencana 20kd inner ef batik"), ("what_if", "20kd", "inner ef batik"))
        self.assertEqual(command("rencana inner ef batik 20 kodi"), ("what_if", "20 kodi", "inner ef batik"))
        self.assertEqual(command("rencana 16 ikat isi 50 Produk Uji B"), ("what_if", "16 ikat isi 50", "Produk Uji B"))
        self.assertEqual(command("rencana ???"), ("invalid",))
        self.assertIsNone(command("rencana kampanye"))
        self.assertIsNone(command("buat kampanye"))
        self.assertIsNone(command(None))


class PlanTests(unittest.TestCase):
    def test_all_open_orders_make_ordered_steps(self):
        answer = ask("rencana")
        self.assertIn("P-0012 Toko Uji; P-0013 Toko Uji Dua", answer)
        self.assertNotIn("P-0014", answer)  # fully sent
        # A: 1000 left, stock 300 -> 700 to make; 700/4 = 175 sheets, stock 100, 50 still on PO -> 25 short.
        self.assertIn("Produk Uji A: perlu 1.000 pcs, stok 300 pcs → produksi 700 pcs", answer)
        self.assertIn("Produk Uji B: cukup", answer)
        self.assertIn("perlu 175 lembar, stok 100 lembar, masih datang dari PO 50 lembar → kurang 25 lembar, "
                      "biasanya dari Supplier Uji ⚠️", answer)
        self.assertIn("Lem Uji: cukup (perlu 7 kg, stok 20 kg)", answer)
        self.assertIn("3️⃣ Beli\n- SH EF 600x1000 K125/M125/M125: 25 lembar ke Supplier Uji", answer)
        self.assertIn("catat po", answer)
        self.assertIn("ketik nota P-0012 kirim (dan begitu juga pesanan lainnya)", answer)
        self.assertLess(answer.index("1️⃣"), answer.index("2️⃣"))
        self.assertLess(answer.index("3️⃣"), answer.index("4️⃣"))

    def test_one_order_and_what_if(self):
        answer = ask("rencana P-13")
        self.assertIn("Rencana pesanan P-0013", answer)
        self.assertIn("Produk Uji A: cukup (perlu 200 pcs, stok 300 pcs)", answer)
        self.assertIn("tidak perlu produksi", answer)
        self.assertIn("tidak ada atau semua barangnya sudah dikirim", ask("rencana P-14"))
        answer = ask("rencana 500 produk uji b")
        self.assertIn("pesanan baru 500 pcs (20 ikat) Produk Uji B", answer)
        self.assertIn("Produk Uji B: perlu 600 pcs (24 ikat), stok 500 pcs (20 ikat) → produksi 100 pcs (4 ikat)",
                      answer)
        self.assertIn("Belum ada resep bahan", answer)
        self.assertIn("tidak ada di daftar produk", ask("rencana 10 Produk Lain"))
        self.assertIn("pesanan baru 400 pcs Produk Uji A", ask("Rencana 20kd produk uji a"))  # 20 kodi
        self.assertIn("bila pesanan baru itu jadi, catat dulu: ketik catat pesanan", ask("Rencana 20kd produk uji a"))
        self.assertIn("pesanan baru 400 pcs (16 ikat) Produk Uji B", ask("rencana produk uji b 16 ikat"))  # isi 25
        self.assertIn("Jumlah belum terbaca: isi ikat Produk Uji A belum dicatat", ask("rencana 3 ikat produk uji a"))
        self.assertIn("pesanan baru 30 pcs Produk Uji C", ask("rencana uji c 30"))  # part of the name
        self.assertIn("Ada 3 produk dengan nama \"produk uji\": Produk Uji A; Produk Uji B; Produk Uji C",
                      ask("rencana produk uji 30"))

    def test_nothing_left_access_and_help(self):
        self.assertEqual(ask("rencana", tx=FakeTx(lines=[])), NOTHING)
        self.assertEqual(ask("rencana", user=7), ONLY_DECIDERS)
        self.assertEqual(ask("rencana", user=9), "Akses ditolak.")
        self.assertIn("Produk Uji A", ask("rencana", user=8))
        self.assertEqual(ask("rencana ???"), HOW)
        self.assertIsNone(handler(FakeTx()).handle(Actor(42, 42, "private", False), "stok"))

    def test_pure_plan_rounds_sheets_up_and_flags_unknown_materials(self):
        result = plan("t", {A: 5}, {A: ("Produk Uji A", 0, None)},
                      {A: [("Bahan Lain", "sheet", 4, None)]}, {}, {}, {})
        self.assertEqual(result.unknown_material, ["Bahan Lain"])
        result = plan("t", {A: 5}, {A: ("Produk Uji A", 0, None)},
                      {A: [("Bahan", "sheet", 4, None)]}, {("bahan", "sheet"): ("m", "Bahan", Decimal(0))}, {}, {})
        self.assertEqual(result.materials[0][2], Decimal(2))  # 5/4 -> 2 sheets
        self.assertIn("kurang 2 lembar", text(result))


if __name__ == "__main__":
    unittest.main()
