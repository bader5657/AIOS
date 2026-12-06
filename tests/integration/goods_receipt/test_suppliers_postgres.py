"""Supplier list (migration 0013) against a real disposable PostgreSQL.

The whole goods-receipt suite runs again with the supplier list on, then the
supplier-specific checks below.
"""
from pathlib import Path
import sys
import unittest

import psycopg
from psycopg import sql

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_goods_receipt_postgres import (  # noqa: E402
    FORM, MIGRATIONS, OWNER, ROOT, WORKER, GoodsReceiptPostgresTests,
)

from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions  # noqa: E402
from core.app.customer_registration import Actor  # noqa: E402
from core.app.goods_receipt import GoodsReceipt, operator_reference  # noqa: E402
from core.app.suppliers import Suppliers  # noqa: E402

SUPPLIER_GRANTS = (ROOT / "scripts/admin/suppliers_runtime_role.sql").read_text()
CHANGE_GRANTS = (ROOT / "scripts/admin/supplier_changes_runtime_role.sql").read_text()
ADMIN = Actor(8, 8, "private", False)


class SupplierPostgresTests(GoodsReceiptPostgresTests):
    def setUp(self):
        super().setUp()
        self.apply_0013()
        self.app = GoodsReceipt(PostgresGoodsReceiptTransactions(self.dsn), suppliers=True)
        self.suppliers = Suppliers(PostgresGoodsReceiptTransactions(self.dsn))
        self.message = 100

    def apply_0013(self):
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0013_suppliers.up.sql").read_text())
            connection.execute(SUPPLIER_GRANTS.replace("aios_goods_receipt_runtime", '"' + self.role + '"'))
            connection.execute((MIGRATIONS / "0014_supplier_changes.up.sql").read_text())
            connection.execute(CHANGE_GRANTS.replace("aios_goods_receipt_runtime", '"' + self.role + '"'))

    def drop_0013(self):
        with self.admin() as connection:
            # Not the 0014 down: it refuses after a merged name was reused (tested below).
            connection.execute("DROP TABLE IF EXISTS supplier_events")
            connection.execute("DROP FUNCTION IF EXISTS reject_supplier_event_mutation()")
            if connection.execute("SELECT to_regclass('suppliers')").fetchone()[0] is not None:
                connection.execute((MIGRATIONS / "0013_suppliers.down.sql").read_text())

    def tearDown(self):
        self.drop_0013()
        super().tearDown()

    def save(self, actor, supplier):
        self.message += 2
        preview = self.app.handle(actor, self.message, f"Supplier: {supplier}\nBarang:\nKertas; 10 lembar")
        return preview, self.app.handle(actor, self.message + 1, "konfirmasi_barang " + self.token(preview))

    def test_spellings_count_once_and_similar_names_wait(self):
        self.add_member(8, "admin")
        self.save(OWNER, "PT  Maju Jaya")
        preview, _ = self.save(ADMIN, "pt maju JAYA")
        self.assertIn('[terdaftar sebagai "PT Maju Jaya"]', preview)
        _, reply = self.save(ADMIN, "Maju-Jaya")
        question = reply.notices[-1]
        self.assertEqual(question.chat_id, 8)
        name_id = int(question.buttons[0][1].rsplit(":", 1)[1])
        self.assertEqual(self.query("SELECT name, created_by_actor_reference FROM suppliers"),
                         [("PT Maju Jaya", operator_reference(42))])
        listing = self.suppliers.handle(OWNER, "supplier")
        self.assertIn("- PT Maju Jaya — 2 surat jalan", listing[0].text)
        self.assertIn("Belum ada di daftar: 1 nama.", listing[0].text)
        self.assertEqual(listing[1].buttons, ((("✏️ PT Maju Jaya", "sp:ubah:1"), ("🔗 Gabung", "sp:pilih:1")),))
        self.assertEqual(listing[2].buttons, question.buttons)
        reply = self.suppliers.decide(OWNER, question.buttons[1][1])
        self.assertEqual(reply[0].text, "Maju-Jaya dicatat sebagai supplier PT Maju Jaya.")
        self.assertIn("- PT Maju Jaya — 3 surat jalan", self.suppliers.handle(OWNER, "supplier")[0].text)
        self.assertIn("Tidak ada yang diubah", self.suppliers.decide(ADMIN, f"sp:baru:{name_id}")[0].text)
        self.assertEqual(self.query("SELECT count(*) FROM suppliers"), [(1,)])

    def test_duplicate_warning_knows_every_spelling_of_a_supplier(self):
        self.message += 2
        preview = self.app.handle(OWNER, self.message, FORM)
        self.app.handle(OWNER, self.message + 1, "konfirmasi_barang " + self.token(preview))
        self.save(OWNER, "Box Abadi")
        self.suppliers.handle(OWNER, "gabung supplier Box Abadi ke Suplier Box")
        self.message += 2
        preview = self.app.handle(OWNER, self.message, "Supplier: Box Abadi\nNo. Surat Jalan: SJ-01\nBarang:\nBenang; 1 roll")
        self.assertIn("Surat jalan ganda? No. SJ-01", preview)

    def test_karyawan_saves_and_owner_and_admins_choose(self):
        self.add_member(7, "karyawan")
        self.add_member(8, "admin")
        _, reply = self.save(WORKER, "Toko Baru")
        self.assertEqual([n.chat_id for n in reply.notices], [42, 42, 8])
        self.assertEqual(self.query("SELECT count(*) FROM material_receipts"), [(1,)])
        self.assertEqual(self.query("SELECT count(*) FROM suppliers"), [(0,)])
        data = reply.notices[1].buttons[0][1]
        self.assertEqual(self.suppliers.decide(WORKER, data)[0].text, "Akses ditolak.")
        self.assertIn("ditambahkan", self.suppliers.decide(ADMIN, data)[0].text)
        self.assertEqual(self.query(
            "SELECT s.name, n.decided_by_actor_reference FROM supplier_names n JOIN suppliers s USING (supplier_id)"),
            [("Toko Baru", operator_reference(8))])
        self.assertIn("Tidak ada yang diubah", self.suppliers.decide(OWNER, data)[0].text)
        self.assertIn("Toko Baru — 1 surat jalan", self.suppliers.handle(WORKER, "supplier")[0].text)

    def test_existing_receipts_are_listed_by_exact_name_only(self):
        self.drop_0013()
        old = GoodsReceipt(PostgresGoodsReceiptTransactions(self.dsn))
        for number, name in enumerate(("Suplier Box", "suplier  BOX", "CV Suplier Box", "Lain")):
            preview = old.handle(OWNER, 10 + 2 * number, f"Supplier: {name}\nBarang:\nKertas; 1 lembar")
            old.handle(OWNER, 11 + 2 * number, "konfirmasi_barang " + self.token(preview))
        self.apply_0013()
        self.assertEqual(self.query("SELECT name FROM suppliers ORDER BY supplier_id"),
                         [("suplier BOX",), ("CV Suplier Box",), ("Lain",)])
        listing = self.suppliers.handle(OWNER, "supplier")[0].text
        self.assertIn("- suplier BOX — 2 surat jalan", listing)
        self.assertIn("- CV Suplier Box — 1 surat jalan", listing)

    def test_runtime_role_cannot_delete_or_rename(self):
        self.save(OWNER, "Toko Baru")
        for statement in ("DELETE FROM suppliers", "UPDATE suppliers SET created_at = now()",
                          "UPDATE suppliers SET created_by_actor_reference = 'x'", "DELETE FROM supplier_names",
                          "TRUNCATE supplier_names", "DELETE FROM supplier_events"):
            with self.subTest(statement=statement), psycopg.connect(self.dsn) as connection:
                with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    connection.execute(statement)
        for privilege in ("UPDATE ON suppliers", "UPDATE (created_by_actor_reference) ON suppliers",
                          "DELETE ON suppliers", "DELETE ON supplier_names", "UPDATE ON supplier_events"):
            with self.subTest(privilege=privilege):
                with self.admin() as connection:
                    connection.execute(sql.SQL("GRANT " + privilege + " TO {}").format(sql.Identifier(self.role)))
                with self.assertRaises(PermissionError):
                    self.app.handle(OWNER, 1, "stok")
                with self.admin() as connection:
                    connection.execute(sql.SQL("REVOKE " + privilege + " FROM {}").format(sql.Identifier(self.role)))

    def test_rename_and_merge_keep_history_and_count_once(self):
        self.add_member(8, "admin")
        self.save(OWNER, "suplier box")
        self.save(OWNER, "Box Abadi")
        reply = self.suppliers.handle(ADMIN, "ganti nama supplier Suplier Box menjadi PT Suplier Box")
        self.assertEqual([r.chat_id for r in reply], [8, 42])
        preview, _ = self.save(OWNER, "pt suplier box")
        self.assertIn('[terdaftar sebagai "PT Suplier Box"]', preview)
        reply = self.suppliers.handle(OWNER, "gabung supplier Box Abadi ke PT Suplier Box")
        self.assertIn("digabung ke PT Suplier Box", reply[0].text)
        listing = self.suppliers.handle(OWNER, "supplier")[0].text
        self.assertIn("Daftar supplier (1):\n- PT Suplier Box — 3 surat jalan", listing)
        _, again = self.save(OWNER, "Box Abadi")  # the merged spelling keeps counting
        self.assertEqual(again.notices, ())
        self.assertEqual(self.query("SELECT action, old_name, new_name, actor_reference FROM supplier_events ORDER BY event_id"),
                         [("rename", "suplier box", "PT Suplier Box", operator_reference(8)),
                          ("merge", "Box Abadi", None, operator_reference(42))])
        self.assertEqual(self.query("SELECT supplier_name FROM material_receipts ORDER BY received_at"),
                         [("suplier box",), ("Box Abadi",), ("pt suplier box",), ("Box Abadi",)])
        with self.admin() as connection, self.assertRaises(psycopg.errors.RaiseException):
            connection.execute("DELETE FROM supplier_events")

    def test_similar_suppliers_merge_by_button_and_names_can_be_reused(self):
        self.save(OWNER, "Sinar Kertas")
        self.save(OWNER, "Toko Baru")
        with self.admin() as connection:
            connection.execute("INSERT INTO suppliers (name, created_at, created_by_actor_reference) "
                               "VALUES ('CV Sinar Kertas', now(), 'x')")
        listing = self.suppliers.handle(OWNER, "supplier")
        buttons = listing[-1].buttons
        self.assertEqual(len(buttons), 2)
        self.assertIn("digabung", self.suppliers.decide(OWNER, buttons[0][1])[0].text)
        self.assertIn("mungkin sudah digabung", self.suppliers.decide(OWNER, buttons[1][1])[0].text)
        self.assertEqual(self.query("SELECT count(*) FROM suppliers WHERE merged_into_supplier_id IS NULL"), [(2,)])
        # A merged supplier's name may be given to the one in use.
        merged = self.query("SELECT name FROM suppliers WHERE merged_into_supplier_id IS NOT NULL")[0][0]
        kept = self.query("SELECT name FROM suppliers WHERE merged_into_supplier_id IS NULL AND name <> 'Toko Baru'")[0][0]
        reply = self.suppliers.handle(OWNER, f"ganti nama supplier {kept} menjadi {merged}")
        self.assertIn(f"sekarang bernama {merged}", reply[0].text)
        # Then the 0014 rollback stops instead of breaking the names (documented).
        with self.admin() as connection, self.assertRaises(psycopg.errors.UniqueViolation):
            connection.execute((MIGRATIONS / "0014_supplier_changes.down.sql").read_text())

    def test_rename_and_merge_by_buttons(self):
        self.save(OWNER, "suplier box")
        self.save(OWNER, "Lain Sekali")
        (prompt,) = self.suppliers.decide(OWNER, "sp:ubah:1")
        self.assertIn("sekarang bernama PT Suplier Box",
                      self.suppliers.rename_reply(OWNER, prompt.text, "PT Suplier Box")[0].text)
        (choice,) = self.suppliers.decide(OWNER, "sp:pilih:2")
        self.assertEqual(choice.buttons, ((("→ PT Suplier Box", "sp:gabung:2:1"),),))
        self.assertIn("digabung ke PT Suplier Box", self.suppliers.decide(OWNER, "sp:gabung:2:1")[0].text)
        self.assertIn("- PT Suplier Box — 2 surat jalan", self.suppliers.handle(OWNER, "supplier")[0].text)
        self.assertEqual(self.query("SELECT action FROM supplier_events ORDER BY event_id"), [("rename",), ("merge",)])

    def test_migration_0014_rolls_back(self):
        self.save(OWNER, "Toko Baru")
        self.suppliers.handle(OWNER, "ganti nama supplier Toko Baru menjadi Toko Baru Jaya")
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0014_supplier_changes.down.sql").read_text())
        self.assertEqual(self.query("SELECT name FROM suppliers"), [("Toko Baru Jaya",)])
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0014_supplier_changes.up.sql").read_text())
            connection.execute(CHANGE_GRANTS.replace("aios_goods_receipt_runtime", '"' + self.role + '"'))
        self.assertIn("Toko Baru Jaya — 1 surat jalan", self.suppliers.handle(OWNER, "supplier")[0].text)

    def test_bad_names_are_refused_by_the_database(self):
        with self.admin() as connection:
            for statement in ("INSERT INTO suppliers (name, created_at, created_by_actor_reference) VALUES (' A', now(), 'x')",
                              "INSERT INTO supplier_names (name_key, sample_name, created_at) VALUES ('b', 'A', now())",
                              "INSERT INTO supplier_names (name_key, sample_name, created_at, decided_at) VALUES ('a', 'A', now(), now())"):
                with self.subTest(statement=statement), self.assertRaises(psycopg.errors.CheckViolation):
                    with connection.transaction():
                        connection.execute(statement)

    def test_migration_0013_rolls_back_and_receipts_stay(self):
        self.save(OWNER, "Toko Baru")
        self.drop_0013()
        self.assertEqual(self.query("SELECT supplier_name FROM material_receipts"), [("Toko Baru",)])
        old = GoodsReceipt(PostgresGoodsReceiptTransactions(self.dsn))
        self.assertIn("Stok", old.handle(OWNER, 1, "stok"))  # works again without the supplier list
        self.apply_0013()
        self.assertEqual(self.query("SELECT name FROM suppliers"), [("Toko Baru",)])


del GoodsReceiptPostgresTests  # its tests run in their own module


if __name__ == "__main__":
    unittest.main()
