"""Produk dan resep (migration 0022, rencana No 7) and HPP (migration 0023,
rencana No 9) against a real disposable PostgreSQL.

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
from core.app.products import ONLY_DECIDERS, ONLY_OWNER, Products  # noqa: E402

PRODUCT_GRANTS = (ROOT / "scripts/admin/products_runtime_role.sql").read_text()
COST_GRANTS = (ROOT / "scripts/admin/product_costs_runtime_role.sql").read_text()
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


class ProductCostsPostgresTests(ProductsPostgresTests):
    def setUp(self):
        super().setUp()
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0023_product_costs.up.sql").read_text())
            connection.execute(COST_GRANTS.replace("aios_goods_receipt_runtime", '"' + self.role + '"'))

    def tearDown(self):
        with self.admin() as connection:
            if connection.execute("SELECT to_regclass('cost_rates')").fetchone()[0] is not None:
                connection.execute((MIGRATIONS / "0023_product_costs.down.sql").read_text())
        super().tearDown()

    def test_the_owner_reads_the_hpp_from_po_and_note_prices(self):
        self.add_member(8, "admin")
        self.save(OWNER, 50)  # 02-09-2026: EF 700x565 at Rp1.898 a sheet
        self.note(60, "SJ-1", f"{SHEET}; 100 lembar", "Lem Pelangi; 5 kg; 30.000", "Tali Rafia; 2 roll")
        self.assertIn("Biaya tersimpan", self.say(OWNER, "biaya Pond: 135.000 per hari")[0])
        self.say(OWNER, "biaya Listrik: 1.000.000 per bulan")
        self.assertEqual(self.say(ADMIN, "biaya"), [ONLY_OWNER])
        (saved,) = self.say(OWNER, FORM + "\nSambungan: lem\nBeli jadi: 3.000\nKerja:\nPond; 2.000 per hari")
        self.assertIn(f"- {SHEET}: 0,5 lembar × Rp1.898 (PO 02-09-2026) = Rp949\n"
                      "- Lem Pelangi: 0,01 kg × Rp30.000 (surat jalan 05-09-2026) = Rp300\n"
                      "- Pond: Rp135.000 ÷ 2.000 pcs = Rp68\n"
                      "- Listrik: Rp1.000.000 ÷ 20 hari ÷ 2.000 pcs = Rp25\n"
                      "Total HPP: Rp1.342\n"
                      "Beli jadi Rp3.000: bikin sendiri lebih murah Rp1.658 per pcs.\n"
                      "Laba: Rp1.158 per pcs (46% dari harga jual).", saved)
        self.assertEqual(self.query("SELECT joining, buy_price FROM products WHERE is_active"),
                         [("lem", Decimal(3000))])
        self.assertEqual(self.query("SELECT c.name, w.pieces_per_day FROM product_work w JOIN cost_rates c "
                                    "USING (rate_id)"), [("Pond", 2000)])
        self.assertIn("- Box Nasi: HPP Rp1.342 · beli jadi Rp3.000 · jual Rp2.500 · laba Rp1.158",
                      self.say(OWNER, "hpp")[0])
        self.assertNotIn("HPP", self.say(ADMIN, "produk box nasi")[0])
        self.assertIn("masih dipakai", self.say(OWNER, "biaya pond: 0")[0])
        self.assertIn("dihapus", self.say(OWNER, "biaya listrik: 0")[0])
        self.assertEqual(self.query("SELECT name FROM cost_rates"), [("Pond",)])

    def test_costs_are_settings_the_role_cannot_wipe(self):
        self.stock()
        self.say(OWNER, "biaya Pond: 135.000 per hari")
        with self.assertRaises(psycopg.errors.CheckViolation), psycopg.connect(self.dsn) as connection:
            connection.execute("UPDATE cost_rates SET per_month = TRUE")
        with self.assertRaises(psycopg.errors.UniqueViolation), psycopg.connect(self.dsn) as connection:
            connection.execute("INSERT INTO cost_rates VALUES (gen_random_uuid(), ' POND ', 1, FALSE, NULL, now(), 'x')")
        with self.assertRaises(psycopg.errors.InsufficientPrivilege), psycopg.connect(self.dsn) as connection:
            connection.execute("UPDATE product_work SET pieces_per_day = 1")
        for table, privilege in (("cost_rates", "TRUNCATE"), ("product_work", "UPDATE")):
            with self.admin() as connection:
                connection.execute(sql.SQL("GRANT {} ON {} TO {}").format(
                    sql.SQL(privilege), sql.Identifier(table), sql.Identifier(self.role)))
            with self.assertRaises(PermissionError):
                self.say(OWNER, "biaya")
            with self.admin() as connection:
                connection.execute(sql.SQL("REVOKE {} ON {} FROM {}").format(
                    sql.SQL(privilege), sql.Identifier(table), sql.Identifier(self.role)))
        self.assertIn("Pond", self.say(OWNER, "biaya")[0])


def load_tests(loader, tests, pattern):
    suite = unittest.TestSuite()
    for case in (ProductsPostgresTests, ProductCostsPostgresTests):
        suite.addTests(case(name) for name in vars(case) if name.startswith("test_"))
    # 0022 tests again with 0023 on top: products still work.
    suite.addTests(ProductCostsPostgresTests(name) for name in vars(ProductsPostgresTests) if name.startswith("test_"))
    return suite
