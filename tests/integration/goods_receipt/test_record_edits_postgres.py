"""Ubah / hapus produk dan pesanan lewat tombol (rencana M1b-2) against a real disposable
PostgreSQL, on top of penjualan (0025) as on the server, with the runtime role's grants. Only
the tests below: the inherited suites run in their own modules. Made-up data only.
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_goods_receipt_postgres import OWNER  # noqa: E402
from test_products_postgres import ADMIN  # noqa: E402
from test_sales_postgres import ORDER, SalesPostgresTests  # noqa: E402

from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions  # noqa: E402
from core.app.record_edits import RecordEdits  # noqa: E402


class RecordEditsPostgresTests(SalesPostgresTests):
    def setUp(self):
        super().setUp()
        self.edits = RecordEdits(PostgresGoodsReceiptTransactions(self.dsn))

    def test_ubah_produk_form_saves_the_same_product(self):
        self.products_in_stock()
        picker = self.edits.handle(OWNER, "ubah produk")[0]
        box = next(row[0][1] for row in picker.buttons if row[0][0].startswith("Box Nasi"))
        _, form = self.edits.press(OWNER, box)
        before = self.query("SELECT product_id, name, size, sale_price FROM products WHERE is_active ORDER BY name")
        self.say(OWNER, form.text)
        after = self.query("SELECT product_id, name, size, sale_price FROM products WHERE is_active ORDER BY name")
        self.assertEqual(after, before)
        self.say(OWNER, form.text.replace("Harga jual: 2.500", "Harga jual: 2.700"))
        self.assertEqual(self.query("SELECT count(*), max(sale_price) FROM products WHERE name = 'Box Nasi' "
                                    "AND is_active"), [(1, 2700)])

    def test_hapus_produk_through_the_buttons(self):
        self.add_member(8, "admin")
        self.products_in_stock()
        picker = self.edits.handle(ADMIN, "hapus produk")[0]
        pizza = next(row[0][1] for row in picker.buttons if row[0][0].startswith("Kardus Pizza"))
        ask = self.edits.press(ADMIN, pizza)[0]
        replies = self.edits.press(ADMIN, ask.buttons[0][1])
        self.assertIn("dihapus", replies[0].text)
        self.assertEqual(self.query("SELECT is_active FROM products WHERE name = 'Kardus Pizza'"), [(False,)])

    def test_ubah_pesanan_cancels_and_the_form_makes_it_again(self):
        self.products_in_stock()
        self.sell(OWNER, ORDER)
        self.sell(OWNER, ORDER)
        self.sell(OWNER, "bayar P-2 1.000")
        picker = self.edits.handle(OWNER, "ubah pesanan")[0]
        self.assertEqual([row[0][1] for row in picker.buttons], ["me:o:u:1"])
        ask = self.edits.press(OWNER, "me:o:u:1")[0]
        self.assertIn("Total: Rp6.400.000", ask.text)
        _, form = self.edits.press(OWNER, ask.buttons[0][1])
        self.assertIn("Box Nasi; 2.000 pcs; Rp2.500", form.text)
        self.assertIn("Kardus Pizza; 500 pcs; Rp2.800", form.text)
        (saved,) = self.sell(OWNER, form.text)[:1]
        self.assertIn("P-0003", saved)
        self.assertIn("Total: Rp6.400.000", saved)
        self.assertEqual(self.query("SELECT order_number, cancelled_at IS NOT NULL FROM sales_orders ORDER BY 1"),
                         [(1, True), (2, False), (3, False)])
        self.assertIn("sudah punya nota atau pembayaran", self.edits.press(OWNER, "mec:o:h:2")[0].text)


def load_tests(loader, tests, pattern):
    names = [name for name in vars(RecordEditsPostgresTests) if name.startswith("test_")]
    return unittest.TestSuite(RecordEditsPostgresTests(name) for name in names)
