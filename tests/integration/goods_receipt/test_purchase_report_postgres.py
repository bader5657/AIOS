"""Laporan pembelian (rencana No 8) against a real disposable PostgreSQL.

Runs on the receipt-correction setup (migrations up to 0016), as on the
server; one test adds the supplier list (0013, 0014). Only the tests below:
the inherited suites run in their own modules.
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_goods_receipt_postgres import FORM, MIGRATIONS, OWNER, ROOT, WORKER  # noqa: E402
from test_receipt_correction_postgres import ReceiptCorrectionPostgresTests  # noqa: E402

from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions  # noqa: E402
from core.app.purchase_report import ONLY_DECIDERS, PurchaseReport  # noqa: E402

WIB = timezone(timedelta(hours=7))
SECOND = "Supplier: suplier  box\nBarang:\nKertas Duplex; 500 lembar; 2.700\nTali; 3 roll"
THIRD = "Supplier: Lain\nBarang:\nLem Pelangi; 100 kg; 34.100"


class PurchaseReportPostgresTests(ReceiptCorrectionPostgresTests):
    def setUp(self):
        super().setUp()
        self.today = datetime.now(WIB).date()
        self.report = PurchaseReport(PostgresGoodsReceiptTransactions(self.dsn), today=lambda: self.today)

    def save(self, message_id, form):
        self.app.handle(OWNER, message_id + 1, "konfirmasi_barang " + self.token(self.app.handle(OWNER, message_id, form)))

    def text(self, actor, command="laporan pembelian"):
        return "\n".join(reply.text for reply in self.report.handle(actor, command))

    def saved_notes(self):
        self.save(1, FORM)
        self.save(3, SECOND)
        self.save(5, THIRD)
        (preview,) = self.correction.press(OWNER, self.first_note())  # the newest: Lain
        self.correction.press(OWNER, preview.buttons[0][1])

    def test_month_totals_without_cancelled_notes(self):
        self.saved_notes()
        text = self.text(OWNER)
        self.assertIn("2 surat jalan dari 2 supplier, total Rp11.300.000.\n"
                      "⚠️ 2 barang tanpa harga", text)  # "suplier  box" is another supplier without the list
        self.assertIn("- Kertas Duplex: 2.000 lembar, Rp5.100.000, rata-rata Rp2.550/lembar (Rp2.500–Rp2.700)", text)
        self.assertIn("- Tali: 3 roll dari suplier box", text)
        self.assertNotIn("Lain", text)
        last = (self.today.replace(day=1) - timedelta(days=1))
        self.assertIn("Belum ada barang masuk", self.text(OWNER, f"laporan pembelian {last.month}-{last.year}"))
        self.add_member(7, "karyawan")
        self.assertEqual(self.text(WORKER), ONLY_DECIDERS)

    def test_spellings_of_one_listed_supplier_count_once(self):
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0013_suppliers.up.sql").read_text())
            connection.execute((ROOT / "scripts/admin/suppliers_runtime_role.sql").read_text()
                               .replace("aios_goods_receipt_runtime", '"' + self.role + '"'))
            connection.execute((MIGRATIONS / "0014_supplier_changes.up.sql").read_text())
            connection.execute((ROOT / "scripts/admin/supplier_changes_runtime_role.sql").read_text()
                               .replace("aios_goods_receipt_runtime", '"' + self.role + '"'))
        try:
            self.saved_notes()
            with PostgresGoodsReceiptTransactions(self.dsn)() as tx:
                tx.register_supplier("Suplier Box", "x")  # "suplier  box" is the same spelling key
            text = self.text(OWNER)
            self.assertIn("2 surat jalan dari 1 supplier, total Rp11.300.000.", text)
            self.assertIn("- Suplier Box: 2 surat jalan, Rp11.300.000", text)
        finally:
            with self.admin() as connection:
                connection.execute((MIGRATIONS / "0014_supplier_changes.down.sql").read_text())
                connection.execute((MIGRATIONS / "0013_suppliers.down.sql").read_text())


def load_tests(loader, tests, pattern):
    names = [name for name in vars(PurchaseReportPostgresTests) if name.startswith("test_")]
    return unittest.TestSuite(PurchaseReportPostgresTests(name) for name in names)
