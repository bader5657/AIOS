"""Stok menipis (migration 0017) against a real disposable PostgreSQL.

Runs on the daily-recap setup (migrations up to 0016), with 0017 on top, as
on the server. Only the tests below: the inherited suites run in their own
modules.
"""
from datetime import datetime
from decimal import Decimal
from pathlib import Path
import sys
import unittest

import psycopg
from psycopg import sql

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_goods_receipt_postgres import FORM, MIGRATIONS, OWNER, ROOT, WORKER  # noqa: E402
from test_daily_recap_postgres import DailyRecapPostgresTests, recap  # noqa: E402

from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions  # noqa: E402
from core.app.customer_registration import Actor  # noqa: E402
from core.app.goods_receipt import GoodsReceipt, operator_reference  # noqa: E402
from core.app.stock_count import StockCount  # noqa: E402
from core.app.stock_minimums import ONLY_DECIDERS, StockMinimums  # noqa: E402

MINIMUM_GRANTS = (ROOT / "scripts/admin/material_minimums_runtime_role.sql").read_text()
ADMIN = Actor(8, 8, "private", False)


class StockMinimumsPostgresTests(DailyRecapPostgresTests):
    def setUp(self):
        super().setUp()
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0017_material_minimums.up.sql").read_text())
            connection.execute(MINIMUM_GRANTS.replace("aios_goods_receipt_runtime", '"' + self.role + '"'))
        transactions = PostgresGoodsReceiptTransactions(self.dsn)
        self.minimums = StockMinimums(transactions)
        self.app = GoodsReceipt(transactions, minimums=True)
        self.counts = StockCount(transactions, minimums=True)

    def tearDown(self):
        with self.admin() as connection:
            if connection.execute("SELECT to_regclass('material_minimums')").fetchone()[0] is not None:
                connection.execute((MIGRATIONS / "0017_material_minimums.down.sql").read_text())
        super().tearDown()

    def say(self, actor, text):
        return [reply.text for reply in self.minimums.handle(actor, text)]

    def test_minimums_warn_in_stock_counts_and_recap(self):
        self.add_member(7, "karyawan")
        self.add_member(8, "admin")
        self.receive()
        self.assertIn("Stok sekarang 1.500 lembar.\nKetik", self.say(OWNER, "batas kertas duplex: 1.000")[0])
        replies = self.minimums.handle(ADMIN, "batas Lem Pelangi: 300 kg")
        self.assertEqual([r.chat_id for r in replies], [8, 42])
        self.assertIn("⚠️ Stok sudah menipis", replies[0].text)
        self.assertEqual(self.say(WORKER, "batas Benang: 1"), [ONLY_DECIDERS])
        self.assertEqual(self.query("SELECT s.name, n.min_qty, n.updated_by_actor_reference FROM material_minimums n "
                                    "JOIN material_stock s USING (material_id) ORDER BY s.name"), [
            ("Kertas Duplex", Decimal(1000), operator_reference(42)),
            ("Lem Pelangi", Decimal(300), operator_reference(8))])
        self.assertTrue(self.app.handle(OWNER, 30, "stok").startswith(
            "⚠️ Stok menipis (di bawah atau sama dengan batas):\n"
            "- Lem Pelangi: stok 200 kg (batas 300 kg)\n\nStok bahan:\n"))
        _, replies = self.report(WORKER, "Sisa bahan:\nKertas Duplex: 900\nBenang: 2,5")
        self.assertIn("- Kertas Duplex: stok 900 lembar (batas 1.000 lembar)\nKetik stok", replies[0].text)
        self.assertNotIn("Lem Pelangi: stok", replies[0].text)  # low, but not counted
        self.assertTrue(replies[1].text.endswith("- Kertas Duplex: stok 900 lembar (batas 1.000 lembar)"))
        self.assertIn("Lem Pelangi: batas 300 kg, stok 200 kg ⚠️ menipis", self.say(WORKER, "batas stok")[0])
        today = datetime.now(recap.ZONE).date()
        with self.admin() as connection:
            connection.execute("SET TRANSACTION READ ONLY")
            data = recap.parse(connection.execute(
                f"SELECT ({recap.recap_sql(today, minimums=True)})::text").fetchone()[0])
        text = "\n".join(recap.build(today, data))
        self.assertIn("📉 2 bahan stoknya menipis.", text)
        self.assertIn("- Kertas Duplex: stok 900 lembar (batas 1.000 lembar)\n"
                      "- Lem Pelangi: stok 200 kg (batas 300 kg)", text)
        self.assertEqual(self.say(OWNER, "batas lem pelangi: 0"), [
            "Batas stok Lem Pelangi dihapus.\nKetik batas stok untuk melihat semua batas."])
        self.assertEqual(self.query("SELECT count(*) FROM material_minimums"), [(1,)])

    def test_minimum_must_be_positive_and_role_may_not_truncate(self):
        self.receive()
        with self.assertRaises(psycopg.errors.CheckViolation), psycopg.connect(self.dsn) as connection:
            connection.execute("INSERT INTO material_minimums SELECT material_id, 0, now(), 'x' "
                               "FROM material_stock LIMIT 1")
        with self.admin() as connection:
            connection.execute(sql.SQL("GRANT TRUNCATE ON material_minimums TO {}").format(sql.Identifier(self.role)))
        with self.assertRaises(PermissionError):
            self.say(OWNER, "batas stok")
        with self.admin() as connection:
            connection.execute(sql.SQL("REVOKE TRUNCATE ON material_minimums FROM {}").format(
                sql.Identifier(self.role)))
        self.assertEqual(self.say(OWNER, "batas Benang: 1 roll")[0].split("\n")[0],
                         "Batas stok Benang: 1 roll. Stok sekarang 2,5 roll.")

    def test_without_the_flag_stock_reads_no_minimums(self):
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0017_material_minimums.down.sql").read_text())
        self.receive()
        stock = GoodsReceipt(PostgresGoodsReceiptTransactions(self.dsn)).handle(OWNER, 30, "stok")
        self.assertTrue(stock.startswith("Stok bahan:\n"))
        today = datetime.now(recap.ZONE).date()
        with self.admin() as connection:
            data = recap.parse(connection.execute(f"SELECT ({recap.recap_sql(today)})::text").fetchone()[0])
        self.assertNotIn("low", data)


def load_tests(loader, tests, pattern):
    names = [name for name in vars(StockMinimumsPostgresTests) if name.startswith("test_")]
    return unittest.TestSuite(StockMinimumsPostgresTests(name) for name in names)
