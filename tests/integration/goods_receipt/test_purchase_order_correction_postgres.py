"""Koreksi PO (migration 0019) against a real disposable PostgreSQL.

Runs on the PO setup (migrations up to 0018), with 0019 on top, as on the
server. Only the tests below: the inherited suites run in their own modules.
"""
from pathlib import Path
import sys
import unittest

import psycopg
from psycopg import sql

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_goods_receipt_postgres import MIGRATIONS, OWNER, ROOT, WORKER  # noqa: E402
from test_stock_minimums_postgres import ADMIN  # noqa: E402
from test_purchase_order_postgres import PO, PurchaseOrderPostgresTests  # noqa: E402

from core.app.goods_receipt import operator_reference  # noqa: E402
from core.app.purchase_order import KEEP, NOT_INSTALLED, ONLY_DECIDERS  # noqa: E402

CANCEL_GRANTS = (ROOT / "scripts/admin/purchase_order_cancellations_runtime_role.sql").read_text()


class PurchaseOrderCorrectionPostgresTests(PurchaseOrderPostgresTests):
    def setUp(self):
        super().setUp()
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0019_purchase_order_cancellations.up.sql").read_text())
            connection.execute(CANCEL_GRANTS.replace("aios_goods_receipt_runtime", '"' + self.role + '"'))

    def tearDown(self):
        with self.admin() as connection:
            if connection.execute("SELECT to_regclass('purchase_order_cancellations')").fetchone()[0] is not None:
                connection.execute((MIGRATIONS / "0019_purchase_order_cancellations.down.sql").read_text())
        super().tearDown()

    def test_a_wrong_po_is_cancelled_and_no_longer_counts(self):
        self.add_member(8, "admin")
        self.add_member(7, "karyawan")
        self.save(OWNER, 50, PO.replace("1898", "1848"))
        self.save(OWNER, 51)
        listing = self.orders.handle(OWNER, 52, "koreksi po")[0]
        self.assertIn("Pilih PO yang salah", listing.text)
        self.assertEqual(len(listing.buttons), 2)
        self.assertIn("Rp39.168.000", listing.buttons[0][0][0])  # newest first
        self.assertIn("Rp38.868.000", listing.buttons[1][0][0])
        preview = self.orders.press(ADMIN, listing.buttons[1][0][1])[0]
        self.assertIn("2. SH EF 700x565 K125/M125/M125 — 6.000 lembar × Rp1.848", preview.text)
        self.assertEqual(self.orders.press(ADMIN, KEEP)[0].text, "Tidak ada PO yang dibatalkan.")
        replies = self.orders.press(ADMIN, preview.buttons[0][1])
        self.assertEqual([reply.chat_id for reply in replies], [8, 42])
        self.assertIn("dibatalkan", replies[0].text)
        self.assertEqual(self.query("SELECT cancelled_by_actor_reference FROM purchase_order_cancellations"),
                         [(operator_reference(8),)])
        again = self.orders.press(OWNER, preview.buttons[0][1])[0].text
        self.assertTrue(again.startswith("PO ini sudah dibatalkan."))
        self.assertEqual(self.query("SELECT count(*) FROM purchase_order_cancellations"), [(1,)])
        self.assertEqual(len(self.orders.handle(OWNER, 53, "koreksi po")[0].buttons), 1)
        # Kept as history, gone from prices and from the same-day check.
        self.assertEqual(self.query("SELECT count(*) FROM purchase_orders"), [(2,)])
        one = self.history.handle(OWNER, "harga 700x565")[0].text
        self.assertIn("Rp1.898", one)
        self.assertNotIn("1.848", one)
        short = self.query("SELECT replace(order_id::text, '-', '') FROM purchase_orders o "
                           "WHERE NOT EXISTS (SELECT 1 FROM purchase_order_cancellations x "
                           "WHERE x.order_id = o.order_id)")[0][0][:8]
        found = self.orders.handle(OWNER, 54, "koreksi po " + short)[0]
        self.assertTrue(found.text.startswith("🗑 Batalkan PO ini?"))
        self.assertEqual(self.orders.handle(WORKER, 55, "koreksi po")[0].text, ONLY_DECIDERS)

    def test_a_po_without_every_price_says_its_value_is_partial(self):
        self.save(OWNER, 50, PO.replace("; 1898", ""))
        self.save(OWNER, 51, PO.replace("; 2.882", "").replace("; 1898", "").replace("; 3.496", ""))
        listing = self.orders.handle(OWNER, 52, "koreksi po")[0]
        self.assertTrue(listing.buttons[0][0][0].endswith("tanpa harga"))
        self.assertTrue(listing.buttons[1][0][0].endswith("Rp27.780.000+"))
        empty = self.orders.press(OWNER, listing.buttons[0][0][1])[0].text
        self.assertIn("💰 Nilai PO: belum ada harga", empty)
        self.assertIn(" × (tanpa harga)", empty)
        part = self.orders.press(OWNER, listing.buttons[1][0][1])[0].text
        self.assertIn("💰 Nilai PO: Rp27.780.000 (sebagian tanpa harga)", part)

    def test_cancellations_are_add_only_and_need_the_migration(self):
        self.save(OWNER, 50)
        with self.admin() as connection:
            connection.execute(sql.SQL("GRANT DELETE ON purchase_order_cancellations TO {}").format(
                sql.Identifier(self.role)))
        with self.assertRaises(PermissionError):
            self.orders.handle(OWNER, 60, "koreksi po")
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0019_purchase_order_cancellations.down.sql").read_text())
        self.assertEqual(self.orders.handle(OWNER, 61, "koreksi po")[0].text, NOT_INSTALLED)
        with self.assertRaises(psycopg.errors.UndefinedTable), psycopg.connect(self.dsn) as connection:
            connection.execute("SELECT 1 FROM purchase_order_cancellations")


def load_tests(loader, tests, pattern):
    names = [name for name in vars(PurchaseOrderCorrectionPostgresTests) if name.startswith("test_")]
    return unittest.TestSuite(PurchaseOrderCorrectionPostgresTests(name) for name in names)
