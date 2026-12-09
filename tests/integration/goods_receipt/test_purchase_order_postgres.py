"""PO pembelian (migration 0018, rencana 8b) against a real disposable PostgreSQL.

Runs on the stok-menipis setup (migrations up to 0017), with 0018 on top, as
on the server. Only the tests below: the inherited suites run in their own
modules.
"""
from decimal import Decimal
from pathlib import Path
import sys
import unittest

import psycopg
from psycopg import sql

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_goods_receipt_postgres import MIGRATIONS, OWNER, ROOT, WORKER  # noqa: E402
from test_stock_minimums_postgres import ADMIN, StockMinimumsPostgresTests  # noqa: E402

from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions  # noqa: E402
from core.app.goods_receipt import operator_reference  # noqa: E402
from core.app.price_history import PriceHistory  # noqa: E402
from core.app.purchase_order import ONLY_DECIDERS, PurchaseOrder  # noqa: E402

ORDER_GRANTS = (ROOT / "scripts/admin/purchase_orders_runtime_role.sql").read_text()
PO = ("PO pembelian:\nSupplier: PT. Universal Jasa Kemas\nTanggal: 02-09-2026\nNo. PO:\n"
      "DP diminta: 19.439.000\nBarang:\n"
      "EF 1175x525 K125/M125/M125; 6.000; 2.882\n"
      "EF 700x565 K125/M125/M125; 6000 lembar; 1898\n"
      "EF 1175x525 WK 150/M125/M125; 3.000; 3.496")


class PurchaseOrderPostgresTests(StockMinimumsPostgresTests):
    def setUp(self):
        super().setUp()
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0018_purchase_orders.up.sql").read_text())
            connection.execute(ORDER_GRANTS.replace("aios_goods_receipt_runtime", '"' + self.role + '"'))
        transactions = PostgresGoodsReceiptTransactions(self.dsn)
        self.orders = PurchaseOrder(transactions)
        self.history = PriceHistory(transactions, orders=True)

    def tearDown(self):
        with self.admin() as connection:
            if connection.execute("SELECT to_regclass('purchase_orders')").fetchone()[0] is not None:
                connection.execute((MIGRATIONS / "0018_purchase_orders.down.sql").read_text())
        super().tearDown()

    def save(self, actor, message_id, text=PO):
        preview = self.orders.handle(actor, message_id, text)
        self.assertEqual(len(preview), 1, preview)
        data = preview[0].buttons[0][1]
        return preview[0].text, self.orders.press(actor, data)

    def test_po_is_saved_with_warnings_and_feeds_the_price_list(self):
        self.add_member(8, "admin")
        self.add_member(7, "karyawan")
        preview, replies = self.save(OWNER, 50)
        self.assertIn("Nilai PO: Rp39.168.000", preview)
        self.assertIn("• DP diminta Rp19.439.000, padahal 50% dari nilai PO Rp19.584.000 (selisih Rp145.000).",
                      preview)
        self.assertTrue(replies[0].text.startswith("✅ PO tersimpan"))
        self.assertEqual(self.query("SELECT supplier_name, order_date::text, dp_requested, "
                                    "created_by_actor_reference FROM purchase_orders"),
                         [("PT. Universal Jasa Kemas", "2026-09-02", Decimal(19439000), operator_reference(42))])
        self.assertEqual(self.query("SELECT line_number, material_name, quantity, unit_price "
                                    "FROM purchase_order_lines ORDER BY line_number"), [
            (1, "SH EF 1175x525 K125/M125/M125", Decimal(6000), Decimal(2882)),
            (2, "SH EF 700x565 K125/M125/M125", Decimal(6000), Decimal(1898)),
            (3, "SH EF 1175x525 WK150/M125/M125", Decimal(3000), Decimal(3496))])
        self.assertEqual(self.query("SELECT count(*) FROM material_stock"), [(0,)])  # stock never changes
        # The same press again: told it is saved, nothing added.
        again = self.orders.press(OWNER, self.query("SELECT 'po:' || token FROM purchase_order_confirmations")[0][0])
        self.assertTrue(again[0].text.startswith("✅ PO tersimpan"))
        self.assertEqual(self.query("SELECT count(*) FROM purchase_orders"), [(1,)])
        # An Admin's PO: the Owner is told; a second PO that day is flagged.
        preview, replies = self.save(ADMIN, 51, PO.replace("2.882", "3.600"))
        self.assertIn("• PO ganda?", preview)
        self.assertIn("• Barang 1: harga Rp3.600, PO terakhir Rp2.882 (naik 25%).", preview)
        self.assertEqual([reply.chat_id for reply in replies], [8, 42])
        self.assertTrue(replies[1].text.startswith("ℹ️ Budi (Admin) mencatat PO."))
        self.assertEqual(self.orders.handle(WORKER, 52, PO)[0].text, ONLY_DECIDERS)
        overview = self.history.handle(OWNER, "harga")[0].text
        self.assertIn("SH EF 1175x525 K125/M125/M125\n• PT. Universal Jasa Kemas: Rp3.600 (02-09-2026)", overview)
        self.assertIn("SH EF 1175x525 WK150/M125/M125\n• PT. Universal Jasa Kemas: Rp3.496", overview)
        # A size written the other way round is the same sheet.
        one = self.history.handle(OWNER, "harga 525x1175 k125/m125/m125")[0].text
        self.assertIn("📈 Riwayat harga PO\nSH EF 1175x525 K125/M125/M125", one)
        self.assertIn(": Rp3.600 (naik 25%)", one)

    def test_lines_are_add_only_and_role_may_not_change_them(self):
        self.save(OWNER, 50)
        with self.assertRaises(psycopg.errors.InsufficientPrivilege), psycopg.connect(self.dsn) as connection:
            connection.execute("UPDATE purchase_order_lines SET unit_price = 1")
        with self.assertRaises(psycopg.errors.CheckViolation), psycopg.connect(self.dsn) as connection:
            connection.execute("INSERT INTO purchase_order_lines SELECT order_id, 9, 'EF', 100, 100, 'tl k125', "
                               "'x', 1, NULL FROM purchase_orders LIMIT 1")
        with self.admin() as connection:
            connection.execute(sql.SQL("GRANT DELETE ON purchase_orders TO {}").format(sql.Identifier(self.role)))
        with self.assertRaises(PermissionError):
            self.orders.handle(OWNER, 60, "catat po")
        with self.admin() as connection:
            connection.execute(sql.SQL("REVOKE DELETE ON purchase_orders FROM {}").format(sql.Identifier(self.role)))
        self.assertEqual(len(self.orders.handle(OWNER, 60, "catat po")), 2)


def load_tests(loader, tests, pattern):
    names = [name for name in vars(PurchaseOrderPostgresTests) if name.startswith("test_")]
    return unittest.TestSuite(PurchaseOrderPostgresTests(name) for name in names)
