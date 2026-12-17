"""Stok barang jadi (migration 0024, rencana No 10a) against a real disposable
PostgreSQL, on top of produk (0022) and HPP (0023) as on the server. Only the
tests below: the inherited suites run in their own modules.
"""
from decimal import Decimal
from pathlib import Path
import sys
import unittest

import psycopg
from psycopg import sql

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_goods_receipt_postgres import MIGRATIONS, OWNER, ROOT  # noqa: E402
from test_products_postgres import ADMIN, FORM, WORKER, ProductCostsPostgresTests  # noqa: E402

from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions  # noqa: E402
from core.app.goods_receipt import operator_reference  # noqa: E402
from core.app.product_stock import ProductStock  # noqa: E402
from core.app.stock_count import PRODUCTS_CHANGED, StockCount  # noqa: E402

STOCK_GRANTS = (ROOT / "scripts/admin/product_stock_runtime_role.sql").read_text()


class ProductStockPostgresTests(ProductCostsPostgresTests):
    def setUp(self):
        super().setUp()
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0024_product_stock.up.sql").read_text())
            connection.execute(STOCK_GRANTS.replace("aios_goods_receipt_runtime", '"' + self.role + '"'))
        transactions = PostgresGoodsReceiptTransactions(self.dsn)
        self.product_stock = ProductStock(transactions)
        self.counts = StockCount(transactions, products=True)

    def tearDown(self):
        with self.admin() as connection:
            if connection.execute("SELECT to_regclass('product_stock_movements')").fetchone()[0] is not None:
                connection.execute((MIGRATIONS / "0024_product_stock.down.sql").read_text())
        super().tearDown()

    def record(self, actor, text):
        return [reply.text for reply in self.product_stock.handle(actor, text)]

    def test_production_purchase_and_one_update_for_products_and_materials(self):
        self.add_member(7, "karyawan")
        self.stock()
        self.say(OWNER, FORM)
        self.say(OWNER, "Produk:\nNama: Kardus Pizza\nBeli jadi: 2.500")
        (done, notice) = self.product_stock.handle(WORKER, "produksi box nasi 2.000")
        self.assertIn("- Box Nasi: +2.000 pcs → stok 2.000 pcs", done.text)
        self.assertEqual(notice.chat_id, 42)
        self.assertIn("(harga Rp2.000 per pcs)", self.record(OWNER, "beli jadi Kardus Pizza 300 harga 2.000")[0])
        self.assertEqual(self.query("SELECT name, stock_qty, buy_price FROM products WHERE is_active ORDER BY name"),
                         [("Box Nasi", 2000, None), ("Kardus Pizza", 300, Decimal(2000))])
        self.assertTrue(self.record(WORKER, "stok barang")[0].startswith(
            "Stok barang jadi (2 produk):\n- Box Nasi · 20x20x8 cm: 2.000 pcs\n- Kardus Pizza: 300 pcs\n"))
        form = "Update stok:\nBarang jadi:\nBox Nasi: 1.800\nKardus Pizza: 300\nBahan:\nLem Pelangi: 4 kg"
        preview = self.counts.handle(OWNER, 90, form)[0]
        self.assertIn("- Box Nasi: 2.000 pcs → 1.800 pcs (berkurang 200 pcs)", preview.text)
        (saved,) = self.counts.press(OWNER, preview.buttons[0][1])
        self.assertTrue(saved.text.startswith("Update stok tersimpan"))
        self.assertEqual(self.query("SELECT p.name, m.kind, m.quantity_delta, m.balance_after, m.unit_price, "
                                    "m.count_id IS NOT NULL, m.posting_actor_reference FROM product_stock_movements m "
                                    "JOIN products p USING (product_id) ORDER BY m.occurred_at"),
                         [("Box Nasi", "PRODUCTION", 2000, 2000, None, False, operator_reference(7)),
                          ("Kardus Pizza", "PURCHASE", 300, 300, Decimal(2000), False, operator_reference(42)),
                          ("Box Nasi", "COUNT", -200, 1800, None, True, operator_reference(42))])
        self.assertEqual(self.query("SELECT stock_qty FROM material_stock WHERE name = 'Lem Pelangi'"),
                         [(Decimal(4),)])

    def test_catat_stok_one_form_records_production_and_purchase_and_only_the_right_lines(self):
        self.stock()
        self.say(OWNER, FORM)
        self.say(OWNER, "Produk:\nNama: Produk Uji Beli\nBeli jadi: 2.500")
        how, form = self.counts.handle(OWNER, 89, "catat stok")
        self.assertEqual(form.text, "Catat stok:\nBox Nasi:\nProduk Uji Beli:")
        preview = self.counts.handle(OWNER, 90, "Catat stok:\nBox Nasi: 20\nProduk Uji Beli: 5\nTidak Ada: 1")[0]
        self.assertIn("Perlu diperbaiki", preview.text)
        (saved,) = self.counts.press(OWNER, preview.buttons[0][1])
        self.assertTrue(saved.text.startswith("✅ Catat stok tersimpan"))
        self.assertIn("sudah tersimpan", self.counts.press(OWNER, preview.buttons[0][1])[0].text)
        self.assertEqual(self.query("SELECT p.name, m.kind, m.quantity_delta FROM product_stock_movements m "
                                    "JOIN products p USING (product_id) ORDER BY p.name"),
                         [("Box Nasi", "PRODUCTION", 20), ("Produk Uji Beli", "PURCHASE", 5)])
        self.assertEqual(self.query("SELECT state, snapshot->>'saved', count_id FROM stock_count_confirmations"),
                         [("superseded", "true", None)])

    def test_a_count_is_refused_after_production_and_the_role_is_add_only(self):
        self.stock()
        self.say(OWNER, FORM)
        preview = self.counts.handle(OWNER, 90, "Update stok:\nBarang jadi:\nBox Nasi: 10")[0]
        self.record(OWNER, "produksi Box Nasi 5")
        self.assertEqual([r.text for r in self.counts.press(OWNER, preview.buttons[0][1])], [PRODUCTS_CHANGED])
        self.assertEqual(self.query("SELECT stock_qty FROM products WHERE is_active"), [(5,)])
        with self.assertRaises(psycopg.errors.InsufficientPrivilege), psycopg.connect(self.dsn) as connection:
            connection.execute("DELETE FROM product_stock_movements")
        with self.assertRaises(psycopg.errors.CheckViolation), psycopg.connect(self.dsn) as connection:
            connection.execute("UPDATE products SET stock_qty = -1")
        with self.assertRaises(psycopg.errors.CheckViolation), self.admin() as connection:
            connection.execute("INSERT INTO product_stock_movements SELECT gen_random_uuid(), product_id, "
                               "'PRODUCTION', -1, 4, NULL, NULL, now(), 'x' FROM products")
        with self.admin() as connection:
            connection.execute(sql.SQL("GRANT UPDATE ON product_stock_movements TO {}").format(
                sql.Identifier(self.role)))
        with self.assertRaises(PermissionError):
            self.record(OWNER, "stok barang")

    def test_before_the_migration_products_stay_out_of_the_form(self):
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0024_product_stock.down.sql").read_text())
        self.stock()
        self.say(OWNER, FORM)
        self.assertIn("belum dipasang", self.record(OWNER, "stok barang")[0])
        self.assertTrue(self.counts.handle(OWNER, 90, "update stok")[1].text.startswith("Sisa bahan:"))
        self.assertIn("Box Nasi", self.say(OWNER, "produk")[0])


def load_tests(loader, tests, pattern):
    names = [name for name in vars(ProductStockPostgresTests) if name.startswith("test_")]
    return unittest.TestSuite(ProductStockPostgresTests(name) for name in names)
