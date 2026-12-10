"""Produk dan resep (migration 0022, rencana No 7) against a real disposable
PostgreSQL.

Runs on the surat-jalan-ke-PO setup (migrations up to 0021), with 0022 and
its grants on top, as on the server. Only the tests below: the inherited
suites run in their own modules.
"""
from decimal import Decimal
from pathlib import Path
import sys
import unittest

import psycopg
from psycopg import sql

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_goods_receipt_postgres import MIGRATIONS, OWNER, ROOT  # noqa: E402
from test_purchase_order_receipts_postgres import PurchaseOrderReceiptsPostgresTests  # noqa: E402

from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions  # noqa: E402
from core.app.customer_registration import Actor  # noqa: E402
from core.app.goods_receipt import operator_reference  # noqa: E402
from core.app.products import ONLY_DECIDERS, Products  # noqa: E402

PRODUCT_GRANTS = (ROOT / "scripts/admin/products_runtime_role.sql").read_text()
ADMIN = Actor(8, 8, "private", False)
WORKER = Actor(7, 7, "private", False)
SHEET = "SH EF 700x565 K125/M125/M125"
FORM = ("Produk:\nNama: Box Nasi\nUkuran: 20x20x8 cm\nHarga jual: 2.500\nBahan:\n"
        "sh ef 565x700 k125/m125/m125; out 2\nLem Pelangi; 0,01 kg")


class ProductsPostgresTests(PurchaseOrderReceiptsPostgresTests):
    def setUp(self):
        super().setUp()
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0022_products.up.sql").read_text())
            connection.execute(PRODUCT_GRANTS.replace("aios_goods_receipt_runtime", '"' + self.role + '"'))
        self.products = Products(PostgresGoodsReceiptTransactions(self.dsn))

    def tearDown(self):
        with self.admin() as connection:
            if connection.execute("SELECT to_regclass('products')").fetchone()[0] is not None:
                connection.execute((MIGRATIONS / "0022_products.down.sql").read_text())
        super().tearDown()

    def say(self, actor, text):
        return [reply.text for reply in self.products.handle(actor, text)]

    def stock(self):
        self.note(10, "SJ-1", f"{SHEET}; 100 lembar", "Lem Pelangi; 5 kg", "Tali Rafia; 2 roll")

    def test_products_are_added_changed_and_removed_as_settings(self):
        self.add_member(7, "karyawan")
        self.add_member(8, "admin")
        self.stock()
        (saved,) = self.say(OWNER, FORM)
        self.assertIn(f"✅ Produk tersimpan.\n📦 Box Nasi\nUkuran: 20x20x8 cm\nHarga jual: Rp2.500\nBahan:\n"
                      f"- {SHEET}: out 2 (0,5 lembar per pcs)\n- Lem Pelangi: 0,01 kg per pcs", saved)
        replies = self.products.handle(ADMIN, FORM.replace("out 2", "out 1") + "\nTali Rafia; 0,002 roll")
        self.assertEqual([r.chat_id for r in replies], [8, 42])
        self.assertIn("✅ Produk diperbarui.", replies[0].text)
        self.assertEqual(self.say(WORKER, FORM), [ONLY_DECIDERS])
        self.assertEqual(self.query(
            "SELECT p.name, p.size, p.sale_price, p.updated_by_actor_reference, count(*) FROM products p "
            "JOIN product_materials USING (product_id) GROUP BY 1, 2, 3, 4"),
            [("Box Nasi", "20x20x8 cm", Decimal(2500), operator_reference(8), 3)])
        self.assertEqual(self.query("SELECT line_number, out_count, qty_per_piece FROM product_materials "
                                    "ORDER BY line_number"),
                         [(1, 1, None), (2, None, Decimal("0.010000")), (3, None, Decimal("0.002000"))])
        (listing,) = self.say(WORKER, "produk")
        self.assertEqual(listing.split("\n")[1], "- Box Nasi · 20x20x8 cm · 3 bahan")
        self.assertEqual(self.say(OWNER, "hapus produk BOX nasi"),
                         ["Produk Box Nasi dihapus. Ketik produk untuk melihat daftar."])
        self.assertTrue(self.say(OWNER, "produk")[0].startswith("Belum ada produk."))
        self.assertEqual(self.query("SELECT is_active, (SELECT count(*) FROM product_materials) FROM products"),
                         [(False, 3)])  # kept as history
        self.say(OWNER, FORM)  # the name is free again
        self.assertEqual(self.query("SELECT is_active FROM products ORDER BY is_active"), [(False,), (True,)])

    def test_database_keeps_recipes_whole_and_the_role_add_only(self):
        self.stock()
        self.say(OWNER, FORM)
        with self.assertRaises(psycopg.errors.CheckViolation), psycopg.connect(self.dsn) as connection:
            connection.execute("UPDATE products SET sale_price = 0")
        with self.assertRaises(psycopg.errors.InsufficientPrivilege), psycopg.connect(self.dsn) as connection:
            connection.execute("DELETE FROM products")
        with self.assertRaises(psycopg.errors.InsufficientPrivilege), psycopg.connect(self.dsn) as connection:
            connection.execute("UPDATE product_materials SET out_count = 3")
        with self.assertRaises(psycopg.errors.CheckViolation), self.admin() as connection:
            connection.execute("INSERT INTO product_materials SELECT product_id, 9, "
                               "(SELECT material_id FROM material_stock WHERE name = 'Tali Rafia'), 2, 1 FROM products")
        with self.assertRaises(psycopg.errors.UniqueViolation), self.admin() as connection:
            connection.execute("INSERT INTO products VALUES (gen_random_uuid(), ' box  NASI ', NULL, NULL, TRUE, "
                               "now(), 'x')")
        for table, privilege in (("products", "DELETE"), ("product_materials", "UPDATE")):
            with self.admin() as connection:
                connection.execute(sql.SQL("GRANT {} ON {} TO {}").format(
                    sql.SQL(privilege), sql.Identifier(table), sql.Identifier(self.role)))
            with self.assertRaises(PermissionError):
                self.say(OWNER, "produk")
            with self.admin() as connection:
                connection.execute(sql.SQL("REVOKE {} ON {} FROM {}").format(
                    sql.SQL(privilege), sql.Identifier(table), sql.Identifier(self.role)))
        self.assertIn("Box Nasi", self.say(OWNER, "produk")[0])


def load_tests(loader, tests, pattern):
    names = [name for name in vars(ProductsPostgresTests) if name.startswith("test_")]
    return unittest.TestSuite(ProductsPostgresTests(name) for name in names)
