from datetime import date
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bca_statement_fixture import ROWS, SUMMARY, scanned_pdf, statement_pdf  # noqa: E402
import shutil  # noqa: E402
from unittest.mock import patch  # noqa: E402

from core.adapters.pdf_text import pdf_lines  # noqa: E402
from core.app.bca_statement import StatementError, parse_statement  # noqa: E402

# A made-up April statement: the account's own rows and summary come first, then the "Poket Rupiah Menabung"
# part, which the bot must not read at all (its rows, balances and opening are ignored).
POCKET_HEAD = ["REKENING TAHAPAN", "PELANGGAN CONTOH        NO. REKENING : 0001112223", "PERIODE : APRIL 2026",
               "MATA UANG : IDR", "TANGGAL KETERANGAN CBG MUTASI SALDO"]
MAIN_ROWS = ["01/04 SALDO AWAL 10,000,000.00", "02/04 TRSF E-BANKING DB 1,000,000.00 DB 9,000,000.00"]
MAIN_SUMMARY = ["SALDO AWAL : 10,000,000.00", "MUTASI CR : 0.00", "MUTASI DB : 1,000,000.00 1",
                "SALDO AKHIR : 9,000,000.00"]
POCKET_PART = ["POKET RUPIAH MENABUNG", "01/04 SALDO AWAL 0.00",
               "10/04 TRSF DARI REKENING UTAMA 1,000,000.00 CR 1,000,000.00"]


def statement_lines(main=MAIN_ROWS, summary=MAIN_SUMMARY, part=POCKET_PART):
    return POCKET_HEAD + main + summary + part


def read_statement(data):
    return parse_statement(pdf_lines(data))


