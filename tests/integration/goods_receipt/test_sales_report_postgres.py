"""Laporan penjualan, piutang and the morning recap's sales part (rencana No 10c)
against a real disposable PostgreSQL, on top of 0027 as on the server. Only
the tests below: the inherited suites run in their own modules.
"""
from datetime import date, timedelta
from decimal import Decimal
import importlib.util
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_goods_receipt_postgres import OWNER, ROOT  # noqa: E402
from test_product_units_postgres import NOTA  # noqa: E402
from test_products_postgres import ADMIN  # noqa: E402
from test_sales_corrections_postgres import SalesCorrectionsPostgresTests  # noqa: E402

spec = importlib.util.spec_from_file_location("aios_daily_recap", ROOT / "scripts/admin/aios_daily_recap.py")
recap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recap)


class SalesReportPostgresTests(SalesCorrectionsPostgresTests):
    def test_report_receivables_and_recap(self):
        self.order()  # P-0001 Toko Makmur, 09-06-2026, Rp3.550.000
        self.sell(OWNER, "nota P-1 kirim 15-06-2026")
        self.sell(ADMIN, "bayar P-1 1.550.000 transfer 20-06-2026")
        self.sell(OWNER, "Jual langsung:\nPelanggan: Toko Jaya\nTanggal: 10-06-2026\nBarang:\nInner EF Lea; 10; 2.600")
        self.sell(OWNER, NOTA)  # P-0003 today
        self.sell(OWNER, "batal pesanan P-3")
        (owner,) = self.sell(OWNER, "laporan penjualan 06-2026")
        self.assertIn("Penjualan: Rp3.576.000 dari 2 pesanan (1 jual langsung Rp26.000)", owner)
        self.assertIn("Uang masuk: Rp1.576.000 (transfer Rp1.550.000, tunai Rp26.000)", owner)
        self.assertIn("Barang diserahkan: 1.810 pcs (2 nota)", owner)
        self.assertIn("💳 Piutang sekarang: Rp2.000.000, lewat jatuh tempo Rp2.000.000", owner)
        self.assertIn("- Inner EF Lea: 1.010 pcs · Rp2.376.000 · laba Rp356.000", owner)
        self.assertIn("- Inner EF Pelangi: 800 pcs · Rp1.200.000 · laba Rp240.000", owner)
        (admin,) = self.sell(ADMIN, "laporan penjualan 01-06-2026 09-06-2026")
        self.assertIn("Penjualan: Rp3.550.000 dari 1 pesanan", admin)
        self.assertNotIn("laba", admin.casefold())
        (owing,) = self.sell(ADMIN, "piutang")
        self.assertTrue(owing.startswith("💳 Piutang Rp2.000.000 dari 1 pelanggan, lewat jatuh tempo Rp2.000.000\n"
                                         "- Toko Makmur (Surabaya): Rp2.000.000 · P-0001 Rp2.000.000 (⚠️ lewat"))
        today = self.query("SELECT (now() AT TIME ZONE 'Asia/Jakarta')::date")[0][0]
        with self.admin() as connection:
            data = recap.parse(connection.execute(
                "SELECT (" + recap.recap_sql(today, minimums=True, sales=True) + ")::text").fetchone()[0])
        # Recorded today, whatever day is written on them; the cancelled P-0003 is left out.
        self.assertEqual([(o["number"], Decimal(o["total"])) for o in data["orders"]],
                         [(1, Decimal(3550000)), (2, Decimal(26000))])
        self.assertEqual([(p["number"], Decimal(p["amount"])) for p in data["payments"]],
                         [(1, Decimal(1550000)), (2, Decimal(26000))])
        self.assertEqual([(b["number"], b["due"], Decimal(b["owed"])) for b in data["bills"]],
                         [(1, "09-07-2026", Decimal(2000000))])
        self.assertEqual(data["bills"][0]["late"], (today + timedelta(days=1) - date(2026, 7, 9)).days)
        self.assertTrue(any("💳 Tagihan jatuh tempo (1" in text for text in recap.build(today, data)))

    def test_nota_pdf(self):
        self.order()
        self.sell(OWNER, "Ubah pelanggan Toko Makmur:\nAlamat: Jl. Mawar 5")
        (document,) = self.sales.handle(ADMIN, "nota pdf P-1")
        self.assertEqual(document.filename, "Nota-P-0001.pdf")
        for text in (b"(Jl. Mawar 5)", b"(Tanggal 09-06-2026)", b"(Rp3.550.000)", b"40 kodi Inner EF Pelangi"):
            self.assertIn(text, document.data)
        self.assertNotIn(b"09-07-2026", document.data)


def load_tests(loader, tests, pattern):
    names = [name for name in vars(SalesReportPostgresTests) if name.startswith("test_")]
    return unittest.TestSuite(SalesReportPostgresTests(name) for name in names)
