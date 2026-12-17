"""Ubah / hapus dompet dan catatan uang lewat tombol (migration 0034, rencana M1b-4) against a
real disposable PostgreSQL, on top of keuangan (0028) as on the server, with the runtime role's
grants. Only the tests below: the inherited suites run in their own modules. Made-up amounts only.
"""
from pathlib import Path
import sys
import unittest

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_goods_receipt_postgres import MIGRATIONS, OWNER, ROOT  # noqa: E402
from test_finance_postgres import FinancePostgresTests  # noqa: E402

from core.app.finance import CHANGES_NOT_READY  # noqa: E402
from core.app.goods_receipt import operator_reference  # noqa: E402

CHANGE_GRANTS = (ROOT / "scripts/admin/finance_wallet_changes_runtime_role.sql").read_text()


class FinanceMenuPostgresTests(FinancePostgresTests):
    def setUp(self):
        super().setUp()
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0034_finance_wallet_changes.up.sql").read_text())
            connection.execute(CHANGE_GRANTS.replace("aios_goods_receipt_runtime", '"' + self.role + '"'))

    def tearDown(self):
        with self.admin() as connection:
            if connection.execute("SELECT to_regclass('finance_wallet_changes')").fetchone()[0] is not None:
                connection.execute((MIGRATIONS / "0034_finance_wallet_changes.down.sql").read_text())
        super().tearDown()

    def press(self, data):
        return [reply.text for reply in self.finance.press(OWNER, data)]

    def test_rename_and_close_a_wallet(self):
        self.money(OWNER, "buat dompet Kas Uji usaha 100rb")
        self.money(OWNER, "buat dompet Bank Uji usaha 0")
        self.assertIn("sekarang bernama Kas Baru", self.money(OWNER, "ganti nama dompet Kas Uji menjadi Kas Baru")[0])
        self.money(OWNER, "keluar 10rb listrik dari Kas Baru")
        self.assertIn("Saldo Kas Baru masih", self.press("fw:h:1")[0])
        self.money(OWNER, "pindah 90rb dari Kas Baru ke Bank Uji")
        self.assertIn("Hapus dompet Kas Baru?", self.press("fw:h:1")[0])
        self.assertIn("dihapus", self.press("fwc:h:1")[0])
        (wallets,) = self.money(OWNER, "dompet")
        self.assertNotIn("Kas Baru", wallets)
        self.assertIn("Bank Uji (usaha): Rp90.000", wallets)
        self.assertEqual(self.query("SELECT change, old_name, new_name, changed_by_actor_reference "
                                    "FROM finance_wallet_changes ORDER BY change_id"),
                         [("rename", "Kas Uji", "Kas Baru", operator_reference(42)),
                          ("close", "Kas Baru", None, operator_reference(42))])
        self.assertIn("sudah ada dompet", self.money(OWNER, "ganti nama dompet Bank Uji menjadi kas baru")[0])
        with self.assertRaises(psycopg.errors.CheckViolation):
            with self.admin() as connection:
                connection.execute("UPDATE finance_wallets SET sales_method = 'tunai' WHERE wallet_id = 1")

    def test_cancel_and_retype_an_entry(self):
        self.money(OWNER, "buat dompet Kas Uji usaha 100rb")
        self.money(OWNER, "keluar 10rb listrik dari Kas Uji")
        replies = self.press("fec:u:1")
        self.assertIn("✅ K-1 (Rp10.000", replies[0])
        self.assertTrue(replies[2].startswith("keluar 10.000 listrik dari Kas Uji tgl "))
        self.assertIn("K-2 tercatat", self.money(OWNER, replies[2])[0])
        self.assertEqual(self.query("SELECT entry_number, amount, cancelled_at IS NOT NULL FROM finance_entries "
                                    "ORDER BY 1"), [(1, 10000, True), (2, 10000, False)])

    def test_rename_right_without_the_migration_is_refused(self):
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0034_finance_wallet_changes.down.sql").read_text())
        with self.assertRaises(PermissionError):
            self.money(OWNER, "dompet")
        with self.admin() as connection:
            connection.execute(f'REVOKE UPDATE (name) ON finance_wallets FROM "{self.role}"')

    def test_before_the_migration(self):
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0034_finance_wallet_changes.down.sql").read_text())
            # Without 0034 the bot refuses a role that may still rename wallets.
            connection.execute(f'REVOKE UPDATE (name) ON finance_wallets FROM "{self.role}"')
        self.money(OWNER, "buat dompet Kas Uji usaha 100rb")
        self.assertEqual(self.money(OWNER, "hapus dompet"), [CHANGES_NOT_READY])
        self.assertIn("Kas Uji", self.money(OWNER, "dompet")[0])


def load_tests(loader, tests, pattern):
    names = [name for name in vars(FinanceMenuPostgresTests) if name.startswith("test_")]
    return unittest.TestSuite(FinanceMenuPostgresTests(name) for name in names)