class BcaStatementTests(unittest.TestCase):
    def test_reads_a_statement_over_two_pages(self):
        statement = read_statement(statement_pdf())
        self.assertEqual((statement.year, statement.month, statement.account_tail), (2026, 1, "2223"))
        self.assertEqual((statement.opening, statement.closing), (1_000_000_000, 1_056_548_765))
        self.assertEqual(len(statement.rows), 8)
        first = statement.rows[0]
        self.assertEqual((first.day, first.kind, first.cents), (date(2026, 1, 2), "OUT", 150_000_000))
        self.assertEqual(first.text, "TRSF E-BANKING DB 0201/FTSCY/WS95051 1500000.00 UNIVERSAL JASA KEMAS")
        self.assertEqual(statement.rows[2].kind, "IN")
        self.assertEqual(statement.rows[2].text, "TRSF E-BANKING CR 0938 0501/FTFVA/WS95031 3550000.00 IRFAN")
        # The page header of page 2 is not glued to the last row of page 1.
        self.assertEqual(statement.rows[3].text, "KARTU DEBIT INDOMARET")
        self.assertEqual((statement.rows[6].cents, statement.rows[7].cents), (123_456, 24_691))

    def test_a_statement_that_does_not_add_up_is_refused(self):
        wrong_total = [("SALDO AWAL", "10,000,000.00", ""), ("MUTASI CR", "3,551,234.56", "2"),
                       ("MUTASI DB", "2,985,746.90", "6"), ("SALDO AKHIR", "10,565,487.66", "")]
        with self.assertRaisesRegex(StatementError, "MUTASI DB"):
            read_statement(statement_pdf(summary=wrong_total))
        wrong_count = [SUMMARY[0], ("MUTASI CR", "3,551,234.56", "3")] + SUMMARY[2:]
        with self.assertRaisesRegex(StatementError, "banyaknya transaksi MUTASI CR"):
            read_statement(statement_pdf(summary=wrong_count))
        wrong_balance = list(ROWS)
        wrong_balance[2] = ("02/01", ["BIAYA ADM"], "", "10,000.00", "DB", "8,490,000.01")
        with self.assertRaisesRegex(StatementError, "saldo pada transaksi tanggal 02-01"):
            read_statement(statement_pdf(rows=wrong_balance))
        with self.assertRaisesRegex(StatementError, "SALDO AKHIR"):
            read_statement(statement_pdf(summary=SUMMARY[:3]))

    def test_other_files_are_refused_in_plain_words(self):
        with self.assertRaisesRegex(StatementError, "bukan PDF"):
            pdf_lines(b"GIF89a")
        with self.assertRaisesRegex(StatementError, "tidak bisa dibaca"):
            pdf_lines(b"%PDF-1.4 rusak")
        with self.assertRaisesRegex(StatementError, "bukan e-Statement BCA"):
            parse_statement(["NOTA PENJUALAN", "PERIODE : JANUARI 2026"])
        with self.assertRaisesRegex(StatementError, "periode"):
            parse_statement(["REKENING TAHAPAN"])
        with self.assertRaisesRegex(StatementError, "bukan bulan periode"):
            read_statement(statement_pdf(period="FEBRUARI 2026"))
        with self.assertRaisesRegex(StatementError, "rupiah"):
            parse_statement(["REKENING TAHAPAN", "PERIODE : JANUARI 2026", "MATA UANG : USD"])

    def test_a_password_protected_pdf_is_refused(self):
        from io import BytesIO
        from pypdf import PdfReader, PdfWriter
        writer = PdfWriter()
        for page in PdfReader(BytesIO(statement_pdf())).pages:
            writer.add_page(page)
        writer.encrypt("rahasia")
        out = BytesIO()
        writer.write(out)
        with self.assertRaisesRegex(StatementError, "kata sandi"):
            read_statement(out.getvalue())

    @unittest.skipUnless(shutil.which("tesseract") and shutil.which("pdftoppm"), "Tesseract OCR not installed")
    def test_a_scanned_statement_is_read_with_ocr(self):
        statement = read_statement(scanned_pdf(statement_pdf()))
        self.assertEqual((statement.opening, statement.closing, len(statement.rows)), (1_000_000_000, 1_056_548_765, 8))
        self.assertEqual(statement.rows[0].text, "TRSF E-BANKING DB 0201/FTSCY/WS95051 1500000.00 UNIVERSAL JASA KEMAS")

    @unittest.skipUnless(shutil.which("pdftoppm"), "poppler not installed")
    def test_a_scan_without_ocr_on_the_server_is_explained(self):
        scan = scanned_pdf(statement_pdf())
        with patch("core.adapters.pdf_text.shutil.which", return_value=None):
            with self.assertRaisesRegex(StatementError, "Tesseract OCR\\) belum"):
                pdf_lines(scan)

    @unittest.skipUnless(shutil.which("pdftoppm"), "poppler not installed")
    def test_a_scan_is_never_rendered_to_disk(self):
        scan = scanned_pdf(statement_pdf())
        with patch("core.adapters.pdf_text.os.path.isdir", return_value=False):
            with self.assertRaisesRegex(StatementError, "/dev/shm"):
                pdf_lines(scan)


