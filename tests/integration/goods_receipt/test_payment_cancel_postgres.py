"""Hapus pembayaran lewat tombol (migration 0035, rencana M1b) against a real disposable
PostgreSQL, on top of keuangan (0028) as on the server, with the runtime role's grants. Only the
tests below: the inherited suites run in their own modules. Made-up amounts only.
"""
from pathlib import Path
import sys
import unittest

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_goods_receipt_postgres import MIGRATIONS, OWNER, ROOT  # noqa: E402
from test_finance_postgres import FinancePostgresTests  # noqa: E402

from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions  # noqa: E402
from core.app.goods_receipt import operator_reference  # noqa: E402
from core.app.record_edits import PAYMENT_NOT_READY, RecordEdits  # noqa: E402

CANCEL_GRANTS = (ROOT / "scripts/admin/sales_payment_cancel_runtime_role.sql").read_text()


class PaymentCancelPostgresTests(FinancePostgresTests):
    def setUp(self):
        super().setUp()
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0035_sales_payment_cancel.up.sql").read_text())
            connection.execute(CANCEL_GRANTS.replace("aios_goods_receipt_runtime", '"' + self.role + '"'))
        self.edits = RecordEdits(PostgresGoodsReceiptTransactions(self.dsn))

    def tearDown(self):
        with self.admin() as connection:
            if connection.execute("SELECT 1 FROM information_schema.columns WHERE table_name = 'sales_payments' "
                                  "AND column_name = 'cancelled_at'").fetchone():
                connection.execute("ALTER TABLE sales_payments DISABLE TRIGGER sales_payments_cancel_once")
                connection.execute("UPDATE sales_payments SET cancelled_at = NULL, cancelled_by_actor_reference = NULL")
                connection.execute((MIGRATIONS / "0035_sales_payment_cancel.down.sql").read_text())
        super().tearDown()

    def test_a_cancelled_payment_no_longer_counts(self):
        self.order()  # P-1, Rp3.550.000
        self.money(OWNER, "buat dompet Bank Uji usaha 0")
        self.money(OWNER, "dompet transfer Bank Uji")
        self.sell(OWNER, "bayar P-1 1.000.000 transfer")
        self.sell(OWNER, "bayar P-1 500.000 transfer")
        self.assertIn("Bank Uji (usaha): Rp1.500.000", self.money(OWNER, "dompet")[0])
        (pick,) = self.edits.handle(OWNER, "hapus pembayaran")
        self.assertEqual(len(pick.buttons), 2)
        newest = pick.buttons[0][0][1]
        (ask,) = self.edits.press(OWNER, newest)
        self.assertIn("Rp500.000 transfer", ask.text)
        (done,) = self.edits.press(OWNER, ask.buttons[0][1])
        self.assertIn("Sudah dibayar Rp1.000.000 dari Rp3.550.000; sisa Rp2.550.000.", done.text)
        self.assertIn("Bank Uji (usaha): Rp1.000.000", self.money(OWNER, "dompet")[0])
        self.assertIn("Rp1.000.000 transfer", self.sell(OWNER, "pesanan P-1")[0])
        self.assertNotIn("Rp500.000", self.sell(OWNER, "pesanan P-1")[0])
        self.assertEqual(self.query("SELECT amount, cancelled_by_actor_reference FROM sales_payments "
                                    "WHERE cancelled_at IS NOT NULL"), [(500000, operator_reference(42))])
        self.assertEqual(len(self.edits.handle(OWNER, "hapus pembayaran")[0].buttons), 1)
        with self.assertRaises(psycopg.errors.RaiseException):
            with self.admin() as connection:
                connection.execute("UPDATE sales_payments SET cancelled_at = now() WHERE cancelled_at IS NOT NULL")

    def test_before_the_migration(self):
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0035_sales_payment_cancel.down.sql").read_text())
        self.order()
        self.assertEqual([r.text for r in self.edits.handle(OWNER, "hapus pembayaran")], [PAYMENT_NOT_READY])
        self.sell(OWNER, "bayar P-1 1.000.000 transfer")
        self.assertIn("Rp1.000.000 transfer", self.sell(OWNER, "pesanan P-1")[0])


def load_tests(loader, tests, pattern):
    names = [name for name in vars(PaymentCancelPostgresTests) if name.startswith("test_")]
    return unittest.TestSuite(PaymentCancelPostgresTests(name) for name in names)
