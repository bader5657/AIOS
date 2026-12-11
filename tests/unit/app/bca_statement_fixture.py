"""A made-up BCA e-Statement PDF for tests (no real bank data).

Laid out like the bank's monthly e-Statement: header, a table TANGGAL /
KETERANGAN / CBG / MUTASI / SALDO with descriptions over several lines, the
balance printed on the last row of a day, a page break with "Bersambung ke
Halaman berikut", and the summary at the end. Text is placed at absolute
positions in Helvetica, as the bank's PDF does.
"""

HEADER = ["REKENING TAHAPAN", "KCP CONTOH", "PELANGGAN CONTOH        NO. REKENING : 0001112223",
          "JL. CONTOH NO. 1        HALAMAN : {page} / {pages}", "PERIODE : {period}", "MATA UANG : IDR"]

# (date, description lines, branch, amount, DB or "", balance or "")
ROWS = [
    ("01/01", ["SALDO AWAL"], "", "", "", "10,000,000.00"),
    ("02/01", ["TRSF E-BANKING DB", "0201/FTSCY/WS95051", "1500000.00", "UNIVERSAL JASA KEMAS"], "",
     "1,500,000.00", "DB", ""),
    ("02/01", ["BIAYA ADM"], "", "10,000.00", "DB", "8,490,000.00"),
    ("05/01", ["TRSF E-BANKING CR", "0501/FTFVA/WS95031", "3550000.00", "IRFAN"], "0938",
     "3,550,000.00", "", "12,040,000.00"),
    ("10/01", ["KARTU DEBIT INDOMARET"], "", "125,500.00", "DB", ""),
    ("10/01", ["TARIKAN ATM 10/01"], "", "500,000.00", "DB", "11,414,500.00"),
    ("15/01", ["BYR VIA E-BANKING", "PLN POSTPAID"], "", "850,000.00", "DB", "10,564,500.00"),
    ("31/01", ["BUNGA"], "", "1,234.56", "", ""),
    ("31/01", ["PAJAK BUNGA"], "", "246.91", "DB", "10,565,487.65"),
]
SUMMARY = [("SALDO AWAL", "10,000,000.00", ""), ("MUTASI CR", "3,551,234.56", "2"),
           ("MUTASI DB", "2,985,746.91", "6"), ("SALDO AKHIR", "10,565,487.65", "")]


def _escape(text):
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _pdf(pages):
    """pages: lists of (x, y, text, size). A minimal PDF with Helvetica."""
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", None,
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    kids = []
    for items in pages:
        stream = "".join(f"BT /F1 {size} Tf {x} {y} Td ({_escape(text)}) Tj ET\n" for x, y, text, size in items)
        objects.append(f"<< /Length {len(stream.encode('latin-1'))} >>\nstream\n{stream}endstream")
        content = len(objects)
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents {content} 0 R "
                       "/Resources << /Font << /F1 3 0 R >> >> >>")
        kids.append(f"{len(objects)} 0 R")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{offset:010d} 00000 n \n" for offset in offsets).encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


def statement_pdf(rows=ROWS, summary=SUMMARY, period="JANUARI 2026", rows_on_first_page=4):
    pages, items, y = [], [], 0

    def start(page):
        nonlocal items, y
        items, y = [], 800
        for line in HEADER:
            items.append((40, y, line.format(page=page, pages=2, period=period), 9))
            y -= 12
        y -= 10
        for x, label in ((40, "TANGGAL"), (90, "KETERANGAN"), (300, "CBG"), (360, "MUTASI"), (480, "SALDO")):
            items.append((x, y, label, 9))
        y -= 14

    start(1)
    for number, (day, texts, branch, amount, side, balance) in enumerate(rows):
        if number == rows_on_first_page:
            items.append((40, 60, "Bersambung ke Halaman berikut", 8))
            pages.append(items)
            start(2)
        items.append((40, y, day, 8))
        items.append((90, y, texts[0], 8))
        if branch:
            items.append((300, y, branch, 8))
        if amount:
            items.append((360, y, amount + (" " + side if side else ""), 8))
        if balance:
            items.append((480, y, balance, 8))
        y -= 11
        for extra in texts[1:]:
            items.append((90, y, extra, 8))
            y -= 11
    y -= 10
    for label, amount, count in summary:
        items.append((300, y, f"{label} : {amount}", 8))
        if count:
            items.append((480, y, count, 8))
        y -= 11
    pages.append(items)
    return _pdf(pages)


def scanned_pdf(pdf):
    """The same statement as pictures only (like a scan): each page rendered, then put in a PDF by Pillow."""
    import io
    import os
    import subprocess
    import tempfile
    from PIL import Image
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run(["pdftoppm", "-r", "200", "-gray", "-png", "-", os.path.join(folder, "p")], input=pdf,
                       check=True, capture_output=True)
        images = [Image.open(os.path.join(folder, name)).convert("L") for name in sorted(os.listdir(folder))]
        out = io.BytesIO()
        images[0].save(out, "PDF", save_all=True, append_images=images[1:], resolution=200)
    return out.getvalue()