class PocketTests(unittest.TestCase):
    def test_the_pocket_is_read_with_its_own_opening_and_tagged(self):
        statement = parse_statement(pocket_lines())
        self.assertEqual((statement.opening, statement.closing), (1_000_000_000, 1_000_000_000))
        self.assertEqual((statement.credit, statement.debit), (100_000_000, 100_000_000))
        self.assertEqual([row.pocket for row in statement.rows], [False, True])
        self.assertEqual(statement.rows[0].text, "TRSF E-BANKING DB")
        self.assertEqual(statement.rows[1].text, POCKET_TAG + "TRSF DARI REKENING UTAMA")
        self.assertFalse(statement.rows[0].text.startswith(POCKET_TAG))

    def test_a_pocket_row_with_a_wrong_printed_balance_is_refused(self):
        part = list(POCKET_PART)
        part[2] = "10/04 TRSF DARI REKENING UTAMA 1,000,000.00 CR 1,000,001.00"
        with self.assertRaisesRegex(StatementError, "saldo Poket Rupiah Menabung pada transaksi tanggal 10-04"):
            parse_statement(pocket_lines(part=part))

    def test_a_pocket_without_its_own_opening_row_is_refused(self):
        with self.assertRaisesRegex(StatementError, "saldo awal Poket Rupiah Menabung tidak terbaca"):
            parse_statement(pocket_lines(part=POCKET_PART[:1] + POCKET_PART[2:]))

    def test_the_account_opening_must_still_match_the_summary(self):
        summary = list(POCKET_SUMMARY)
        summary[0] = "SALDO AWAL : 9,000,000.00"
        with self.assertRaisesRegex(StatementError, "saldo awal di tabel dan di ringkasan berbeda"):
            parse_statement(pocket_lines(summary=summary))

    def test_a_double_counted_row_is_named_without_its_digits(self):
        part = POCKET_PART + ["10/04 TRSF DARI REKENING UTAMA 1,000,000.00 CR"]
        with self.assertRaisesRegex(StatementError, r"selisih -Rp1\.000\.000\)\. Baris dengan nilai sama dengan "
                                                    r"selisih: 10-04 Poket: TRSF DARI REKENING UTAMA") as caught:
            parse_statement(pocket_lines(part=part))
        self.assertNotIn("1,000,000", str(caught.exception))

    def test_a_statement_without_a_pocket_is_read_as_before(self):
        statement = parse_statement(POCKET_HEAD + POCKET_MAIN[:1] + [POCKET_MAIN[1]] + [
            "SALDO AWAL : 10,000,000.00", "MUTASI CR : 0.00", "MUTASI DB : 1,000,000.00 1",
            "SALDO AKHIR : 9,000,000.00"])
        self.assertEqual([row.pocket for row in statement.rows], [False])
        self.assertEqual(statement.closing, 900_000_000)


class PocketTests(unittest.TestCase):
    def test_the_pocket_part_is_not_read(self):
        statement = parse_statement(statement_lines())
        self.assertEqual((statement.opening, statement.closing), (1_000_000_000, 900_000_000))
        self.assertEqual((statement.credit, statement.debit), (0, 100_000_000))
        self.assertEqual([row.text for row in statement.rows], ["TRSF E-BANKING DB"])

    def test_the_pocket_part_is_not_checked_at_all(self):
        part = ["POKET RUPIAH MENABUNG", "10/04 TRSF DARI REKENING UTAMA 1,000,000.00 CR 1,000,001.00",
                "11/04 TRSF LAIN 5,000,000.00 DB 1.00"]
        statement = parse_statement(statement_lines(part=part))
        self.assertEqual(len(statement.rows), 1)
        self.assertEqual(statement.closing, 900_000_000)

    def test_a_statement_without_a_pocket_is_read_as_before(self):
        statement = parse_statement(statement_lines(part=[]))
        self.assertEqual(len(statement.rows), 1)
        self.assertEqual(statement.closing, 900_000_000)

    def test_the_account_opening_must_still_match_the_summary(self):
        summary = list(MAIN_SUMMARY)
        summary[0] = "SALDO AWAL : 9,000,000.00"
        with self.assertRaisesRegex(StatementError, "saldo awal di tabel dan di ringkasan berbeda"):
            parse_statement(statement_lines(summary=summary))

    def test_a_double_counted_row_is_named_without_its_digits(self):
        main = MAIN_ROWS + ["02/04 TRSF E-BANKING DB 1,000,000.00 DB"]
        with self.assertRaisesRegex(StatementError, r"selisih -Rp1\.000\.000\)\. Baris dengan nilai sama dengan "
                                                    r"selisih: 02-04: TRSF E-BANKING DB") as caught:
            parse_statement(statement_lines(main=main))
        self.assertNotIn("1,000,000", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
