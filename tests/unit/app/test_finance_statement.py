"""Impor rekening koran (K1-b): reading and checking the lines of a statement.

The lines are made up; no real statement, name or account number is used.
"""
import unittest

from core.app.finance_statement import StatementError, build, check, mask, parse

SAMPLE = [
    "TANGGAL KETERANGAN CBG MUTASI SALDO",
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


class ParseTests(unittest.TestCase):
    def test_sample_adds_up_and_keeps_every_mutation(self):
        statement = build(SAMPLE, 2026)
        self.assertEqual(statement.opening, 1_000_000)
        self.assertEqual(statement.closing, 1_995_000)
        self.assertEqual([row.kind for row in statement.rows], ["OUT", "IN", "OUT", "IN", "OUT"])
        self.assertEqual(statement.total_in, 1_845_000)
        self.assertEqual(statement.total_out, 850_000)
        self.assertEqual((statement.period_start.isoformat(), statement.period_end.isoformat()),
                         ("2026-01-01", "2026-01-05"))

    def test_description_lines_join_the_mutation_above(self):
        rows = build(SAMPLE, 2026).rows
        self.assertIn("Nama Contoh A", rows[1].note)
        self.assertIn("TANGGAL :02/01", rows[2].note)
        self.assertIn("BIF TRANSFER DR", rows[3].note)

    def test_long_numbers_are_masked_in_notes_and_lines(self):
        rows = build(SAMPLE, 2026).rows
        self.assertNotIn("1500000", rows[1].note)
        self.assertIn("***", rows[1].note)
        self.assertEqual(mask("PLN 514521680484 ok"), "PLN *** ok")

    def test_closing_can_be_taken_from_the_last_printed_balance(self):
        lines = [line for line in SAMPLE if not line.startswith("SALDO AKHIR")]
        self.assertEqual(build(lines, 2026).closing, 1_995_000)

    def test_mismatched_printed_balance_names_the_first_bad_line(self):
        lines = [line.replace("1,750,000.00", "1,700,000.00") for line in SAMPLE]
        with self.assertRaises(StatementError) as raised:
            build(lines, 2026)
        self.assertIn("saldo tidak cocok", str(raised.exception))
        self.assertTrue(raised.exception.line.startswith("03/01"))

    def test_closing_that_does_not_match_is_refused(self):
        lines = SAMPLE[:-1] + ["SALDO AKHIR 1,990,000.00"]
        with self.assertRaises(StatementError) as raised:
            build(lines, 2026)
        self.assertIn("saldo akhir tidak cocok", str(raised.exception))

    def test_line_that_is_neither_in_nor_out_is_refused(self):
        lines = SAMPLE[:-1] + ["06/01 MUTASI TIDAK DIKENAL 10,000.00"]
        with self.assertRaises(StatementError) as raised:
            build(lines, 2026)
        self.assertIn("masuk atau keluar tidak jelas", str(raised.exception))

    def test_cents_are_refused(self):
        lines = SAMPLE[:-1] + ["06/01 TRSF E-BANKING CR 10,000.50"]
        with self.assertRaises(StatementError):
            build(lines, 2026)

    def test_missing_opening_balance_is_refused(self):
        with self.assertRaises(StatementError) as raised:
            build([line for line in SAMPLE if "SALDO AWAL" not in line], 2026)
        self.assertIn("saldo awal tidak terbaca", str(raised.exception))

    def test_invalid_year_and_date_are_refused(self):
        with self.assertRaises(StatementError):
            parse(SAMPLE, 1999)
        lines = SAMPLE[:-1] + ["31/02 TRSF E-BANKING CR 10,000.00"]
        with self.assertRaises(StatementError) as raised:
            build(lines, 2026)
        self.assertIn("tanggal tidak valid", str(raised.exception))

    def test_empty_statement_is_refused(self):
        with self.assertRaises(StatementError):
            build(["01/01 SALDO AWAL 1,000.00", "SALDO AKHIR 1,000.00"], 2026)


class CheckTests(unittest.TestCase):
    def test_check_returns_the_closing_balance(self):
        opening, closing, rows = parse(SAMPLE, 2026)
        self.assertEqual(check(opening, closing, rows), 1_995_000)


if __name__ == "__main__":
    unittest.main()
