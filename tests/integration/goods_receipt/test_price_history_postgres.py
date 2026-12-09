"""Riwayat harga (rencana F3) against a real disposable PostgreSQL.

Runs on the receipt-correction setup (migrations up to 0016), as on the
server. Only the tests below: the inherited suites run in their own modules.
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_goods_receipt_postgres import FORM, OWNER, WORKER  # noqa: E402
from test_receipt_correction_postgres import ReceiptCorrectionPostgresTests  # noqa: E402

from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions  # noqa: E402
from core.app.price_history import ONLY_DECIDERS, PriceHistory  # noqa: E402

SECOND = ("Supplier: Lain Supplier\nNo. Surat Jalan: LS-7\nTanggal: 05-09-2025\nBarang:\n"
          "Lem Pelangi; 100 kg; 34.100\nKertas Duplex; 500 lembar")
THIRD = "Supplier: Suplier Box\nNo. Surat Jalan: SJ-09\nTanggal: 09-09-2025\nBarang:\nLem Pelangi; 50 kg; 99.000"


class PriceHistoryPostgresTests(ReceiptCorrectionPostgresTests):
    def setUp(self):
        super().setUp()
        self.prices = PriceHistory(PostgresGoodsReceiptTransactions(self.dsn))

    def save(self, message_id, form):
        self.app.handle(OWNER, message_id + 1, "konfirmasi_barang " + self.token(self.app.handle(OWNER, message_id, form)))

    def say(self, actor, text):
        return [reply.text for reply in self.prices.handle(actor, text)]

    def test_history_skips_cancelled_notes_and_lines_without_price(self):
        self.save(1, FORM)
        self.save(3, SECOND)
        self.save(5, THIRD)
        (preview,) = self.correction.press(OWNER, self.first_note())  # the newest: SJ-09
        self.correction.press(OWNER, preview.buttons[0][1])
        self.assertEqual(self.say(OWNER, "harga lem pelangi"), [
            "Riwayat harga Lem Pelangi (per kg), terbaru di atas:\n"
            "- 05-09-2025 · Lain Supplier · LS-7: Rp34.100 (naik 10%), 100 kg\n"
            "- 01-09-2025 · Suplier Box · SJ-01: Rp31.000, 200 kg\n"
            "Terendah Rp31.000, tertinggi Rp34.100 dari 2 surat jalan."])
        self.assertIn("- 01-09-2025 · Suplier Box · SJ-01: Rp2.500, 1.500 lembar\nTerendah",
                      self.say(OWNER, "harga duplex")[0])
        self.assertEqual(self.say(OWNER, "harga"), [
            "Harga terakhir per bahan:\n"
            "- Kertas Duplex: Rp2.500/lembar (01-09-2025, Suplier Box)\n"
            "- Lem Pelangi: Rp34.100/kg (05-09-2025, Lain Supplier)\n\n"
            "Riwayat satu bahan: harga <nama bahan>, misalnya \"harga SH EF 600x1000\"."])
        self.save(7, "Supplier: Dua Baris\nNo. Surat Jalan: DB-1\nBarang:\nLem Pelangi; 100 kg; 30.000\n"
                     "Lem Pelangi; 300 kg; 34.000")
        first = self.say(OWNER, "harga lem pelangi")[0].split("\n")[1]
        self.assertTrue(first.endswith("Dua Baris · DB-1: Rp33.000 (turun 3%), 400 kg"), first)
        self.add_member(7, "karyawan")
        self.assertEqual(self.say(WORKER, "harga"), [ONLY_DECIDERS])


def load_tests(loader, tests, pattern):
    names = [name for name in vars(PriceHistoryPostgresTests) if name.startswith("test_")]
    return unittest.TestSuite(PriceHistoryPostgresTests(name) for name in names)
