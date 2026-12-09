"""Goods receipt against a real disposable PostgreSQL (same opt-in as customers)."""
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import os
from pathlib import Path
import re
import sys
from threading import Barrier
import unittest
from unittest.mock import patch
from uuid import uuid4

import psycopg
from psycopg import conninfo, sql

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tests/integration/customer"))
from test_postgres_customer_repository import disposable_parameters  # noqa: E402

from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions, _Transaction  # noqa: E402
from core.app.customer_registration import Actor  # noqa: E402
from core.app.goods_receipt import GoodsReceipt, operator_reference  # noqa: E402
from scripts.bootstrap_business_owner import enroll  # noqa: E402

MIGRATIONS = ROOT / "migrations/postgres"
UP = ("0002_create_material_stock", "0003_create_material_receipt_inventory_movement",
      "0004_add_material_receipt_source_active_uniqueness",
      "0005_add_material_receipt_creator_provenance",
      "0006_create_customers", "0007_customer_registration", "0009_goods_receipt_telegram",
      "0010_business_members", "0011_goods_receipt_members")
OWNER = Actor(42, 42, "private", False)
FORM = ("Supplier: Suplier Box\nNo. Surat Jalan: SJ-01\nTanggal: 01-09-2025\nBarang:\n"
        "Lem Pelangi; 200 kg; 31.000; 40 coli\nKertas Duplex; 1.500 lembar; 2.500\nBenang; 2,5 roll")
GRANTS = ((ROOT / "scripts/admin/goods_receipt_runtime_role.sql").read_text()
          + (ROOT / "scripts/admin/business_members_runtime_role.sql").read_text())
WORKER = Actor(7, 7, "private", False)


class GoodsReceiptPostgresTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parameters = disposable_parameters()

    def admin(self):
        return psycopg.connect(**self.parameters)

    def setUp(self):
        self.role = "aios_goods_test_" + uuid4().hex
        password = uuid4().hex
        with self.admin() as connection:
            # 0005 grants to the material candidate writer, which exists in production.
            if connection.execute("SELECT 1 FROM pg_roles WHERE rolname = 'aios_material_receipt_candidate_writer'").fetchone() is None:
                connection.execute("CREATE ROLE aios_material_receipt_candidate_writer NOLOGIN")
            for name in UP:
                connection.execute((MIGRATIONS / f"{name}.up.sql").read_text())
            connection.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEROLE NOINHERIT").format(
                sql.Identifier(self.role), sql.Literal(password)))
            connection.execute(GRANTS.replace("aios_goods_receipt_runtime", '"' + self.role + '"'))
            enroll(connection, 42, "disposable:synthetic", "disposable:test-approval")
        self.dsn = conninfo.make_conninfo(**dict(self.parameters, user=self.role, password=password))
        self.app = GoodsReceipt(PostgresGoodsReceiptTransactions(self.dsn))

    def tearDown(self):
        with self.admin() as connection:
            # 0011 down would re-add the Owner-only key; dropping the tables makes it moot.
            connection.execute((MIGRATIONS / "0010_business_members.down.sql").read_text())
            connection.execute((MIGRATIONS / "0009_goods_receipt_telegram.down.sql").read_text())
            for name in ("0007_customer_registration", "0006_create_customers",
                         "0005_add_material_receipt_creator_provenance",
                         "0004_add_material_receipt_source_active_uniqueness",
                         "0003_create_material_receipt_inventory_movement", "0002_create_material_stock"):
                connection.execute((MIGRATIONS / f"{name}.down.sql").read_text())
            connection.execute(sql.SQL("REVOKE ALL ON SCHEMA public FROM {}").format(sql.Identifier(self.role)))
            connection.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(self.role)))

    def query(self, statement):
        with self.admin() as connection:
            return connection.execute(statement).fetchall()

    def token(self, reply):
        return re.search(r"konfirmasi_barang ([0-9a-f]{48})$", reply).group(1)

    def test_confirm_records_receipt_items_movements_and_stock_once(self):
        preview = self.app.handle(OWNER, 1, FORM)
        self.assertEqual(preview.count("[bahan baru]"), 3)
        self.assertEqual(self.query("SELECT count(*) FROM material_stock"), [(0,)])
        token = self.token(preview)
        reply = self.app.handle(OWNER, 2, "konfirmasi_barang " + token)
        self.assertEqual(self.app.handle(OWNER, 3, "konfirmasi_barang " + token), reply)
        self.assertEqual(self.query(
            "SELECT supplier_name, document_number, document_date::text, status, confirmed_version, "
            "created_by_actor_reference FROM material_receipts"),
            [("Suplier Box", "SJ-01", "2025-09-01", "POSTED", 1, operator_reference(42))])
        self.assertEqual(self.query(
            "SELECT line_number, total_qty, unit, full_colly_count, qty_per_full_colly, unit_price, line_total, status "
            "FROM material_receipt_items ORDER BY line_number"), [
            (1, Decimal("200"), "kg", 40, Decimal("5"), Decimal("31000"), Decimal("6200000"), "POSTED"),
            (2, Decimal("1500"), "sheet", 0, None, Decimal("2500"), Decimal("3750000"), "POSTED"),
            (3, Decimal("2.5"), "roll", 0, None, None, None, "POSTED"),
        ])
        self.assertEqual(self.query("SELECT count(*) FROM inventory_movements"), [(3,)])
        stock = self.app.handle(OWNER, 4, "stok")
        self.assertIn("- Lem Pelangi: 200 kg", stock)
        self.assertIn("- Kertas Duplex: 1.500 lembar", stock)

    def test_second_receipt_adds_to_existing_material_with_balances(self):
        self.app.handle(OWNER, 2, "konfirmasi_barang " + self.token(self.app.handle(OWNER, 1, FORM)))
        preview = self.app.handle(OWNER, 3, "Supplier: B\nBarang:\n lem  PELANGI ; 50 kg")
        self.assertNotIn("[bahan baru]", preview)
        self.app.handle(OWNER, 4, "konfirmasi_barang " + self.token(preview))
        self.assertEqual(self.query(
            "SELECT name, stock_qty FROM material_stock WHERE unit = 'kg'"), [("Lem Pelangi", Decimal("250"))])
        self.assertEqual(self.query(
            "SELECT balance_before, balance_after FROM inventory_movements WHERE unit = 'kg' ORDER BY balance_after"),
            [(Decimal("0"), Decimal("200")), (Decimal("200"), Decimal("250"))])

    def test_delivery_note_with_loose_colly_and_repeated_material(self):
        # Shaped like a real printed delivery note: one sheet on two lines (two orders).
        form = ("Supplier: Pabrik Sheet\nNo. Surat Jalan: SJ-26093454\nTanggal: 19-09-2026\nBarang:\n"
                "SH EF 700 X 565 K125/M125/M125; 6,072 Lbr; 1.936; 121 coly @ 50 Lbr\n"
                "SH EF 700x565 K125 / M125 / M125; 10,500 Lbr; 1.936; 210 coly @ 50\n")
        preview = self.app.handle(OWNER, 1, form)
        self.assertIn("6.072 lembar (121 coli @ 50 lembar + 1 coli 22 lembar)", preview)
        self.app.handle(OWNER, 2, "konfirmasi_barang " + self.token(preview))
        self.assertEqual(self.query(
            "SELECT full_colly_count, qty_per_full_colly, partial_qty, total_qty FROM material_receipt_items "
            "ORDER BY line_number"), [
            (121, Decimal("50"), Decimal("22"), Decimal("6072")),
            (210, Decimal("50"), Decimal("0"), Decimal("10500")),
        ])
        self.assertEqual(self.query("SELECT name, stock_qty, unit FROM material_stock"),
                         [("SH EF 700x565 K125/M125/M125", Decimal("16572"), "sheet")])
        self.assertEqual(self.query(
            "SELECT balance_before, balance_after FROM inventory_movements ORDER BY balance_after"),
            [(Decimal("0"), Decimal("6072")), (Decimal("6072"), Decimal("16572"))])

    def test_concurrent_confirmation_posts_exactly_once(self):
        token = self.token(self.app.handle(OWNER, 1, FORM))
        barrier = Barrier(2)

        def run(message_id):
            barrier.wait(timeout=10)
            return GoodsReceipt(PostgresGoodsReceiptTransactions(self.dsn)).handle(
                OWNER, message_id, "konfirmasi_barang " + token)

        with ThreadPoolExecutor(max_workers=2) as executor:
            replies = list(executor.map(run, (2, 3)))
        self.assertEqual(replies[0], replies[1])
        self.assertEqual(self.query("SELECT count(*) FROM material_receipts"), [(1,)])
        self.assertEqual(self.query("SELECT sum(stock_qty) FROM material_stock WHERE unit = 'kg'"), [(Decimal("200"),)])

    def test_failure_mid_posting_rolls_back_everything(self):
        token = self.token(self.app.handle(OWNER, 1, FORM))
        with patch.object(_Transaction, "consume", side_effect=RuntimeError("injected")):
            with self.assertRaises(RuntimeError):
                self.app.handle(OWNER, 2, "konfirmasi_barang " + token)
        for table in ("material_receipts", "material_receipt_items", "inventory_movements", "material_stock"):
            self.assertEqual(self.query(f"SELECT count(*) FROM {table}"), [(0,)], table)
        self.assertIn("stok bertambah", self.app.handle(OWNER, 3, "konfirmasi_barang " + token))

    def test_expiry_during_persistence_rolls_back(self):
        token = self.token(self.app.handle(OWNER, 1, FORM))
        original = _Transaction.post_receipt

        def expire(tx, row, reference):
            result = original(tx, row, reference)
            tx.connection.execute(
                "UPDATE goods_receipt_confirmations SET created_at = t.now - INTERVAL '11 minutes', "
                "expires_at = t.now - INTERVAL '1 minute' FROM (SELECT clock_timestamp() AS now) t")
            return result

        with patch.object(_Transaction, "post_receipt", expire), self.assertRaises(RuntimeError):
            self.app.handle(OWNER, 2, "konfirmasi_barang " + token)
        self.assertEqual(self.query("SELECT count(*) FROM material_stock"), [(0,)])

    def test_runtime_role_cannot_rewrite_history_or_enrollment(self):
        self.app.handle(OWNER, 2, "konfirmasi_barang " + self.token(self.app.handle(OWNER, 1, FORM)))
        forbidden = (
            "UPDATE material_receipts SET supplier_name = 'x'",
            "UPDATE material_receipt_items SET total_qty = 1",
            "UPDATE inventory_movements SET quantity_delta = 1",
            "DELETE FROM material_stock",
            "UPDATE material_stock SET name = 'x'",
            "UPDATE business_owner SET active = FALSE",
            "INSERT INTO business_owner (telegram_user_id, verification_evidence, approval_reference) VALUES (7, 'x', 'x')",
            "DELETE FROM goods_receipt_confirmations",
            "SELECT * FROM customers",
        )
        for statement in forbidden:
            with self.subTest(statement=statement), psycopg.connect(self.dsn) as connection:
                with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    connection.execute(statement)

    def test_overprivileged_role_is_refused(self):
        for privilege in ("UPDATE ON material_receipts", "UPDATE ON material_stock",
                          "UPDATE (name) ON material_stock", "UPDATE (is_active) ON material_stock"):
            with self.subTest(privilege=privilege):
                with self.admin() as connection:
                    connection.execute(sql.SQL("GRANT " + privilege + " TO {}").format(sql.Identifier(self.role)))
                with self.assertRaises(PermissionError):
                    self.app.handle(OWNER, 1, "stok")
                with self.admin() as connection:
                    connection.execute(sql.SQL("REVOKE " + privilege + " FROM {}").format(sql.Identifier(self.role)))
        self.assertIn("Stok", self.app.handle(OWNER, 1, "stok"))

    def test_preview_warnings_read_posted_history(self):
        self.app.handle(OWNER, 2, "konfirmasi_barang " + self.token(self.app.handle(OWNER, 1, FORM)))
        preview = self.app.handle(OWNER, 3, "Supplier: suplier  box\nNo. Surat Jalan: sj-01\nBarang:\n"
                                            "lem pelangi; 2.000 kg; 25.000\nKertas Duplex; 1.000 lembar; 2.600")
        self.assertIn("⚠️ Surat jalan ganda? No. sj-01 dari supplier ini sudah tercatat (tanggal 01-09-2025).", preview)
        self.assertNotIn('"lem pelangi": harga', preview)  # 19% is within 20%
        self.assertIn('⚠️ "lem pelangi": 2.000 kg, paling banyak sebelumnya 200 kg.', preview)
        self.assertNotIn('"Kertas Duplex"', preview.split("Perhatian")[1])
        other = self.app.handle(OWNER, 4, "Supplier: Lain\nNo. Surat Jalan: SJ-01\nBarang:\nBenang; 1 roll; 90.000")
        # Same number from another supplier: named, not "this supplier" (6c).
        self.assertIn('⚠️ Surat jalan ganda? No. SJ-01 dari "Suplier Box" sudah tercatat', other)
        self.assertNotIn("dari supplier ini", other)
        # An older receipt written with inner spaces is the same supplier.
        with self.admin() as connection:
            connection.execute("ALTER TABLE material_receipts DISABLE TRIGGER USER")
            connection.execute("UPDATE material_receipts SET supplier_name = 'Suplier   Box'")
            connection.execute("ALTER TABLE material_receipts ENABLE TRIGGER USER")
        self.assertIn("Surat jalan ganda", self.app.handle(OWNER, 5, "Supplier: Suplier Box\nNo. Surat Jalan: SJ-01\n"
                                                                    "Barang:\nBenang; 1 roll"))
        # One delivery note listing a material twice counts as its total.
        self.app.handle(OWNER, 7, "konfirmasi_barang " + self.token(self.app.handle(
            OWNER, 6, "Supplier: B\nBarang:\nKertas Duplex; 6.072 lembar\nKertas Duplex; 10.500 lembar")))
        self.assertNotIn("paling banyak", self.app.handle(OWNER, 8, "Supplier: B\nBarang:\nKertas Duplex; 40.000 lembar"))

    def test_half_priced_item_is_rejected_by_the_database(self):
        self.app.handle(OWNER, 2, "konfirmasi_barang " + self.token(self.app.handle(OWNER, 1, FORM)))
        for assignment in ("line_total = NULL", "unit_price = NULL"):
            with self.subTest(assignment=assignment), self.admin() as connection:
                with self.assertRaises(psycopg.errors.CheckViolation):
                    connection.execute("UPDATE material_receipt_items SET " + assignment + " WHERE line_number = 1")

    def test_inactive_material_is_never_posted(self):
        token = self.token(self.app.handle(OWNER, 1, "Supplier: A\nBarang:\nLem; 1 kg"))
        with self.admin() as connection:
            connection.execute("INSERT INTO material_stock (material_id, name, stock_qty, unit, is_active, updated_at) "
                               "VALUES (gen_random_uuid(), 'Lem', 5, 'kg', FALSE, now())")
        with self.assertRaises(ValueError):
            self.app.handle(OWNER, 2, "konfirmasi_barang " + token)
        self.assertEqual(self.query("SELECT count(*) FROM material_receipts"), [(0,)])
        self.assertIn("dinonaktifkan", self.app.handle(OWNER, 3, "Supplier: A\nBarang:\nlem; 1 kg"))

    def test_non_owner_cannot_read_stock_or_confirm(self):
        token = self.token(self.app.handle(OWNER, 1, FORM))
        stranger = Actor(43, 43, "private", False)
        self.assertEqual(self.app.handle(stranger, 2, "stok"), "Akses ditolak.")
        self.assertEqual(self.app.handle(stranger, 3, "konfirmasi_barang " + token), "Akses ditolak.")
        self.assertEqual(self.query("SELECT count(*) FROM material_receipts"), [(0,)])


    def add_member(self, user_id, role, status="active"):
        with self.admin() as connection:
            connection.execute(
                "INSERT INTO business_members (telegram_user_id, display_name, role, status, requested_at, decided_at) "
                "VALUES (%s, 'Budi', %s, %s, now(), CASE WHEN %s = 'pending' THEN NULL ELSE now() END)",
                (user_id, role, status, status))

    def test_active_member_posts_with_own_reference_and_the_owner_is_told(self):
        self.add_member(7, "karyawan")
        token = self.token(self.app.handle(WORKER, 1, FORM))
        reply = self.app.handle(WORKER, 2, "konfirmasi_barang " + token)
        self.assertIn("Barang masuk tersimpan", reply)
        self.assertEqual(reply.notices[0].chat_id, 42)
        self.assertIn("Budi (Karyawan) mencatat barang masuk", reply.notices[0].text)
        self.assertEqual(self.query("SELECT created_by_actor_reference, confirmation_actor_reference FROM material_receipts"),
                         [(operator_reference(7), operator_reference(7))])
        self.assertEqual(self.query("SELECT owner_id, state FROM goods_receipt_confirmations"), [(7, "consumed")])
        self.assertEqual(getattr(self.app.handle(WORKER, 3, "konfirmasi_barang " + token), "notices", ()), ())

    def test_owner_and_member_drafts_do_not_cancel_each_other(self):
        self.add_member(7, "admin")
        owner_token = self.token(self.app.handle(OWNER, 1, FORM))
        worker_token = self.token(self.app.handle(WORKER, 1, FORM))
        self.assertIn("tersimpan", self.app.handle(OWNER, 2, "konfirmasi_barang " + owner_token))
        self.assertIn("tersimpan", self.app.handle(WORKER, 2, "konfirmasi_barang " + worker_token))
        self.assertEqual(self.query("SELECT count(*) FROM material_receipts"), [(2,)])

    def test_waiting_refused_or_revoked_people_have_no_access(self):
        for user_id, status, role in ((7, "pending", None), (8, "rejected", None), (9, "revoked", "karyawan")):
            self.add_member(user_id, role, status)
            person = Actor(user_id, user_id, "private", False)
            self.assertEqual(self.app.handle(person, 1, "stok"), "Akses ditolak.")
            self.assertFalse(self.app.authorized(person, 1))

    def test_inactive_owner_closes_goods_receipt_for_members_too(self):
        self.add_member(7, "admin")
        self.assertTrue(self.app.authorized(WORKER, 1))
        with self.admin() as connection:
            connection.execute("UPDATE business_owner SET active = FALSE")
        self.assertFalse(self.app.authorized(WORKER, 1))

    def test_migration_0011_rolls_back_after_members_saved_and_keeps_history(self):
        self.add_member(7, "karyawan")
        self.app.handle(OWNER, 1, FORM)
        token = self.token(self.app.handle(WORKER, 1, FORM))
        self.app.handle(WORKER, 2, "konfirmasi_barang " + token)
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0011_goods_receipt_members.down.sql").read_text())
        self.assertEqual(self.query("SELECT owner_id, state FROM goods_receipt_confirmations ORDER BY owner_id"),
                         [(7, "consumed"), (42, "pending")])
        # After the rollback only the Owner can start new drafts again.
        with self.assertRaises(psycopg.errors.ForeignKeyViolation):
            self.app.handle(WORKER, 3, FORM)
        self.assertIn("Periksa barang masuk", self.app.handle(OWNER, 2, FORM))
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0011_goods_receipt_members.up.sql").read_text())
        self.assertIn("Periksa barang masuk", self.app.handle(WORKER, 4, FORM))


if __name__ == "__main__":
    unittest.main()
