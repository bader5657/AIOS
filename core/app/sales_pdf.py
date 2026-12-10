"""Nota penjualan sebagai PDF (rencana No 10b-4, docs/business/nota_pdf.md).

Owner decisions 2026-12-10 (No 10):
- for now a nota / invoice goes to the Owner and Admins only, not straight
  to the customer (later it may);
- tempo and the due day are **not printed** on what the customer sees; they
  stay visible in the bot.

One A5 page per nota (more when there are many lines). Written with the
standard library only: the PDF base fonts Helvetica (headings) and Courier
(the table, whose fixed width keeps the columns straight), so the server
needs nothing new. Text outside Latin-1 is replaced by '?'.
"""
from decimal import Decimal

from core.app.goods_receipt_form import rupiah

WIDTH, HEIGHT = 420, 595  # A5 portrait, in points
MARGIN = 28
LINE = 12
SIZE = 9
CHAR = SIZE * 0.6  # Courier: every character is 0.6 em wide
COLUMNS = (("No", 2, "right"), ("Banyaknya", 14, "right"), ("Nama Barang", 18, "left"),
           ("Harga", 14, "right"), ("Jumlah", 13, "right"))  # 65 characters: 351 of 364 points
ROWS_PER_PAGE = 28


def _text(value):
    """PDF string contents: Latin-1, with ( ) and \\ escaped."""
    plain = str(value).encode("latin-1", errors="replace").decode("latin-1")
    return plain.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _cut(value, width):
    value = " ".join(str(value).split())
    return value if len(value) <= width else value[:width - 1] + "~"


def _wrap(value, width):
    """The value in pieces of at most width characters, nothing left out: broken at spaces, before a
    '/' (Rp10.000.000 | /kodi), and inside a word only when it is longer than the column (after a
    thousands dot when there is one)."""
    words = " ".join(str(value).replace("/", " /").split()).split(" ")
    pieces, current = [], ""
    for word in words:
        while len(word) > width:
            if current:
                pieces.append(current)
                current = ""
            cut = word.rfind(".", 1, width) + 1 or width  # a number breaks after a thousands dot
            pieces.append(word[:cut])
            word = word[cut:]
        joined = word if not current else current + ("" if word.startswith("/") else " ") + word
        if len(joined) <= width:
            current = joined
        else:
            pieces.append(current)
            current = word
    if current or not pieces:
        pieces.append(current)
    return pieces


def _rows(values):
    """The printed lines of one table row: a cell too wide for its column goes on to the next line."""
    cells = [_wrap(value, width) for value, (_, width, _) in zip(values, COLUMNS)]
    lines = []
    for index in range(max(len(cell) for cell in cells)):
        parts = []
        for cell, (_, width, align) in zip(cells, COLUMNS):
            part = cell[index] if index < len(cell) else ""
            parts.append(part.rjust(width) if align == "right" else part.ljust(width))
        lines.append(" ".join(parts).rstrip())
    return lines


def _row(values):
    return _rows(values)[0]


class _Page:
    def __init__(self):
        self.ops = []

    def text(self, x, y, value, font="F2", size=SIZE):
        self.ops.append(f"BT /{font} {size} Tf {x:.1f} {y:.1f} Td ({_text(value)}) Tj ET")

    def right(self, x, y, value, size=SIZE):
        """Courier text ending at x."""
        self.text(x - len(str(value)) * size * 0.6, y, value, "F2", size)

    def rule(self, y, width=0.6):
        self.ops.append(f"{width} w {MARGIN} {y:.1f} m {WIDTH - MARGIN} {y:.1f} l S")


def _document(pages):
    """The PDF bytes of pages (lists of content operators)."""
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", None,
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding >>",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    kids = []
    for page in pages:
        stream = "\n".join(page.ops).encode("latin-1")
        objects.append(f"<< /Length {len(stream)} >>\nstream\n".encode("latin-1") + stream + b"\nendstream")
        content = len(objects)
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {WIDTH} {HEIGHT}] "
                       f"/Resources << /Font << /F1 3 0 R /F2 4 0 R /F3 5 0 R >> >> /Contents {content} 0 R >>")
        kids.append(len(objects))
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(f'{k} 0 R' for k in kids)}] /Count {len(kids)} >>"
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        body = body if isinstance(body, bytes) else body.encode("latin-1")
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    start = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode()
    return bytes(out)


