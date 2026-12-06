"""Koreksi barang masuk (migration 0016) against a real disposable PostgreSQL.

The goods-receipt and sisa-bahan suites run again with 0016 applied, then
the cancellation checks below.
"""
from decimal import Decimal
from pathlib import Path
import sys

import psycopg
from psycopg import sql

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_goods_receipt_postgres import FORM, MIGRATIONS, OWNER, ROOT  # noqa: E402
from test_stock_count_postgres import StockCountPostgresTests  # noqa: E402

from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions  # noqa: E402
from core.app.customer_registration import Actor  # noqa: E402
from core.app.goods_receipt import operator_reference  # noqa: E402
from core.app.receipt_correction import ReceiptCorrection  # noqa: E402

CANCEL_GRANTS = (ROOT / "scripts/admin/receipt_cancellations_runtime_role.sql").read_text()
ADMIN = Actor(8, 8, "private", False)


class ReceiptCorrectionPostgresTests(StockCountPostgresTests):
    def setUp(self):
        super().setUp()
        self.apply_0016()
        self.correction = ReceiptCorrection(PostgresGoodsReceiptTransactions(self.dsn))

    def apply_0016(self):
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0016_receipt_cancellations.up.sql").read_text())
            connection.execute(CANCEL_GRANTS.replace("aios_goods_receipt_runtime", '"' + self.role + '"'))

    def tearDown(self):
        with self.admin() as connection:
            if connection.execute("SELECT to_regclass('receipt_cancellations')").fetchone()[0] is not None:
                # The 0016 down refuses after a cancellation (tested below).
                connection.execute("DELETE FROM inventory_movements WHERE source_cancelled_item_id IS NOT NULL")
                connection.execute("DELETE FROM receipt_cancellations")
                connection.execute((MIGRATIONS / "0016_receipt_cancellations.down.sql").read_text())
        super().tearDown()

    def first_note(self):
        (listing,) = self.correction.handle(OWNER, "koreksi barang masuk")
        return listing.buttons[0][0][1]

    def test_cancel_takes_stock_back_keeps_history_and_frees_the_number(self):
        self.receive()
        (preview,) = self.correction.press(OWNER, self.first_note())
        self.assertIn("- Lem Pelangi: 200 kg → 0 kg", preview.text)
        replies = self.correction.press(OWNER, preview.buttons[0][1])
        self.assertIn("dibatalkan", replies[0].text)
        self.assertEqual(self.query("SELECT movement_type, quantity_delta, balance_after FROM inventory_movements "
                                    "WHERE source_cancelled_item_id IS NOT NULL ORDER BY quantity_delta"), [
            ("RECEIPT_CANCEL", Decimal(-1500), Decimal(0)),
            ("RECEIPT_CANCEL", Decimal(-200), Decimal(0)),
            ("RECEIPT_CANCEL", Decimal("-2.5"), Decimal(0)),
        ])
        self.assertEqual(self.query("SELECT cancelled_by_actor_reference FROM receipt_cancellations"),
                         [(operator_reference(42),)])
        self.assertEqual(self.query("SELECT count(*) FROM material_receipts"), [(1,)])  # kept as history
        self.assertIn("- Lem Pelangi: 0 kg", self.app.handle(OWNER, 20, "stok"))
        self.assertIn("sudah dibatalkan", self.correction.press(OWNER, preview.buttons[0][1])[0].text)
        self.assertIn("Belum ada barang masuk", self.correction.handle(OWNER, "koreksi barang masuk")[0].text)
        # Recording the right note again is not a duplicate, and its history starts fresh.
        preview = self.app.handle(OWNER, 21, FORM.replace("200 kg", "2.000 kg"))
        self.assertNotIn("Perhatian", preview)

    def test_material_counted_after_the_note_keeps_its_stock(self):
        self.receive()
        self.report(OWNER, "Sisa bahan:\nLem Pelangi: 150")
        (preview,) = self.correction.press(OWNER, self.first_note())
        self.assertIn("Lem Pelangi: stok tetap 150 kg", preview.text)
        self.correction.press(OWNER, preview.buttons[0][1])
        self.assertEqual(self.query("SELECT name, stock_qty FROM material_stock ORDER BY name"), [
            ("Benang", Decimal(0)), ("Kertas Duplex", Decimal(0)), ("Lem Pelangi", Decimal(150))])

    def test_admin_cancels_and_the_owner_is_told_karyawan_cannot(self):
        self.add_member(8, "admin")
        self.add_member(7, "karyawan")
        self.receive()
        self.assertIn("Hanya Owner dan Admin",
                      self.correction.handle(Actor(7, 7, "private", False), "koreksi barang masuk")[0].text)
        data = self.first_note().replace("kb:", "kbc:")
        self.assertEqual(self.correction.press(Actor(7, 7, "private", False), data)[0].text, "Akses ditolak.")
        replies = self.correction.press(ADMIN, data)
        self.assertEqual([r.chat_id for r in replies], [8, 42])
        self.assertEqual(self.query("SELECT cancelled_by_actor_reference FROM receipt_cancellations"),
                         [(operator_reference(8),)])

    def test_typed_number_finds_the_note(self):
        self.receive()
        short = self.query("SELECT left(receipt_id::text, 8) FROM material_receipts")[0][0]
        (preview,) = self.correction.handle(OWNER, "koreksi barang masuk " + short)
        self.assertIn("No. catatan: " + short, preview.text)
        full = self.query("SELECT replace(receipt_id::text, '-', '') FROM material_receipts")[0][0]
        (preview,) = self.correction.handle(OWNER, "koreksi barang masuk " + full[:12])
        self.assertIn("No. catatan: " + short, preview.text)

    def test_runtime_role_cannot_rewrite_cancellations(self):
        self.receive()
        self.correction.press(OWNER, self.first_note().replace("kb:", "kbc:"))
        for statement in ("DELETE FROM receipt_cancellations", "UPDATE receipt_cancellations SET cancelled_at = now()",
                          "UPDATE material_receipts SET status = 'CANCELLED'"):
            with self.subTest(statement=statement), psycopg.connect(self.dsn) as connection:
                with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    connection.execute(statement)
        for privilege in ("DELETE ON receipt_cancellations", "UPDATE (cancelled_at) ON receipt_cancellations"):
            with self.subTest(privilege=privilege):
                with self.admin() as connection:
                    connection.execute(sql.SQL("GRANT " + privilege + " TO {}").format(sql.Identifier(self.role)))
                with self.assertRaises(PermissionError):
                    self.correction.handle(OWNER, "koreksi barang masuk")
                with self.admin() as connection:
                    connection.execute(sql.SQL("REVOKE " + privilege + " FROM {}").format(sql.Identifier(self.role)))

    def test_database_ties_cancel_movements_to_a_cancelled_line(self):
        self.receive()
        item = self.query("SELECT receipt_item_id::text FROM material_receipt_items LIMIT 1")[0][0]
        base = ("INSERT INTO inventory_movements (movement_id, material_id, movement_type, quantity_delta, unit, "
                "source_receipt_item_id, source_cancelled_item_id, occurred_at, posting_actor_reference, "
                "balance_before, balance_after) SELECT gen_random_uuid(), material_id, %s, %s, 'kg', %s, %s, "
                "now(), 'x', 10, 10 + %s FROM material_stock WHERE name = 'Lem Pelangi'")
        for values in (("RECEIPT_CANCEL", 5, None, item, 5), ("RECEIPT_CANCEL", -5, item, item, -5),
                       ("RECEIPT_CANCEL", -5, None, None, -5), ("USAGE", -5, None, item, -5)):
            with self.subTest(values=values), self.admin() as connection:
                with self.assertRaises(psycopg.errors.CheckViolation):
                    connection.execute(base, values)

    def test_supplier_list_does_not_count_cancelled_notes(self):
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0013_suppliers.up.sql").read_text())
            connection.execute((ROOT / "scripts/admin/suppliers_runtime_role.sql").read_text()
                               .replace("aios_goods_receipt_runtime", '"' + self.role + '"'))
            connection.execute((MIGRATIONS / "0014_supplier_changes.up.sql").read_text())
            connection.execute((ROOT / "scripts/admin/supplier_changes_runtime_role.sql").read_text()
                               .replace("aios_goods_receipt_runtime", '"' + self.role + '"'))
        try:
            self.receive()
            tx = PostgresGoodsReceiptTransactions(self.dsn)
            with tx() as t:
                t.register_supplier("Suplier Box", "x")
                self.assertEqual([row[2] for row in t.supplier_counts()], [1])
            self.correction.press(OWNER, self.first_note().replace("kb:", "kbc:"))
            with tx() as t:
                self.assertEqual([row[2] for row in t.supplier_counts()], [0])
        finally:
            with self.admin() as connection:
                connection.execute((MIGRATIONS / "0014_supplier_changes.down.sql").read_text())
                connection.execute((MIGRATIONS / "0013_suppliers.down.sql").read_text())

    def test_migration_0016_rolls_back_before_any_cancellation(self):
        self.receive()
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0016_receipt_cancellations.down.sql").read_text())
        self.assertIn("Lem Pelangi: 200 kg", self.app.handle(OWNER, 30, "stok"))
        self.apply_0016()
        self.correction.press(OWNER, self.first_note().replace("kb:", "kbc:"))
        with self.admin() as connection, self.assertRaises(psycopg.errors.RaiseException):
            connection.execute((MIGRATIONS / "0016_receipt_cancellations.down.sql").read_text())
        self.assertEqual(self.query("SELECT count(*) FROM receipt_cancellations"), [(1,)])


del StockCountPostgresTests  # run the inherited suites once, through this class
