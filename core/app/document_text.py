"""Text of Word, Excel, CSV and text files, read by code on this server (Masukan I4, docs/business/baca_dokumen.md).

Standard library only: an .xlsx or .docx is a zip of XML files. Formulas are read as the value Excel saved;
macros and links are never run or followed. PDF text comes from the existing reader (core.adapters.pdf_text),
passed in by the transport. Nothing of a file's content is printed or logged here.
"""
import csv
import io
import re
import xml.etree.ElementTree as ET
import zipfile

KINDS = ("word", "excel", "csv", "pdf", "teks")
KIND_LABELS = {"word": "Word", "excel": "Excel", "csv": "CSV", "pdf": "PDF", "teks": "Teks"}
TEXT_NAMES = (".txt", ".md")
OLD_OFFICE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # .doc / .xls, and every password-protected Office file
MAX_XML = 60 * 1024 * 1024  # unpacked size of one part of a zip file
MAX_ROWS = 20000
MAX_CHARACTERS = 1_500_000
PART = 1000  # characters per searchable part
MAX_PARTS = 1500
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"


class DocumentError(Exception):
    """A file that cannot be read; the message is for the Owner and never holds the file's content."""


def kind_of(name, data):
    """'word', 'excel', 'csv', 'pdf', 'teks', or None for a file this reader does not take."""
    name = (name or "").lower()
    data = bytes(data or b"")
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                names = set(archive.namelist())
        except (zipfile.BadZipFile, OSError):
            return None
        if "word/document.xml" in names:
            return "word"
        if "xl/workbook.xml" in names:
            return "excel"
        return None
    if data.startswith(OLD_OFFICE) or b"\x00" in data[:4096]:
        return None
    if name.endswith(".csv"):
        return "csv"
    if name.endswith(TEXT_NAMES):
        return "teks"
    return None


def why_not(name, data):
    """The Owner's message for a file kind_of refused."""
    if bytes(data or b"").startswith(OLD_OFFICE):
        return ("Berkas ini Word/Excel model lama (.doc/.xls) atau berkata sandi. Buka di Word/Excel, simpan "
                "sebagai .docx atau .xlsx tanpa kata sandi, lalu kirim lagi.")
    return "Berkas ini belum bisa dibaca. Yang bisa: Word (.docx), Excel (.xlsx), CSV, PDF, atau teks (.txt)."


def _xml(archive, member):
    info = archive.getinfo(member)
    if info.file_size > MAX_XML:
        raise DocumentError("Berkas terlalu besar untuk dibaca.")
    return ET.fromstring(archive.read(member))


def _open(data):
    try:
        return zipfile.ZipFile(io.BytesIO(bytes(data)))
    except (zipfile.BadZipFile, OSError):
        raise DocumentError("Berkas rusak atau bukan Word/Excel.") from None


def _paragraph(element):
    words = []
    for node in element.iter():
        if node.tag == W + "t" and node.text:
            words.append(node.text)
        elif node.tag == W + "tab":
            words.append("\t")
        elif node.tag in (W + "br", W + "cr"):
            words.append("\n")
    return "".join(words).strip()


def word_text(data):
    """Paragraphs and table rows of a .docx, in order."""
    with _open(data) as archive:
        try:
            root = _xml(archive, "word/document.xml")
        except (KeyError, ET.ParseError):
            raise DocumentError("Berkas Word rusak.") from None
    body = root.find(W + "body")
    lines = []
    _blocks(body if body is not None else [], lines)
    return "\n".join(lines)


def _blocks(parent, lines):
    """Paragraphs and table rows, also inside content controls and custom XML (forms and templates)."""
    for child in parent:
        if child.tag == W + "p":
            line = _paragraph(child)
            if line:
                lines.append(line)
        elif child.tag == W + "tbl":
            for row in child.iter(W + "tr"):
                cells = [" ".join(_paragraph(p) for p in cell.iter(W + "p")).strip() for cell in row.iter(W + "tc")]
                if any(cells):
                    lines.append(" | ".join(cells))
        elif child.tag in (W + "sdt", W + "sdtContent", W + "customXml"):
            _blocks(child, lines)


def _column(reference):
    letters = re.match(r"[A-Z]*", reference or "").group(0)
    number = 0
    for letter in letters:
        number = number * 26 + ord(letter) - 64
    return max(number - 1, 0)


def _value(cell, shared):
    kind = cell.get("t")
    if kind == "inlineStr":
        return "".join(t.text or "" for t in cell.iter(S + "t"))
    found = cell.find(S + "v")
    text = found.text if found is not None and found.text is not None else ""
    if kind == "s":
        try:
            return shared[int(text)]
        except (ValueError, IndexError):
            return ""
    if kind == "b":
        return "ya" if text == "1" else "tidak"
    if kind in (None, "n") and re.fullmatch(r"-?[0-9]+\.0+", text):
        return text.split(".")[0]
    if kind in (None, "n") and re.fullmatch(r"-?[0-9]+\.[0-9]+", text):
        # A number as Excel keeps it ("1898.5"): written the Indonesian way, so a point is never a decimal.
        return text.replace(".", ",")
    return text


