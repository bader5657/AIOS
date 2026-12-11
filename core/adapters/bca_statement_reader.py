"""Reads the text of a BCA e-Statement PDF (rencana K1-b).

A PDF with text is read directly (pdfplumber). A scanned or image-only PDF is
read with Tesseract OCR on this server (pdf2image + pytesseract). Nothing is
sent to an outside service. A password-protected PDF is refused.
"""
import io

from core.app.finance_statement import StatementError

MAX_BYTES = 20 * 1024 * 1024
MAX_PAGES = 60
TEXT_MIN = 80  # fewer characters than this on all pages: treat as a scan


def read_lines(data):
    """The text lines of the statement; StatementError when it cannot be read."""
    if not data or len(data) > MAX_BYTES:
        raise StatementError("file kosong atau lebih dari 20 MB")
    if not data.startswith(b"%PDF"):
        raise StatementError("file bukan PDF")
    try:
        import pdfplumber
    except ImportError as error:
        raise StatementError("pembaca PDF belum dipasang di server") from error
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            if len(pdf.pages) > MAX_PAGES:
                raise StatementError(f"PDF lebih dari {MAX_PAGES} halaman")
            text = "\n".join(page.extract_text() or "" for page in pdf.pages)
    except StatementError:
        raise
    except Exception as error:
        raise StatementError("PDF tidak bisa dibuka; pastikan tanpa kata sandi") from error
    if len("".join(text.split())) >= TEXT_MIN:
        return text.splitlines()
    return _ocr(data)


def _ocr(data):
    try:
        from pdf2image import convert_from_bytes
        import pytesseract
    except ImportError as error:
        raise StatementError("pembaca gambar (Tesseract) belum dipasang di server") from error
    try:
        pages = convert_from_bytes(data, dpi=300, last_page=MAX_PAGES)
        return "\n".join(pytesseract.image_to_string(page, lang="eng") for page in pages).splitlines()
    except Exception as error:
        raise StatementError("gambar PDF tidak bisa dibaca") from error
