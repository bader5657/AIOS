"""Keuangan: impor e-Statement BCA (migration 0029, rencana K1-b) against a real
disposable PostgreSQL, on top of keuangan (0028) as on the server, with the
runtime role's grants. The PDF is the made-up fixture, no real bank data.
"""
from datetime import date
from decimal import Decimal
from pathlib import Path
import re
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "unit/app"))
from bca_statement_fixture import statement_pdf  # noqa: E402
from test_finance_postgres import FinancePostgresTests, MIGRATIONS, OWNER, ROOT  # noqa: E402
from test_products_postgres import ADMIN  # noqa: E402

from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions  # noqa: E402
from core.adapters.pdf_text import pdf_lines  # noqa: E402
from core.app.business_members import DENIED  # noqa: E402
from core.app.finance_import import NOT_READY, OWNER_ONLY, FinanceImport  # noqa: E402

IMPORT_GRANTS = (ROOT / "scripts/admin/finance_import_runtime_role.sql").read_text()
SUPPLIER_GRANTS = ((ROOT / "scripts/admin/suppliers_runtime_role.sql").read_text()
                   + (ROOT / "scripts/admin/supplier_changes_runtime_role.sql").read_text())


class FinanceImportPostgresTests(FinancePostgresTests):
    def setUp(self):
        super().setUp()
        self.importer = FinanceImport(PostgresGoodsReceiptTransactions(self.dsn), pdf_lines, today=lambda: date(2026, 12, 11))
        with self.admin() as connection:
            # Suppliers (0013, 0014) are on the server; the import reads them for "bahan baku".
            connection.execute((MIGRATIONS / "0013_suppliers.up.sql").read_text())
            connection.execute((MIGRATIONS / "0014_supplier_changes.up.sql").read_text())
            connection.execute(SUPPLIER_GRANTS.replace("aios_goods_receipt_runtime", '"' + self.role + '"'))
            connection.execute((MIGRATIONS / "0029_finance_import.up.sql").read_text())
            connection.execute(IMPORT_GRANTS.replace("aios_goods_receipt_runtime", '"' + self.role + '"'))

    def tearDown(self):
        with self.admin() as connection:
            if connection.execute("SELECT to_regclass('finance_imports')").fetchone()[0] is not None:
                connection.execute((MIGRATIONS / "0029_finance_import.down.sql").read_text())
            connection.execute((MIGRATIONS / "0014_supplier_changes.down.sql").read_text())
            connection.execute((MIGRATIONS / "0013_suppliers.down.sql").read_text())
        super().tearDown()

    def preview(self, data=None, actor=OWNER):
        (reply,) = self.importer.preview(actor, data or statement_pdf())
        return reply

    def press(self, reply, action="s"):
        token = re.search(r"fimp:([0-9a-f]+):s", reply.buttons[0][0][1]).group(1)
        return [r.text for r in self.importer.press(OWNER, f"fimp:{token}:{action}")]

    def test_first_import_creates_the_wallet_and_adds_up(self):
        reply = self.preview()
        self.assertIn("Simpan membuat dompet BCA (campuran, hanya Owner) dengan saldo awal Rp10.000.000 per "
                      "01-01-2026, lalu mencatat 8 transaksi.", reply.text)
        self.assertIn("- biaya bank: keluar Rp10.247 (2)", reply.text)
        self.assertEqual(self.query("SELECT count(*) FROM finance_wallets"), [(0,)])  # nothing before Simpan
        (saved,) = self.press(reply)
        self.assertIn("✅ Januari 2026 diimpor ke dompet BCA: 8 catatan (K-1 sampai K-8).", saved)
        self.assertIn("menurut bot: Rp10.565.488; menurut e-Statement: Rp10.565.488.", saved)
        self.assertEqual(self.query("SELECT name, kind, opening_balance, opened_on FROM finance_wallets"),
                         [("BCA", "campuran", 10000000, date(2026, 1, 1))])
        self.assertEqual(self.query("SELECT period, account_tail, opening_balance, closing_balance, entry_count "
                                    "FROM finance_imports"),
                         [(date(2026, 1, 1), "2223", Decimal("10000000.00"), Decimal("10565487.65"), 8)])
        rows = self.query("SELECT e.kind, e.amount, e.entry_date, c.name, e.source FROM finance_entries e "
                          "JOIN finance_categories c USING (category_id) ORDER BY entry_number")
        self.assertEqual(rows[0], ("OUT", 1500000, date(2026, 1, 2), "lain-lain", "import"))
        self.assertEqual(rows[1][3], "biaya bank")
        self.assertEqual(rows[5][3], "listrik")
        # The same month again is refused, before and after Simpan.
        self.assertIn("sudah diimpor", self.preview().text)
        (listing,) = [r.text for r in self.importer.handle(OWNER, "daftar impor")]
        self.assertIn("- BCA · Januari 2026 · 8 catatan · saldo akhir Rp10.565.488", listing)
        self.assertIn("Belum (BCA 2026): Februari, Maret", listing)
        (cancelled,) = [r.text for r in self.importer.handle(OWNER, "batal impor 01-2026")]
        self.assertIn("✅ Impor Januari 2026 dibatalkan: 8 catatan dibatalkan. Saldo BCA sekarang Rp10.000.000",
                      cancelled)
        self.assertIn("Dicatat ke dompet BCA (campuran): 8 transaksi.", self.preview().text)

    def test_suppliers_customers_and_february_check(self):
        with self.admin() as connection:
            connection.execute("INSERT INTO suppliers (name, created_at, created_by_actor_reference) "
                               "VALUES ('PT. Universal Jasa Kemas', now(), 'test')")
        self.press(self.preview())
        rows = self.query("SELECT c.name FROM finance_entries e JOIN finance_categories c USING (category_id) "
                          "ORDER BY entry_number")
        self.assertEqual(rows[0], ("bahan baku",))
        february = [("01/02", ["SALDO AWAL"], "", "", "", "10,565,487.65"),
                    ("03/02", ["SETORAN TUNAI"], "", "1,000,000.00", "", "11,565,487.65")]
        summary = [("SALDO AWAL", "10,565,487.65", ""), ("MUTASI CR", "1,000,000.00", "1"),
                   ("MUTASI DB", "0.00", "0"), ("SALDO AKHIR", "11,565,487.65", "")]
        reply = self.preview(statement_pdf(february, summary, "FEBRUARI 2026", 9))
        self.assertNotIn("Saldo BCA menurut bot", reply.text)  # January's closing is February's opening
        self.assertIn("✅ Februari 2026 diimpor", self.press(reply)[0])

    def test_only_the_owner_and_only_when_installed(self):
        self.assertIn(self.preview(actor=ADMIN).text, (OWNER_ONLY, DENIED))
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0029_finance_import.down.sql").read_text())
        self.assertEqual([r.text for r in self.importer.handle(OWNER, "impor bca")], [NOT_READY])

    def test_imports_stay_add_only_for_the_runtime_role(self):
        for grant in ("UPDATE (entry_count) ON finance_imports", "DELETE ON finance_imports"):
            with self.subTest(grant=grant):
                with self.admin() as connection:
                    connection.execute(f'GRANT {grant} TO "{self.role}"')
                with self.assertRaisesRegex(PermissionError, "overprivileged"):
                    self.importer.handle(OWNER, "daftar impor")
                with self.admin() as connection:
                    connection.execute(f'REVOKE {grant.replace(" TO", "")} FROM "{self.role}"')



def load_tests(loader, tests, pattern):
    names = [name for name in vars(FinanceImportPostgresTests) if name.startswith("test_")]
    return unittest.TestSuite(FinanceImportPostgresTests(name) for name in names)
