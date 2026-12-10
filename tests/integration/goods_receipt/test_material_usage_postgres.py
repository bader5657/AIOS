"""Pemakaian bahan (rencana F2) against a real disposable PostgreSQL, on the
sisa bahan setup (migration 0015) with the runtime role's grants. Only the
tests below: the inherited suites run in their own modules.
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_goods_receipt_postgres import OWNER, WORKER  # noqa: E402
from test_stock_count_postgres import StockCountPostgresTests  # noqa: E402

from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions  # noqa: E402
from core.app.material_usage import ONLY_DECIDERS, MaterialUsage  # noqa: E402

WIB = timezone(timedelta(hours=7))


class MaterialUsagePostgresTests(StockCountPostgresTests):
    def setUp(self):
        super().setUp()
        self.today = datetime.now(WIB).date()
        self.usage = MaterialUsage(PostgresGoodsReceiptTransactions(self.dsn), today=lambda: self.today)

    def text(self, actor, command="pemakaian"):
        return "\n".join(reply.text for reply in self.usage.handle(actor, command))

    def test_usage_of_the_month_from_counts(self):
        self.assertIn("Belum ada laporan sisa bahan", self.text(OWNER))
        self.receive()
        self.report(OWNER, "Sisa bahan:\nKertas Duplex: 1.200\nLem Pelangi: 210 kg")
        self.report(OWNER, "Sisa bahan:\nKertas Duplex: 1.000")
        self.report(OWNER, "Sisa bahan:\nKertas Duplex: 1.000")  # unchanged: still a report
        with self.admin() as connection:  # an update stok of finished goods only: no material line
            connection.execute("INSERT INTO stock_counts (count_id, counted_at, source_reference, "
                               "created_by_actor_reference) VALUES (gen_random_uuid(), now(), 'test', 'test')")
        text = self.text(OWNER)
        self.assertIn("Dari 3 laporan sisa bahan.\n\n- Kertas Duplex: 500 lembar\n\n"
                      "⚠️ Lebih dari stok sistem (mohon dicek, tidak dihitung pemakaian):\n- Lem Pelangi: 10 kg", text)
        last = self.today.replace(day=1) - timedelta(days=1)
        self.assertIn("Belum ada laporan sisa bahan", self.text(OWNER, f"pemakaian {last.month}-{last.year}"))
        self.add_member(7, "karyawan")
        self.assertEqual(self.text(WORKER), ONLY_DECIDERS)


def load_tests(loader, tests, pattern):
    names = [name for name in vars(MaterialUsagePostgresTests) if name.startswith("test_")]
    return unittest.TestSuite(MaterialUsagePostgresTests(name) for name in names)
