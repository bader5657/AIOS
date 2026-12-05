"""Sisa bahan (migration 0015) against a real disposable PostgreSQL.

The whole goods-receipt suite runs again with 0015 applied (movements now
also come from counts), then the stock-count checks below.
"""
from decimal import Decimal
from pathlib import Path
import sys

import psycopg
from psycopg import sql

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_goods_receipt_postgres import (  # noqa: E402
    FORM, MIGRATIONS, OWNER, ROOT, WORKER, GoodsReceiptPostgresTests,
)

from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions  # noqa: E402
from core.app.goods_receipt import operator_reference  # noqa: E402
from core.app.stock_count import CHANGED, StockCount  # noqa: E402

COUNT_GRANTS = (ROOT / "scripts/admin/stock_counts_runtime_role.sql").read_text()


class StockCountPostgresTests(GoodsReceiptPostgresTests):
    def setUp(self):
        super().setUp()
        self.apply_0015()
        self.counts = StockCount(PostgresGoodsReceiptTransactions(self.dsn))
        self.message = 100

    def apply_0015(self):
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0015_stock_counts.up.sql").read_text())
            connection.execute(COUNT_GRANTS.replace("aios_goods_receipt_runtime", '"' + self.role + '"'))

    def tearDown(self):
        with self.admin() as connection:
            if connection.execute("SELECT to_regclass('stock_counts')").fetchone()[0] is not None:
                # The 0015 down refuses after a count was saved (tested below).
                connection.execute("DELETE FROM inventory_movements WHERE source_count_line_id IS NOT NULL")
                connection.execute("DELETE FROM stock_count_confirmations")
                connection.execute("DELETE FROM stock_count_lines")
                connection.execute("DELETE FROM stock_counts")
                connection.execute((MIGRATIONS / "0015_stock_counts.down.sql").read_text())
        super().tearDown()

    def receive(self):
        self.app.handle(OWNER, 2, "konfirmasi_barang " + self.token(self.app.handle(OWNER, 1, FORM)))

    def report(self, actor, form):
        self.message += 1
        (preview,) = self.counts.handle(actor, self.message, form)
        return preview, self.counts.press(actor, preview.buttons[0][1])

    def test_count_records_usage_and_surplus_with_balances(self):
        self.receive()
        form = self.counts.handle(OWNER, 50, "sisa bahan")[1].text
        self.assertEqual(form, "Sisa bahan:\nBenang: 2,5 roll\nKertas Duplex: 1.500 lembar\nLem Pelangi: 200 kg")
        preview, replies = self.report(OWNER, "Sisa bahan:\nKertas Duplex: 1.200\nLem Pelangi: 210 kg\nBenang: 2,5")
        self.assertIn("(terpakai 300 lembar)", preview.text)
        self.assertIn("(selisih lebih 10 kg, mohon dicek)", preview.text)
        self.assertIn("Benang: 2,5 roll → 2,5 roll (tetap)", preview.text)
        self.assertTrue(replies[0].text.startswith("Sisa bahan tersimpan"))
        self.assertEqual(self.query(
            "SELECT s.name, m.movement_type, m.quantity_delta, m.balance_before, m.balance_after, "
            "m.posting_actor_reference FROM inventory_movements m JOIN material_stock s USING (material_id) "
            "WHERE m.source_count_line_id IS NOT NULL ORDER BY s.name"), [
            ("Kertas Duplex", "USAGE", Decimal(-300), Decimal(1500), Decimal(1200), operator_reference(42)),
            ("Lem Pelangi", "COUNT_SURPLUS", Decimal(10), Decimal(200), Decimal(210), operator_reference(42)),
        ])
        self.assertEqual(self.query("SELECT count(*) FROM stock_count_lines"), [(3,)])
        self.assertEqual(self.query("SELECT state FROM stock_count_confirmations"), [("consumed",)])
        stock = self.app.handle(OWNER, 60, "stok")
        self.assertIn("- Kertas Duplex: 1.200 lembar", stock)
        self.assertIn("- Lem Pelangi: 210 kg", stock)
        self.assertIn("sudah tersimpan", self.counts.press(OWNER, preview.buttons[0][1])[0].text)
        self.assertEqual(self.query("SELECT count(*) FROM stock_counts"), [(1,)])

    def test_karyawan_reports_and_the_owner_is_told(self):
        self.add_member(7, "karyawan")
        self.receive()
        _, replies = self.report(WORKER, "Sisa bahan:\nLem Pelangi: 150")
        self.assertEqual([r.chat_id for r in replies], [7, 42])
        self.assertIn("melaporkan sisa bahan", replies[1].text)
        self.assertEqual(self.query("SELECT created_by_actor_reference FROM stock_counts"),
                         [(operator_reference(7),)])

    def test_receipt_after_the_preview_makes_the_count_stale(self):
        self.receive()
        (preview,) = self.counts.handle(OWNER, 50, "Sisa bahan:\nLem Pelangi: 100")
        self.app.handle(OWNER, 70, "konfirmasi_barang " + self.token(
            self.app.handle(OWNER, 69, "Supplier: A\nBarang:\nLem Pelangi; 5 kg")))
        self.assertEqual(self.counts.press(OWNER, preview.buttons[0][1])[0].text, CHANGED)
        self.assertEqual(self.query("SELECT stock_qty FROM material_stock WHERE name = 'Lem Pelangi'"),
                         [(Decimal(205),)])
        self.assertEqual(self.query("SELECT count(*) FROM stock_counts"), [(0,)])

    def test_runtime_role_cannot_rewrite_counts(self):
        self.receive()
        self.report(OWNER, "Sisa bahan:\nLem Pelangi: 150")
        for statement in ("UPDATE stock_counts SET source_reference = 'x'", "DELETE FROM stock_counts",
                          "UPDATE stock_count_lines SET counted_qty = 1", "DELETE FROM stock_count_lines",
                          "DELETE FROM stock_count_confirmations", "DELETE FROM inventory_movements"):
            with self.subTest(statement=statement), psycopg.connect(self.dsn) as connection:
                with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    connection.execute(statement)
        for privilege in ("UPDATE ON stock_counts", "DELETE ON stock_count_lines",
                          "DELETE ON stock_count_confirmations", "UPDATE (counted_qty) ON stock_count_lines",
                          "UPDATE (source_reference) ON stock_counts"):
            with self.subTest(privilege=privilege):
                with self.admin() as connection:
                    connection.execute(sql.SQL("GRANT " + privilege + " TO {}").format(sql.Identifier(self.role)))
                with self.assertRaises(PermissionError):
                    self.counts.handle(OWNER, 1, "sisa bahan")
                with self.admin() as connection:
                    connection.execute(sql.SQL("REVOKE " + privilege + " FROM {}").format(sql.Identifier(self.role)))

    def test_database_refuses_wrong_movements(self):
        self.receive()
        self.report(OWNER, "Sisa bahan:\nLem Pelangi: 150")
        line = self.query("SELECT count_line_id::text FROM stock_count_lines")[0][0]
        item = self.query("SELECT receipt_item_id::text FROM material_receipt_items LIMIT 1")[0][0]
        base = ("INSERT INTO inventory_movements (movement_id, material_id, movement_type, quantity_delta, unit, "
                "source_receipt_item_id, source_count_line_id, occurred_at, posting_actor_reference, "
                "balance_before, balance_after) SELECT gen_random_uuid(), material_id, %s, %s, 'kg', %s, %s, "
                "now(), 'x', 10, 10 + %s FROM material_stock WHERE name = 'Lem Pelangi'")
        for values in (("USAGE", 5, None, line, 5), ("COUNT_SURPLUS", -5, None, line, -5),
                       ("RECEIPT", 5, None, line, 5), ("USAGE", -5, item, None, -5),
                       ("USAGE", -5, item, line, -5), ("SALE", -5, None, line, -5)):
            with self.subTest(values=values), self.admin() as connection:
                with self.assertRaises(psycopg.errors.CheckViolation):
                    connection.execute(base, values)
        for assignment in ("counted_qty = -1", "system_qty = -1", "unit = 'sheet', counted_qty = 1.5"):
            with self.subTest(assignment=assignment), self.admin() as connection:
                with self.assertRaises(psycopg.errors.CheckViolation):
                    connection.execute("UPDATE stock_count_lines SET " + assignment)

    def test_migration_0015_rolls_back_before_any_count(self):
        self.receive()
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0015_stock_counts.down.sql").read_text())
        self.assertEqual(self.query("SELECT to_regclass('stock_counts')"), [(None,)])
        self.assertIn("Lem Pelangi: 200 kg", self.app.handle(OWNER, 80, "stok"))
        self.apply_0015()
        # A count with no difference makes no movement; it is still history.
        self.report(OWNER, "Sisa bahan:\nLem Pelangi: 200")
        self.assertEqual(self.query("SELECT count(*) FROM inventory_movements WHERE source_count_line_id IS NOT NULL"),
                         [(0,)])
        with self.admin() as connection, self.assertRaises(psycopg.errors.RaiseException):
            connection.execute((MIGRATIONS / "0015_stock_counts.down.sql").read_text())
        self.assertEqual(self.query("SELECT count(*) FROM stock_counts"), [(1,)])

    def test_edit_and_old_cancel_button_against_the_database(self):
        self.receive()
        (old,) = self.counts.handle(OWNER, 50, "Sisa bahan:\nLem Pelangi: 100")
        (new,) = self.counts.handle(OWNER, 51, "Sisa bahan:\nLem Pelangi: 120")
        self.assertIn("tidak berlaku", self.counts.press(OWNER, old.buttons[1][1])[0].text)
        self.assertIsNone(self.counts.invalidate_edit(OWNER, 49))
        self.assertIn("Edit tidak disimpan", self.counts.invalidate_edit(OWNER, 51)[0].text)
        self.assertIn("tidak berlaku", self.counts.press(OWNER, new.buttons[0][1])[0].text)
        self.assertEqual(self.query("SELECT count(*) FROM stock_counts"), [(0,)])
        self.assertEqual(self.query("SELECT state FROM stock_count_confirmations ORDER BY message_id"),
                         [("superseded",), ("superseded",)])


del GoodsReceiptPostgresTests  # run the inherited suite once, through this class