def nota_pdf(nota):
    """The PDF of a nota.

    nota: {'business': [lines of the letterhead, may be empty], 'number': 'P-0001', 'day': date,
           'customer': name, 'city': city, 'address': address or None,
           'lines': [(amount text, product name, price text, line total)], 'total', 'paid',
           'printed': date}. No tempo and no due day: they are not for the customer.
    """
    chunks, used = [[]], 0  # pages of rows, each row its printed lines; a row is not split over pages
    for number, (amount, name, price, total) in enumerate(nota["lines"], 1):
        printed = _rows([number, amount, name, price, rupiah(total)])
        if used and used + len(printed) > ROWS_PER_PAGE:
            chunks.append([])
            used = 0
        chunks[-1].append(printed)
        used += len(printed)
    pages = []
    for index, chunk in enumerate(chunks):
        page = _Page()
        y = HEIGHT - MARGIN - 8
        for position, line in enumerate(nota.get("business") or []):
            page.text(MARGIN, y, line, "F1" if position == 0 else "F3", 13 if position == 0 else 8)
            y -= 16 if position == 0 else 10
        if nota.get("business"):
            y -= 4
            page.rule(y + 6, 1)
        page.text(MARGIN, y - 10, "NOTA", "F1", 16)
        page.right(WIDTH - MARGIN, y - 4, f"No. {nota['number']}")
        page.right(WIDTH - MARGIN, y - 4 - LINE, f"Tanggal {nota['day']:%d-%m-%Y}")
        y -= 40
        page.text(MARGIN, y, "Kepada:", "F3", 8)
        page.text(MARGIN + 40, y, f"{nota['customer']} ({nota['city']})", "F1", 10)
        if nota.get("address"):
            y -= LINE
            page.text(MARGIN + 40, y, _cut(nota["address"], 70), "F3", 8)
        if len(chunks) > 1:
            page.right(WIDTH - MARGIN, y, f"Hal. {index + 1}/{len(chunks)}", 8)
        y -= LINE + 6
        page.rule(y + LINE - 2, 1)
        page.text(MARGIN, y, _row([name for name, _, _ in COLUMNS]))
        page.rule(y - 4)
        y -= LINE + 2
        for printed in chunk:
            for line in printed:
                page.text(MARGIN, y, line)
                y -= LINE
        page.rule(y + LINE - 4)
        if index == len(chunks) - 1:
            total, paid = Decimal(nota["total"]), Decimal(nota["paid"])
            right = MARGIN + sum(width for _, width, _ in COLUMNS) * CHAR + (len(COLUMNS) - 1) * CHAR
            y -= 6
            page.text(right - 150, y, "TOTAL", "F1", 10)
            page.right(right, y, rupiah(total), 10)
            if paid > 0:
                y -= LINE + 2
                page.text(right - 150, y, "Dibayar", "F3", 9)
                page.right(right, y, rupiah(paid))
                y -= LINE + 2
                if paid >= total:
                    page.text(right - 150, y, "LUNAS", "F1", 10)
                else:
                    page.text(right - 150, y, "Sisa", "F1", 10)
                    page.right(right, y, rupiah(total - paid), 10)
            y -= 40
            page.text(MARGIN + 10, y, "Penerima,", "F3", 9)
            page.text(WIDTH - MARGIN - 110, y, "Hormat kami,", "F3", 9)
            y -= 50
            page.text(MARGIN + 10, y, "(.................)", "F3", 9)
            page.text(WIDTH - MARGIN - 110, y, "(.................)", "F3", 9)
        page.text(MARGIN, MARGIN - 10, f"Dicetak {nota['printed']:%d-%m-%Y} dari AIOS", "F3", 7)
        pages.append(page)
    return _document(pages)
