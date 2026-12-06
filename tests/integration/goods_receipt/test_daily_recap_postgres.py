"""Daily recap (rencana D) query against a real disposable PostgreSQL.

Runs on the receipt-correction setup (migrations up to 0016), so every table
the recap reads exists, as on the server.
"""
from datetime import datetime, timedelta
import importlib.util
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_goods_receipt_postgres import FORM, OWNER, ROOT, WORKER  # noqa: E402
from test_receipt_correction_postgres import ReceiptCorrectionPostgresTests  # noqa: E402

spec = importlib.util.spec_from_file_location("aios_daily_recap", ROOT / "scripts/admin/aios_daily_recap.py")
recap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recap)

OTHER = ("Supplier: Lain Supplier\nNo. Surat Jalan: sj-01\nTanggal: 02-09-2025\nBarang:\n"
         "Lem Pelangi; 700 kg; 40.000\nKertas Duplex; 1.500 lembar; 2.600")
THIRD = "Supplier: Suplier Box\nNo. Surat Jalan: SJ-03\nTanggal: 03-09-2025\nBarang:\nBenang; 1 roll"


class DailyRecapPostgresTests(ReceiptCorrectionPostgresTests):
    def save(self, actor, message_id, form):
        token = self.token(self.app.handle(actor, message_id, form))
        self.assertIn("tersimpan", self.app.handle(actor, message_id + 1, "konfirmasi_barang " + token))

    def recap_data(self, day):
        with self.admin() as connection:
            connection.execute("SET TRANSACTION READ ONLY")
            return recap.parse(connection.execute(f"SELECT ({recap.recap_sql(day)})::text").fetchone()[0])

    def test_recap_reads_the_day_with_checks_people_and_cancellations(self):
        self.add_member(7, "karyawan")
        self.save(OWNER, 1, FORM)
        self.save(WORKER, 3, OTHER)
        self.save(OWNER, 5, THIRD)
        (preview,) = self.correction.press(OWNER, self.first_note())  # the newest: SJ-03
        self.correction.press(OWNER, preview.buttons[0][1])
        self.report(OWNER, "Sisa bahan:\nLem Pelangi: 950 kg\nKertas Duplex: 2.000")
        with self.admin() as connection:
            connection.execute("INSERT INTO customers (customer_id, name, address, city) "
                               "VALUES ('C-1', 'Toko Maju', 'Jl. A', 'Kediri')")
            connection.execute(
                "INSERT INTO customer_confirmations (token, owner_id, chat_id, message_id, snapshot, created_at, "
                "expires_at, state, customer_id) VALUES (repeat('a', 64), 42, 42, 1, '{}', now(), "
                "now() + interval '10 minutes', 'consumed', 'C-1')")
            connection.execute(
                "INSERT INTO customer_registration_audit (confirmation_token, owner_id, chat_id, customer_id, "
                "snapshot_sha256) VALUES (repeat('a', 64), 42, 42, 'C-1', repeat('b', 64))")
        today = datetime.now(recap.ZONE).date()
        texts = recap.build(today, self.recap_data(today))
        text = "\n".join(texts) + "\n"
        self.assertIn("3 barang masuk, 1 dibatalkan, 1 laporan sisa bahan, 1 pelanggan baru.\n"
                      "⚠️ 5 hal perlu dicek", text)
        for line in (
            "   - Lem Pelangi: 200 kg × Rp31.000",
            "   ⚠️ No. SJ-01 juga tercatat dari Lain Supplier",
            "oleh Budi (Karyawan)",
            "   ⚠️ No. sj-01 juga tercatat dari Suplier Box",
            "   ⚠️ Lem Pelangi: harga Rp40.000, sebelumnya Rp31.000 (naik 29%)",
            "   ⚠️ Lem Pelangi: 700 kg, paling banyak sebelumnya 200 kg",
            "3. Suplier Box · SJ-03 · ",
            "- SJ-03 dari Suplier Box (dicatat ",
            "   Kertas Duplex: 3.000 lembar → 2.000 lembar (terpakai 1.000 lembar)",
            "   Lem Pelangi: 900 kg → 950 kg (⚠️ selisih lebih 50 kg, mohon dicek)",
            "- Toko Maju, Kediri (oleh Owner)",
        ):
            self.assertIn(line, text)
        self.assertIn("oleh Owner (sudah dibatalkan)\n", text)
        self.assertNotIn("Kertas Duplex: harga", text)  # +4% is an ordinary change
        self.assertEqual(recap.build(today - timedelta(days=1), self.recap_data(today - timedelta(days=1)))[0]
                         .split("\n")[1], "Tidak ada catatan kemarin.")

    def test_cancelled_note_is_not_a_duplicate_or_a_price_reference(self):
        self.save(OWNER, 1, FORM)
        (preview,) = self.correction.press(OWNER, self.first_note())
        self.correction.press(OWNER, preview.buttons[0][1])
        self.save(OWNER, 3, FORM.replace("31.000", "90.000"))
        today = datetime.now(recap.ZONE).date()
        text = "\n".join(recap.build(today, self.recap_data(today)))
        self.assertIn("Tidak ada yang perlu dicek.", text)


def load_tests(loader, tests, pattern):
    """Only the recap tests: the inherited suites already run in their own modules."""
    names = [name for name in vars(DailyRecapPostgresTests) if name.startswith("test_")]
    return unittest.TestSuite(DailyRecapPostgresTests(name) for name in names)
