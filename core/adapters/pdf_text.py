"""Text lines of a PDF, read on this server with pypdf (rencana K1-b).

Used for the BCA e-Statement: the bytes are never sent anywhere. A PDF with
text is read directly; a scanned or image-only PDF (Owner 2026-12-11:
accepted, not refused) is read with Tesseract OCR on this server: poppler's
pdftoppm turns its pages into pictures in a temporary folder in memory
(/dev/shm; without it a scan is refused), removed straight after.
"""
import io
import logging
import os
import shutil
import subprocess
import tempfile

from core.app.bca_statement import MAX_BYTES, MAX_PAGES, StatementError

# pypdf warns about small file defects on its own logger; nothing of the file goes there.
logging.getLogger("pypdf").setLevel(logging.ERROR)


def pdf_lines(data):
    """The text lines of a PDF (bytes), page by page; StatementError when it cannot be read."""
    if type(data) is not bytes or not data.startswith(b"%PDF"):
        raise StatementError("file ini bukan PDF")
    if len(data) > MAX_BYTES:
        raise StatementError("file terlalu besar (paling besar 5 MB)")
    try:
        from pypdf import PdfReader
    except ImportError:
        raise StatementError("pembaca PDF (pypdf) belum dipasang di server") from None
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise StatementError("PDF masih berkata sandi; unduh ulang e-Statement tanpa kata sandi")
        if len(reader.pages) > MAX_PAGES:
            raise StatementError(f"PDF lebih dari {MAX_PAGES} halaman")
        lines = []
        for page in reader.pages:
            lines.extend((page.extract_text(extraction_mode="layout") or "").splitlines())
        pages = len(reader.pages)
    except StatementError:
        raise
    except Exception:
        # A broken, protected or unusual file: never echo its content.
        raise StatementError("PDF tidak bisa dibaca atau masih berkata sandi") from None
    if len("".join("".join(lines).split())) >= MIN_TEXT * pages:
        return lines
    return ocr_lines(data, pages)


MIN_TEXT = 40  # characters per page below which a PDF counts as pictures (a scan)
OCR_PAGES = 20
OCR_SECONDS = 120


def ocr_lines(data, pages):
    """Text lines of a scanned PDF, read with Tesseract here; StatementError when not possible."""
    pdftoppm, tesseract = shutil.which("pdftoppm"), shutil.which("tesseract")
    if not pdftoppm or not tesseract:
        raise StatementError("PDF ini berupa gambar (scan), dan pembaca gambar (Tesseract OCR) belum "
                             "dipasang di server")
    if pages > OCR_PAGES:
        raise StatementError(f"PDF scan lebih dari {OCR_PAGES} halaman")
    memory = "/dev/shm"
    if not os.path.isdir(memory) or not os.access(memory, os.W_OK):
        # Page pictures of a bank statement never go to a disk folder.
        raise StatementError("PDF ini berupa gambar (scan), dan server tidak punya tempat sementara di memori "
                             "(/dev/shm) untuk membacanya")
    lines = []
    try:
        with tempfile.TemporaryDirectory(prefix="aios-ocr-", dir=memory) as folder:
            subprocess.run([pdftoppm, "-r", "300", "-gray", "-png", "-", os.path.join(folder, "p")],
                           input=data, capture_output=True, timeout=OCR_SECONDS, check=True)
            for name in sorted(os.listdir(folder), key=lambda n: (len(n), n)):
                done = subprocess.run([tesseract, os.path.join(folder, name), "stdout", "-l", "eng", "--psm", "6"],
                                      capture_output=True, timeout=OCR_SECONDS, check=True)
                lines.extend(done.stdout.decode("utf-8", errors="replace").splitlines())
    except (subprocess.SubprocessError, OSError):
        raise StatementError("PDF scan tidak bisa dibaca dengan OCR") from None
    if not "".join(lines).strip():
        raise StatementError("tidak ada tulisan yang terbaca di PDF ini")
    return lines
