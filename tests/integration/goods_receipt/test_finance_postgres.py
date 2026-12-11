"""Keuangan: dompet dan catatan uang (migration 0028, rencana K1-a) against a
real disposable PostgreSQL, on top of the sales corrections (0027) as on the
server, with the runtime role's grants. Only the tests below: the inherited
suites run in their own modules.
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_goods_receipt_postgres import MIGRATIONS, OWNER, ROOT  # noqa: E402
from test_products_postgres import ADMIN  # noqa: E402
from test_sales_corrections_postgres import SalesCorrectionsPostgresTests  # noqa: E402

from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions  # noqa: E402
from core.app.finance import NOT_READY, Finance  # noqa: E402
from core.app.goods_receipt import operator_reference  # noqa: E402

WIB = timezone(timedelta(hours=7))
FINANCE_GRANTS = (ROOT / "scripts/admin/finance_runtime_role.sql").read_text()
IMPORT_GRANTS = (ROOT / "scripts/admin/finance_import_runtime_role.sql").read_text()
# Made-up statement: opening 1.000.000, closing 1.995.000 (not a real account).
STATEMENT = [
    "01/01 SALDO AWAL 1,000,000.00",
    "01/01 SWITCHING WITHDRAWAL DI CONTOH 500,000.00 DB 500,000.00",
    "02/01 TRSF E-BANKING CR 0201/FTSCY/WS95031 1,500,000.00 2,000,000.00",
    "1500000.00",
    "Nama Contoh A",
    "03/01 TRSF E-BANKING DB TANGGAL :02/01 0301/FTSCY/WS95271 250,000.00 DB 1,750,000.00",
    "04/01 BI-FAST CR BIF TRANSFER DR 451 345,000.00",
    "05/01 BYR VIA E-BANKING 0860 PLN CONTOH 100,000.00 DB 1,995,000.00",
    "SALDO AKHIR 1,995,000.00",
]


class FinancePostgresTests(SalesCorrectionsPostgresTests):
    def setUp(self):
        super().setUp()
        self.finance = Finance(PostgresGoodsReceiptTransactions(self.dsn))
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0028_finance.up.sql").read_text())
            connection.execute(FINANCE_GRANTS.replace("aios_goods_receipt_runtime", '"' + self.role + '"'))
            connection.execute((MIGRATIONS / "0029_finance_import.up.sql").read_text())
            connection.execute(IMPORT_GRANTS.replace("aios_goods_receipt_runtime", '"' + self.role + '"'))
        self.reader = Finance(PostgresGoodsReceiptTransactions(self.dsn), read_lines=lambda data: data.decode().splitlines())

    def tearDown(self):
        with self.admin() as connection:
            if connection.execute("SELECT to_regclass('finance_statements')").fetchone()[0] is not None:
                connection.execute((MIGRATIONS / "0029_finance_import.down.sql").read_text())
            if connection.execute("SELECT to_regclass('finance_entries')").fetchone()[0] is not None:
                connection.execute((MIGRATIONS / "0028_finance.down.sql").read_text())
        super().tearDown()

    def money(self, actor, text):
        return [reply.text for reply in self.finance.handle(actor, text)]

    def test_wallets_entries_sales_payments_and_cancel(self):
        self.order()  # P-1, Rp3.550.000, by the Owner; Budi is an Admin
        today = datetime.now(WIB).date()
        self.money(OWNER, "buat dompet Kas Toko usaha 1,5jt")
        self.money(OWNER, "buat dompet BCA campuran 20jt")
        self.assertIn("masuk ke dompet BCA", self.money(OWNER, "dompet transfer BCA")[0])
        self.sell(ADMIN, "bayar P-1 3.550.000 transfer")
        (out, notice) = self.money(ADMIN, "keluar 850rb listrik dari kas")
        self.assertIn("✅ K-1 tercatat: Uang keluar Rp850.000 · listrik (usaha) · Kas Toko", out)
        self.assertIn("Saldo Kas Toko: Rp650.000", out)
        self.assertIn("ℹ️ Budi (Admin) keuangan: K-1", notice)
        self.money(OWNER, "keluar 100rb makan siang dari BCA")
        self.assertIn("Pindah Rp1.000.000 dari BCA ke Kas Toko", self.money(OWNER, "pindah 1jt dari BCA ke kas toko")[0])
        (summary,) = self.money(OWNER, "dompet")
        self.assertIn("- Kas Toko (usaha): Rp1.650.000\n- BCA (campuran): Rp22.450.000 · terima bayar transfer",
                      summary)
        self.assertIn("Usaha masuk Rp3.550.000 (pembayaran pesanan Rp3.550.000), keluar Rp950.000", summary)
        (admin_view,) = self.money(ADMIN, "dompet")
        self.assertIn("- Kas Toko (usaha): Rp1.650.000", admin_view)
        self.assertNotIn("BCA", admin_view)
        self.assertIn("✅ K-2", self.money(OWNER, "batal uang K-2")[0])
        self.assertEqual(self.query("SELECT entry_number, kind, cancelled_by_actor_reference, entry_date "
                                    "FROM finance_entries ORDER BY 1"),
                         [(1, "OUT", None, today), (2, "OUT", operator_reference(42), today),
                          (3, "TRANSFER", None, today)])
        (recent,) = self.money(OWNER, "catatan uang")
        self.assertNotIn("K-2 ", recent)
        self.assertIn("K-3 ·", recent)
        with self.admin() as connection:  # a cancelled order's payment leaves the wallet
            connection.execute("UPDATE sales_orders SET cancelled_at = now(), cancelled_by_actor_reference = 'x'")
        self.assertIn("- BCA (campuran): Rp19.000.000", self.money(OWNER, "dompet")[0])

    def test_payments_before_the_wallet_opened_stay_out(self):
        self.order()
        self.sell(OWNER, "bayar P-1 1.000.000 tunai")
        self.money(OWNER, f"buat dompet Kas usaha 0 tgl {(datetime.now(WIB).date() + timedelta(days=1)):%d-%m-%Y}")
        self.money(OWNER, "dompet tunai kas")
        self.assertIn("- Kas (usaha): Rp0", self.money(OWNER, "dompet")[0])

    def test_entries_with_a_personal_category_from_before_stay_hidden(self):
        self.add_member(8, "admin")
        self.money(OWNER, "buat dompet Kas Toko usaha 1,5jt")
        self.money(OWNER, "keluar 1rb listrik dari Kas Toko")  # K-1, business
        with self.admin() as connection:  # a personal entry made before the decision ('makan' is seeded)
            connection.execute("INSERT INTO finance_entries (entry_id, kind, amount, entry_date, wallet_id, "
                               "category_id, created_at, created_by_actor_reference) SELECT gen_random_uuid(), "
                               "'OUT', 50000, CURRENT_DATE, 1, category_id, now(), 'operator:x' FROM "
                               "finance_categories WHERE name = 'makan'")
        self.assertIn("- Kas Toko (usaha): Rp1.449.000", self.money(OWNER, "dompet")[0])  # the personal one counts
        (recent,) = self.money(ADMIN, "catatan uang")
        self.assertIn("K-1 ·", recent)
        self.assertNotIn("makan", recent)
        self.assertIn("catatan K-2 tidak ada", self.money(OWNER, "batal uang K-2")[0])
        self.assertNotIn("makan", self.money(OWNER, "catatan uang")[0])

    def test_categories_and_not_ready(self):
        self.assertIn("✅ Kategori sablon (usaha)", self.money(OWNER, "tambah kategori usaha sablon")[0])
        self.assertIn("- Usaha: air, bahan baku", self.money(OWNER, "kategori")[0])
        self.assertNotIn("Pribadi", self.money(OWNER, "kategori")[0])
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0029_finance_import.down.sql").read_text())
            connection.execute((MIGRATIONS / "0028_finance.down.sql").read_text())
        self.assertEqual(self.money(OWNER, "dompet"), [NOT_READY])

    def test_entries_stay_add_only_for_the_runtime_role(self):
        for grant in ("UPDATE (amount) ON finance_entries", "DELETE ON finance_entries",
                      "UPDATE (opening_balance) ON finance_wallets", "DELETE ON finance_wallets",
                      "UPDATE (name) ON finance_categories", "DELETE ON finance_categories",
                      "UPDATE (lines) ON finance_statements", "UPDATE (total_in) ON finance_statements",
                      "DELETE ON finance_statements"):
            with self.subTest(grant=grant):
                with self.admin() as connection:
                    connection.execute(f'GRANT {grant} TO "{self.role}"')
                with self.assertRaisesRegex(PermissionError, "overprivileged"):
                    self.money(OWNER, "dompet")
                with self.admin() as connection:
                    connection.execute(f'REVOKE {grant.replace(" TO", "")} FROM "{self.role}"')
        self.assertTrue(self.money(OWNER, "dompet")[0].startswith("Belum ada dompet."))

    def import_pdf(self, actor, caption, text):
        return [reply.text for reply in self.reader.handle_document(actor, caption, "\n".join(text).encode())]

    def test_statement_preview_save_and_cancel(self):
        self.money(OWNER, "buat dompet Rekening BCA campuran 1jt")
        (preview,) = self.import_pdf(OWNER, "impor bca Rekening BCA 2026", STATEMENT)
        self.assertIn("Pratinjau impor I-1 ke dompet Rekening BCA", preview)
        self.assertIn("Simpan: simpan impor I-1", preview)
        self.assertNotIn("⚠️", preview)
        (saved,) = self.money(OWNER, "simpan impor I-1")
        self.assertIn("Impor I-1 tersimpan: 5 mutasi", saved)
        (summary,) = self.money(OWNER, "dompet")
        self.assertIn("Rekening BCA (campuran): Rp1.995.000", summary)
        (again,) = self.money(OWNER, "simpan impor I-1")
        self.assertIn("sudah disimpan", again)
        (refused,) = self.import_pdf(OWNER, "impor bca Rekening BCA 2026", STATEMENT)
        self.assertIn("sudah ada impornya", refused)

    def test_statement_that_does_not_add_up_saves_nothing(self):
        self.money(OWNER, "buat dompet Rekening BCA campuran 1jt")
        broken = [line.replace("1,750,000.00", "1,700,000.00") for line in STATEMENT]
        (reply,) = self.import_pdf(OWNER, "impor bca Rekening BCA 2026", broken)
        self.assertIn("Tidak disimpan. saldo tidak cocok", reply)
        self.assertIn("Baris yang tidak cocok: 03/01", reply)
        with self.admin() as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM finance_statements").fetchone()[0], 0)

    def test_statement_is_owner_only_and_can_be_cancelled(self):
        self.order()  # makes Budi an Admin
        self.money(OWNER, "buat dompet Rekening BCA campuran 1jt")
        (denied,) = self.import_pdf(ADMIN, "impor bca Rekening BCA 2026", STATEMENT)
        self.assertIn("Hanya Owner", denied)
        self.import_pdf(OWNER, "impor bca Rekening BCA 2026", STATEMENT)
        (cancelled,) = self.money(OWNER, "batal impor I-1")
        self.assertIn("dibatalkan", cancelled)
        self.assertIn("Dompet", self.import_pdf(OWNER, "impor bca Tidak Ada 2026", STATEMENT)[0])
        (missing,) = self.money(OWNER, "simpan impor I-9")
        self.assertIn("tidak ditemukan", missing)


def load_tests(loader, tests, pattern):
    names = [name for name in vars(FinancePostgresTests) if name.startswith("test_")]
    return unittest.TestSuite(FinancePostgresTests(name) for name in names)
