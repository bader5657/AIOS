"""Impor rekening (K1-b): the PDF reader, on a small text PDF made inside the test.

The lines are made up; no real statement is used. Skipped where pdfplumber is not installed.
"""
import unittest

try:
    import pdfplumber  # noqa: F401
    HAS_PDF = True
except ImportError:
    HAS_PDF = False

from core.adapters.bca_statement_reader import read_lines
from core.app.finance_statement import StatementError, build


def text_pdf(lines):
    """A one-page PDF with the given lines of plain text (Helvetica, no special characters)."""
    stream = "BT /F1 9 Tf 30 800 Td 11 TL " + " T* ".join(f"({line}) Tj" for line in lines) + " ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = "%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out.encode("latin-1")))
        out += f"{number} 0 obj\n{body}\nendobj\n"
    xref = len(out.encode("latin-1"))
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n"
    out += "".join(f"{offset:010d} 00000 n \n" for offset in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    return out.encode("latin-1")


SAMPLE = [
    "01/01 SALDO AWAL 1,000,000.00",
    "02/01 TRSF E-BANKING CR 0201/FTSCY/WS95031 1,500,000.00 2,500,000.00",
    "03/01 TRSF E-BANKING DB 250,000.00 DB 2,250,000.00",
    "SALDO AKHIR 2,250,000.00",
]


class ReaderTests(unittest.TestCase):
    def test_refuses_what_is_not_a_pdf(self):
        with self.assertRaises(StatementError) as raised:
            read_lines(b"not a pdf")
        self.assertIn("bukan PDF", str(raised.exception))

    def test_refuses_empty_and_oversized_files(self):
        with self.assertRaises(StatementError):
            read_lines(b"")
        with self.assertRaises(StatementError):
            read_lines(b"%PDF" + b"0" * (21 * 1024 * 1024))

    @unittest.skipUnless(HAS_PDF, "pdfplumber not installed")
    def test_reads_a_text_pdf_and_the_statement_adds_up(self):
        lines = read_lines(text_pdf(SAMPLE))
        statement = build(lines, 2026)
        self.assertEqual((statement.opening, statement.closing), (1_000_000, 2_250_000))
        self.assertEqual([row.kind for row in statement.rows], ["IN", "OUT"])

    @unittest.skipUnless(HAS_PDF, "pdfplumber not installed")
    def test_broken_pdf_is_refused_with_a_plain_message(self):
        with self.assertRaises(StatementError) as raised:
            read_lines(b"%PDF-1.4\nthis is not a valid document")
        self.assertIn("tidak bisa dibuka", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
