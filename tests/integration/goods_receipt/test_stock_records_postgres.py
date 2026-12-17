"""Hapus / ubah catatan produksi dan beli jadi (migration 0033, rencana M1b) against a real
disposable PostgreSQL, on top of satuan (0026) as on the server, with the runtime role's
grants. Only the tests below: the inherited suites run in their own modules. Made-up
products only.
"""
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
import sys
import unittest

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_goods_receipt_postgres import MIGRATIONS, OWNER  # noqa: E402
from test_product_units_postgres import ProductUnitsPostgresTests  # noqa: E402
from test_products_postgres import ADMIN  # noqa: E402

from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions  # noqa: E402
from core.app.goods_receipt import operator_reference  # noqa: E402
from core.app.stock_records import CANCEL_NOT_READY, StockRecords  # noqa: E402

MADE = ("Produk:\nNama: Produk Uji A\nHarga jual: 2.500\nIsi ikat: 50\nBahan:\n"
        "sh ef 565x700 k125/m125/m125; out 2")
BOUGHT = "Produk:\nNama: Produk Uji B\nBeli jadi: 1.000"


class StockRecordsPostgresTests(ProductUnitsPostgresTests):
    def setUp(self):
        super().setUp()
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0033_product_stock_cancel.up.sql").read_text())
        self.records = StockRecords(PostgresGoodsReceiptTransactions(self.dsn))

    def tearDown(self):
        with self.admin() as connection:
            if connection.execute("SELECT 1 FROM information_schema.columns WHERE table_name = "
                                  "'product_stock_movements' AND column_name = 'cancels_movement_id'").fetchone():
                connection.execute("DELETE FROM product_stock_movements WHERE kind = 'CANCEL'")
                connection.execute((MIGRATIONS / "0033_product_stock_cancel.down.sql").read_text())
        super().tearDown()

    def setup_products(self):
        self.add_member(8, "admin")
        self.stock()
        self.say(OWNER, MADE)
        self.say(OWNER, BOUGHT)
        self.record(OWNER, "produksi Produk Uji A 12 ikat")
        self.record(OWNER, "beli jadi Produk Uji B 300 harga 1.000")

    def stock_of(self, name):
        return self.query(f"SELECT stock_qty FROM products WHERE name = '{name}' AND is_active")[0][0]

    def test_hapus_keeps_the_record_and_takes_the_stock_back(self):
        self.setup_products()
        today = date.today()
        purchases = PostgresGoodsReceiptTransactions(self.dsn)
        with purchases() as tx:
            self.assertEqual(tx.product_purchases_between(today - timedelta(days=1), today + timedelta(days=2)),
                             Decimal(300000))
        history = self.records.handle(OWNER, "riwayat beli jadi")[0].text
        self.assertIn("Produk Uji B · +300 pcs · harga Rp1.000/pcs", history)
        picked = self.records.handle(ADMIN, "hapus beli jadi")[0]
        preview = self.records.press(ADMIN, picked.buttons[0][0][1])[0]
        self.assertIn("Stok Produk Uji B: 300 pcs → 0 pcs", preview.text)
        done, notice = self.records.press(ADMIN, preview.buttons[0][1])
        self.assertIn("dihapus", done.text)
        self.assertEqual(notice.chat_id, 42)
        self.assertEqual(self.stock_of("Produk Uji B"), 0)
        self.assertEqual(self.query("SELECT m.kind, m.quantity_delta, m.balance_after, c.kind, "
                                    "m.posting_actor_reference FROM product_stock_movements m "
                                    "JOIN product_stock_movements c ON c.movement_id = m.cancels_movement_id"),
                         [("CANCEL", -300, 0, "PURCHASE", operator_reference(8))])
        with purchases() as tx:  # a cancelled purchase was never bought
            self.assertEqual(tx.product_purchases_between(today - timedelta(days=1), today + timedelta(days=2)), 0)
        self.assertIn("Belum ada catatan beli jadi", self.records.handle(OWNER, "riwayat beli jadi")[0].text)
        again = self.records.press(OWNER, preview.buttons[0][1])[0].text
        self.assertIn("sudah dihapus", again)
        self.assertEqual(self.query("SELECT count(*) FROM product_stock_movements WHERE kind = 'CANCEL'"), [(1,)])

    def test_ubah_cancels_then_sends_the_form_and_sold_stock_is_not_cancelled(self):
        self.setup_products()
        picked = self.records.handle(OWNER, "ubah produksi")[0]
        replies = self.records.press(OWNER, "src:u:" + picked.buttons[0][0][1][5:])
        self.assertIn("lama dibatalkan", replies[0].text)
        self.assertIn("Stok Produk Uji A: 600 pcs (12 ikat) → 0 pcs", replies[0].text)
        self.assertTrue(replies[2].text.startswith("Produksi:\n"))
        self.record(OWNER, "produksi Produk Uji A 2 ikat")
        self.assertEqual(self.stock_of("Produk Uji A"), 100)
        with self.admin() as connection:  # as if 60 were sold since
            connection.execute("UPDATE products SET stock_qty = 40 WHERE name = 'Produk Uji A' AND is_active")
        latest = self.records.handle(OWNER, "hapus produksi")[0].buttons[0][0][1]
        self.assertIn("kurang dari jumlah catatan", self.records.press(OWNER, latest)[0].text)
        self.assertIn("update stok", self.records.press(OWNER, "src:h:" + latest[5:])[0].text)
        self.assertEqual(self.stock_of("Produk Uji A"), 40)

    def test_database_keeps_cancellations_single_and_add_only(self):
        self.setup_products()
        movement = self.query("SELECT movement_id FROM product_stock_movements WHERE kind = 'PRODUCTION'")[0][0]
        with self.assertRaises(psycopg.errors.CheckViolation), self.admin() as connection:
            connection.execute("INSERT INTO product_stock_movements (movement_id, product_id, kind, quantity_delta, "
                               "balance_after, occurred_at, posting_actor_reference) SELECT gen_random_uuid(), "
                               "product_id, 'CANCEL', -1, 0, now(), 'x' FROM products WHERE name = 'Produk Uji A' "
                               "AND is_active")
        insert = ("INSERT INTO product_stock_movements (movement_id, product_id, kind, quantity_delta, balance_after, "
                  "cancels_movement_id, occurred_at, posting_actor_reference) SELECT gen_random_uuid(), product_id, "
                  "'CANCEL', -1, 0, movement_id, now(), 'x' FROM product_stock_movements WHERE movement_id = %s")
        with self.admin() as connection:
            connection.execute(insert, (movement,))
        with self.assertRaises(psycopg.errors.UniqueViolation), self.admin() as connection:
            connection.execute(insert, (movement,))
        with self.assertRaises(psycopg.errors.InsufficientPrivilege), psycopg.connect(self.dsn) as connection:
            connection.execute("DELETE FROM product_stock_movements WHERE kind = 'CANCEL'")
        with self.assertRaises(psycopg.errors.RaiseException), self.admin() as connection:
            connection.execute((MIGRATIONS / "0033_product_stock_cancel.down.sql").read_text())

    def test_before_the_migration(self):
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0033_product_stock_cancel.down.sql").read_text())
        self.setup_products()
        self.assertEqual(self.records.handle(OWNER, "hapus produksi")[0].text, CANCEL_NOT_READY)
        self.assertIn("Produk Uji A", self.records.handle(OWNER, "riwayat produksi")[0].text)


def load_tests(loader, tests, pattern):
    names = [name for name in vars(StockRecordsPostgresTests) if name.startswith("test_")]
    return unittest.TestSuite(StockRecordsPostgresTests(name) for name in names)


if __name__ == "__main__":
    unittest.main()
