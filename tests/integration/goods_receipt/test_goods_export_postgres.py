"""Ekspor Excel (rencana F4) against a real disposable PostgreSQL.

Runs on the receipt-correction setup (migrations up to 0016), as on the
server. Only the tests below: the inherited suites run in their own modules.
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "unit/app"))
from test_goods_receipt_postgres import FORM, OWNER  # noqa: E402
from test_receipt_correction_postgres import ReceiptCorrectionPostgresTests  # noqa: E402
from test_xlsx import cells  # noqa: E402

from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions  # noqa: E402
from core.app.goods_export import GoodsExport  # noqa: E402

WIB = timezone(timedelta(hours=7))
SECOND = "Supplier: Lain\nBarang:\nLem Pelangi; 100 kg; 34.100"


class GoodsExportPostgresTests(ReceiptCorrectionPostgresTests):
    def save(self, message_id, form):
        self.app.handle(OWNER, message_id + 1, "konfirmasi_barang " + self.token(self.app.handle(OWNER, message_id, form)))

    def test_month_file_with_cancelled_note_and_stock(self):
        self.save(1, FORM)
        self.save(3, SECOND)
        (preview,) = self.correction.press(OWNER, self.first_note())  # the newest: Lain
        self.correction.press(OWNER, preview.buttons[0][1])
        today = datetime.now(WIB).date()
        export = GoodsExport(PostgresGoodsReceiptTransactions(self.dsn), today=lambda: today)
        (document,) = export.handle(OWNER, "ekspor")
        self.assertEqual(document.caption.split(":")[1], " 1 surat jalan, total Rp9.950.000 (tanpa yang dibatalkan). "
                                                         "Lembar Stok")
        sheet = {key: value for key, (value, _) in cells(document.data).items()}
        self.assertEqual([sheet.get(f"{c}2") for c in "DEFGHIJKLM"],
                         ["Suplier Box", "SJ-01", "Lem Pelangi", "200", "kg", "40", "5", "31000", "6200000", None])
        self.assertEqual((sheet["F5"], sheet["M5"], sheet.get("E5")), ("Lem Pelangi", "dibatalkan", None))
        self.assertNotIn("A6", sheet)
        stock = {key: value for key, (value, _) in cells(document.data, 2).items()}
        self.assertEqual((stock["A4"], stock["B4"]), ("Lem Pelangi", "200"))
        last_month = (today.replace(day=1) - timedelta(days=1))
        (empty,) = export.handle(OWNER, f"ekspor {last_month.month}-{last_month.year}")
        self.assertTrue(empty.caption.startswith("Belum ada barang masuk"))


def load_tests(loader, tests, pattern):
    names = [name for name in vars(GoodsExportPostgresTests) if name.startswith("test_")]
    return unittest.TestSuite(GoodsExportPostgresTests(name) for name in names)
