"""Pesanan, nota penjualan dan pembayaran (migration 0025, rencana No 10b)
against a real disposable PostgreSQL, on top of stok barang jadi (0024) as on
the server. Only the tests below: the inherited suites run in their own
modules.
"""
from decimal import Decimal
from pathlib import Path
import sys
import unittest

import psycopg
from psycopg import sql

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_goods_receipt_postgres import MIGRATIONS, OWNER, ROOT  # noqa: E402
from test_product_stock_postgres import ProductStockPostgresTests  # noqa: E402
from test_products_postgres import ADMIN, FORM, WORKER  # noqa: E402

from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions  # noqa: E402
from core.app.goods_receipt import operator_reference  # noqa: E402
from core.app.sales import Sales  # noqa: E402

SALES_GRANTS = (ROOT / "scripts/admin/sales_runtime_role.sql").read_text()
ORDER = "Pesanan:\nPelanggan: Toko Makmur\nTempo: 30 hari\nBarang:\nBox Nasi; 2.000\nKardus Pizza; 500; 2.800"


class SalesPostgresTests(ProductStockPostgresTests):
    def setUp(self):
        super().setUp()
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0025_sales.up.sql").read_text())
            connection.execute(SALES_GRANTS.replace("aios_goods_receipt_runtime", '"' + self.role + '"'))
            connection.execute("INSERT INTO customers (customer_id, name, address, city) VALUES "
                               "('c1', 'Toko Makmur', 'Jl. A', 'Surabaya'), ('c2', 'Toko Jaya', 'Jl. B', 'Malang')")
        self.sales = Sales(PostgresGoodsReceiptTransactions(self.dsn))

    def tearDown(self):
        with self.admin() as connection:
            if connection.execute("SELECT to_regclass('sales_orders')").fetchone()[0] is not None:
                connection.execute((MIGRATIONS / "0025_sales.down.sql").read_text())
            connection.execute("DELETE FROM customers WHERE customer_id IN ('c1', 'c2')")
        super().tearDown()

    def sell(self, actor, text):
        return [reply.text for reply in self.sales.handle(actor, text)]

    def products_in_stock(self):
        self.stock()
        self.say(OWNER, FORM)
        self.say(OWNER, "Produk:\nNama: Kardus Pizza\nBeli jadi: 2.000")
        self.record(OWNER, "Produksi:\nBox Nasi: 1.500\nKardus Pizza: 600")

    def test_order_notes_payments_and_stock(self):
        self.add_member(7, "karyawan")
        self.add_member(8, "admin")
        self.products_in_stock()
        (saved,) = self.sell(WORKER, ORDER)[:1]
        self.assertIn("🧾 P-0001 · Toko Makmur (Surabaya)", saved)
        self.assertIn("Total: Rp6.400.000", saved)
        (note,) = self.sell(WORKER, "Nota P-1 kirim:\nBox Nasi; 1.000")[:1]
        self.assertIn("🧾 Nota N-0001 · P-0001 · Toko Makmur (Surabaya) · barang dikirim\n"
                      "- Box Nasi: 1.000 pcs → stok 500 pcs", note)
        (rest,) = self.sell(OWNER, "nota P-1 ambil")
        self.assertIn("⚠️ Stok Box Nasi menjadi -500 pcs", rest)
        self.assertIn("lunas.", self.sell(ADMIN, "bayar P-1 6.400.000 transfer")[0])
        (direct,) = self.sell(OWNER, "Jual langsung:\nPelanggan: Toko Jaya\nBarang:\nKardus Pizza; 10; 20.000")
        self.assertIn("Barang diambil (nota N-0003), lunas tunai Rp200.000.", direct)
        self.assertEqual(self.query("SELECT name, stock_qty FROM products WHERE is_active ORDER BY name"),
                         [("Box Nasi", -500), ("Kardus Pizza", 90)])
        self.assertEqual(self.query(
            "SELECT o.order_number, o.direct, o.tempo_days, o.created_by_actor_reference, "
            "(SELECT sum(amount) FROM sales_payments p WHERE p.order_id = o.order_id) "
            "FROM sales_orders o ORDER BY 1"),
            [(1, False, 30, operator_reference(7), Decimal(6400000)), (2, True, 0, operator_reference(42), Decimal(200000))])
        self.assertEqual(self.query("SELECT kind, quantity_delta, sales_note_id IS NOT NULL FROM product_stock_movements "
                                    "WHERE kind = 'SALE' ORDER BY occurred_at"),
                         [("SALE", -1000, True), ("SALE", -1000, True), ("SALE", -500, True), ("SALE", -10, True)])
        self.assertTrue(self.sell(OWNER, "pesanan")[0].startswith("Semua 2 pesanan sudah diserahkan dan lunas."))
        self.assertIn("Lunas.", self.sell(WORKER, "pesanan P-1")[0])

    def test_cancel_limits_and_the_role(self):
        self.products_in_stock()
        self.sell(OWNER, ORDER.replace("2.000", "8.000"))
        (second,) = self.sell(OWNER, ORDER)
        self.assertIn("di atas plafon Rp20.000.000", second)
        self.assertEqual(self.sell(OWNER, "batal pesanan P-1"),
                         ["Pesanan P-0001 dibatalkan. Ketik pesanan untuk melihat daftar."])
        self.assertIn("belum lunas Rp6.400.000", self.sell(OWNER, "pesanan Toko Makmur")[0])
        for statement in ("DELETE FROM sales_orders", "UPDATE sales_orders SET order_date = '2026-01-01'",
                          "UPDATE sales_payments SET amount = 1", "DELETE FROM sales_notes",
                          "UPDATE customers SET name = 'x'"):
            with self.subTest(statement=statement), self.assertRaises(psycopg.errors.InsufficientPrivilege), \
                    psycopg.connect(self.dsn) as connection:
                connection.execute(statement)
        with self.admin() as connection:
            connection.execute(sql.SQL("GRANT DELETE ON sales_payments TO {}").format(sql.Identifier(self.role)))
        with self.assertRaises(PermissionError):
            self.sell(OWNER, "pesanan")

    def test_before_the_migration(self):
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0025_sales.down.sql").read_text())
        self.assertIn("belum dipasang", self.sell(OWNER, "pesanan")[0])


def load_tests(loader, tests, pattern):
    names = [name for name in vars(SalesPostgresTests) if name.startswith("test_")]
    return unittest.TestSuite(SalesPostgresTests(name) for name in names)