def _table_lines(rows):
    """Rows as lines; with a header row, each value carries its column name ("Nama: Kardus; Ukuran: 30x20")."""
    rows = [[value.strip() for value in row] for row in rows]
    rows = [row for row in rows if any(row)]
    if not rows:
        return []
    header = rows[0]
    named = sum(1 for value in header if value and not re.fullmatch(r"[-0-9.,]+", value)) >= max(2, len(header) // 2)
    lines = [" | ".join(value for value in header if value)]
    for row in rows[1:]:
        if named:
            pairs = [f"{header[i] if i < len(header) and header[i] else f'Kolom {i + 1}'}: {value}"
                     for i, value in enumerate(row) if value]
            lines.append("; ".join(pairs))
        else:
            lines.append(" | ".join(value for value in row if value))
    return lines


def excel_text(data):
    """Every sheet of an .xlsx: its name, then its rows (values as saved, formulas as their result)."""
    lines = []
    for name, rows in excel_sheets(data):
        table = _table_lines(rows)
        if table:
            lines.append(f"Lembar: {name}")
            lines += table
    return "\n".join(lines)


def excel_sheets(data):
    """[(sheet name, rows)] of an .xlsx; each row a list of cell texts (formulas as their saved result)."""
    with _open(data) as archive:
        try:
            names = set(archive.namelist())
            shared = []
            if "xl/sharedStrings.xml" in names:
                shared = ["".join(t.text or "" for t in item.iter(S + "t"))
                          for item in _xml(archive, "xl/sharedStrings.xml").iter(S + "si")]
            book = _xml(archive, "xl/workbook.xml")
            targets = {}
            if "xl/_rels/workbook.xml.rels" in names:
                for rel in _xml(archive, "xl/_rels/workbook.xml.rels").iter(REL + "Relationship"):
                    target = rel.get("Target", "").lstrip("/")
                    targets[rel.get("Id")] = target if target.startswith("xl/") else "xl/" + target
            sheets, count = [], 0
            for sheet in book.iter(S + "sheet"):
                member = targets.get(sheet.get(R))
                if member not in names:
                    continue
                rows = []
                for row in _xml(archive, member).iter(S + "row"):
                    values = {}
                    for cell in row.iter(S + "c"):
                        values[_column(cell.get("r"))] = _value(cell, shared)
                    if values:
                        rows.append([values.get(i, "") for i in range(max(values) + 1)])
                    count += 1
                    if count > MAX_ROWS:
                        raise DocumentError(f"Excel lebih dari {MAX_ROWS} baris; pecah dulu menjadi beberapa berkas.")
                sheets.append((sheet.get("name") or "tanpa nama", rows))
        except (KeyError, ET.ParseError):
            raise DocumentError("Berkas Excel rusak.") from None
    return sheets


def _decode(data):
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return bytes(data).decode(encoding)
        except UnicodeDecodeError:
            continue
    return bytes(data).decode("latin-1")


def csv_text(data):
    return "\n".join(_table_lines(csv_rows(data)))


def csv_rows(data):
    """The rows of a CSV file (comma, semicolon or tab), each a list of cell texts."""
    text = _decode(data)
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.reader(io.StringIO(text), dialect))
    if len(rows) > MAX_ROWS:
        raise DocumentError(f"CSV lebih dari {MAX_ROWS} baris; pecah dulu menjadi beberapa berkas.")
    return rows


def sheets_of(kind, data):
    """[(sheet name, rows)] of an Excel or CSV file; DocumentError when it cannot be read."""
    if kind == "excel":
        return excel_sheets(data)
    if kind == "csv":
        return [("CSV", csv_rows(data))]
    raise DocumentError("Hanya Excel (.xlsx) atau CSV yang bisa dibaca sebagai tabel.")


def text_of(kind, data, pdf_lines=None):
    """The file's text; DocumentError when it cannot be read or holds no text."""
    if kind == "word":
        text = word_text(data)
    elif kind == "excel":
        text = excel_text(data)
    elif kind == "csv":
        text = csv_text(data)
    elif kind == "teks":
        text = _decode(data)
    elif kind == "pdf":
        if pdf_lines is None:
            raise DocumentError("Pembaca PDF belum aktif.")
        try:
            text = "\n".join(pdf_lines(bytes(data)))
        except Exception as error:  # the PDF reader's own message is safe to show
            raise DocumentError(str(error) or "PDF tidak bisa dibaca.") from None
    else:
        raise DocumentError(why_not("", data))
    text = "\n".join(line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"))
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        if kind == "pdf":
            raise DocumentError("PDF ini tidak memuat tulisan (hasil scan atau foto). Kirim versi Word atau PDF "
                                "yang tulisannya bisa dipilih.")
        raise DocumentError("Tidak ada tulisan yang terbaca di berkas ini.")
    if len(text) > MAX_CHARACTERS:
        raise DocumentError("Berkas terlalu panjang (lebih dari sekitar 500 halaman); pecah dulu.")
    return text


def parts_of(text, size=PART):
    """The text cut at line ends into parts of at most `size` characters, for searching."""
    parts, current = [], ""
    for line in text.split("\n"):
        while len(line) > size:
            cut = line.rfind(" ", 0, size)
            cut = cut if cut > size // 2 else size
            if current:
                parts.append(current)
                current = ""
            parts.append(line[:cut].strip())
            line = line[cut:].strip()
        if current and len(current) + 1 + len(line) > size:
            parts.append(current)
            current = line
        else:
            current = f"{current}\n{line}" if current else line
    if current.strip():
        parts.append(current)
    parts = [part.strip() for part in parts if part.strip()]
    if len(parts) > MAX_PARTS:
        raise DocumentError("Berkas terlalu panjang (lebih dari sekitar 500 halaman); pecah dulu.")
    return parts
