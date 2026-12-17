"""Hapus pelanggan (migration 0032, Owner 2026-12-17) against a real disposable PostgreSQL, on top of
0027 as on the server, with the runtime role's grants. Only the tests below: the inherited suites run
in their own modules. Made-up customers only.
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_goods_receipt_postgres import MIGRATIONS, OWNER, ROOT  # noqa: E402
from test_products_postgres import ADMIN  # noqa: E402
from test_sales_corrections_postgres import SalesCorrectionsPostgresTests  # noqa: E402
from test_product_units_postgres import NOTA  # noqa: E402

from core.app.goods_receipt import operator_reference  # noqa: E402

HIDE_GRANTS = (ROOT / "scripts/admin/customer_hide_runtime_role.sql").read_text()


class CustomerHidePostgresTests(SalesCorrectionsPostgresTests):
    def migrate(self):
        super().migrate()
        with self.admin() as connection:  # inherited tests undo and redo 0027 alone
            connection.execute("ALTER TABLE customers DROP COLUMN IF EXISTS hidden_at")
            connection.execute((MIGRATIONS / "0032_customer_hidden.up.sql").read_text())
            connection.execute(HIDE_GRANTS.replace("aios_goods_receipt_runtime", '"' + self.role + '"'))

    def tearDown(self):
        with self.admin() as connection:
            hidden = connection.execute(
                "SELECT 1 FROM information_schema.columns WHERE table_name = 'customers' "
                "AND column_name = 'hidden_at'").fetchone()
            if hidden is not None and connection.execute("SELECT to_regclass('sales_changes')").fetchone()[0]:
                connection.execute((MIGRATIONS / "0032_customer_hidden.down.sql").read_text())
        super().tearDown()

    def press(self, actor, data):
        return [reply.text for reply in self.sales.press(actor, data)]

    def ask(self, actor, text):
        (reply,) = self.sales.handle(actor, text)
        return reply

    def test_a_customer_without_orders_is_hidden_and_logged(self):
        reply = self.ask(OWNER, "hapus pelanggan Toko Jaya")
        self.assertIn("Hapus pelanggan Toko Jaya (Malang)?", reply.text)
        self.assertEqual(self.query("SELECT count(*) FROM customers WHERE hidden_at IS NOT NULL"), [(0,)])
        self.assertEqual(self.press(OWNER, reply.buttons[0][1]), ["✅ Pelanggan Toko Jaya (Malang) dihapus dari daftar."])
        self.assertEqual(self.query("SELECT customer_id FROM customers WHERE hidden_at IS NOT NULL"), [("c2",)])
        self.assertEqual(self.query("SELECT kind, target, field, old_value, new_value, changed_by_actor_reference "
                                    "FROM sales_changes"),
                         [("customer", "c2", "hidden", None, "dihapus", operator_reference(OWNER.user_id))])
        listed = self.sell(OWNER, "pelanggan")[0]
        self.assertIn("Toko Makmur", listed)
        self.assertNotIn("Toko Jaya", listed)
        self.assertIn("belum terdaftar", self.sell(OWNER, "ubah pelanggan Toko Jaya")[0])
        self.assertIn("belum terdaftar", self.sell(OWNER, "hapus pelanggan Toko Jaya")[0])

    def test_a_customer_with_an_order_is_kept(self):
        self.order()  # an order for Toko Makmur
        self.assertIn("sudah punya pesanan", self.sell(OWNER, "hapus pelanggan Toko Makmur")[0])
        self.assertEqual(self.query("SELECT count(*) FROM customers WHERE hidden_at IS NOT NULL"), [(0,)])

    def test_an_order_made_after_the_question_stops_the_removal(self):
        self.order()
        reply = self.ask(OWNER, "hapus pelanggan Toko Jaya")
        self.sell(OWNER, NOTA.replace("Toko Makmur", "Toko Jaya"))
        self.assertIn("sudah punya pesanan", self.press(OWNER, reply.buttons[0][1])[0])
        self.assertEqual(self.query("SELECT count(*) FROM customers WHERE hidden_at IS NOT NULL"), [(0,)])

    def test_only_the_owner_and_the_role_is_kept_narrow(self):
        self.add_member(8, "admin")
        self.assertEqual(self.sell(ADMIN, "hapus pelanggan Toko Jaya"), ["Hanya Owner yang bisa menghapus pelanggan."])
        with self.admin() as connection:
            connection.execute(f'GRANT UPDATE (customer_id) ON customers TO "{self.role}"')
        with self.assertRaisesRegex(PermissionError, "overprivileged"):
            self.sell(OWNER, "pelanggan")
        with self.admin() as connection:
            connection.execute(f'REVOKE UPDATE (customer_id) ON customers FROM "{self.role}"')
        self.assertIn("Toko Jaya", self.sell(OWNER, "pelanggan")[0])

    def test_before_0032_it_says_so_and_the_down_migration(self):
        reply = self.ask(OWNER, "hapus pelanggan Toko Jaya")
        self.press(OWNER, reply.buttons[0][1])
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0032_customer_hidden.down.sql").read_text())
        self.assertEqual(self.sell(OWNER, "hapus pelanggan Toko Jaya"),
                         ["Hapus pelanggan belum dipasang di server (migrasi 0032)."])
        self.assertIn("Toko Jaya", self.sell(OWNER, "pelanggan")[0])  # shows again
        self.assertEqual(self.query("SELECT count(*) FROM sales_changes"), [(0,)])


def load_tests(loader, tests, pattern):
    names = [name for name in vars(CustomerHidePostgresTests) if name.startswith("test_")]
    return unittest.TestSuite(CustomerHidePostgresTests(name) for name in names)


if __name__ == "__main__":
    unittest.main()
