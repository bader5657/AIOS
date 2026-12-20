"""Isian berkolom untuk form dari bot (rencana W6, docs/business/web.md).

Owner 2026-12-18: "Ubah dan Hapus berkolom di web". Every form the bot sends to be filled in or changed
(`Pesanan:`, `Produk:`, `Masukkan data pelanggan:`, `Ubah tanggal:`, `Produksi:` ...) is read here into
fields and tables, shown as a column form, and written back in exactly the same shape, so the bot's own
reader takes it as if it had been typed. The labels come from the bot's message, never from the browser.
"""
import re

MAX_ROWS = 300
EXTRA_ROWS = 3
NUMBERED = re.compile(r"\s*\d+[.)]\s")
NOT_FORM_HEADINGS = ("cara ", "periksa ", "perintah ", "saya ingat", "bagaimana")
MAX_COLUMNS = 6
MAX_VALUE = 300
SECTION_NAMES = frozenset({"barang", "bahan", "kerja"})
HEADERS = {"barang": ("Produk", "Jumlah", "Harga"),
           "bahan": ("Bahan (nama di stok)", "Takaran per pcs: out N untuk lembaran, atau mis. 0,2 kg"),
           "kerja": ("Pekerjaan (nama di daftar biaya)", "Selesai per hari (pcs)")}
# Owner 2026-12-20 ("belum jelas apa yang dimasukkan"): what each part of the product form wants, shown under
# it; and the example in an empty box. Only the product form has these labels and sections.
NOTES = {"bahan": "Satu baris untuk setiap bahan yang dipakai membuat produk ini. Pilih nama bahan dari daftar "
                  "stok (ketik sebagian, lalu pilih). Takaran: bahan lembaran ditulis out N, artinya 1 lembar "
                  "jadi N pcs (mis. out 2). Bahan lain ditulis jumlah untuk 1 pcs, mis. 0,01 kg lem. Produk yang "
                  "punya bahan masuk daftar 🏭 Produksi.",
         "kerja": "Boleh dikosongkan. Untuk HPP: pekerjaan harian dari daftar biaya (mis. Pond) dan berapa pcs "
                  "selesai dalam sehari."}
EXAMPLES = {"bahan": ("mis. SH EF 700x565 K125", "mis. out 2 atau 0,01 kg"), "kerja": ("mis. Pond", "mis. 2.000")}
FIELD_NOTES = {"nama": "Jangan diganti: nama lain menjadi produk baru.",
               "ukuran": "Boleh kosong, mis. 20x20x8 cm.",
               "harga jual": "Mis. 2.500 (per pcs) atau 50.000 per kodi.",
               "sambungan": "lem, stitching atau langsung (boleh kosong).",
               "beli jadi": "Isi harga beli hanya bila produk ini dibeli jadi, mis. 25.000 per kodi. "
                            "Kosongkan bila selalu dibuat sendiri.",
               "isi ikat": "Isi 1 ikat atau coli dalam pcs, mis. 50 (boleh kosong)."}
PRODUCT_HEADINGS = ("produk:", "produk baru:")
# Owner 2026-12-20: in Update stok, "Barang jadi:" and "Bahan:" only group the "<nama>: <jumlah>" lines under
# them; they are not tables (the Bahan/Takaran table there was empty and unclear).
GROUP_NAMES = frozenset({"barang jadi", "bahan"})


def _row_like(line):
    return ";" in line or ":" not in line


def parse(text):
    """(heading, items) of a bot form, or None. items: ("field", label, value), ("section", label, rows)
    with rows as lists of cells, or ("text", line) kept as it is."""
    lines = [line.rstrip() for line in (text or "").splitlines() if line.strip()]
    if len(lines) < 2 or not lines[0].endswith(":") or ";" in lines[0] or not _form_heading(lines[0]):
        return None
    if any(NUMBERED.match(line) for line in lines[1:]):
        return None  # A numbered list is steps or a list to read, not a form.
    items, section = [], None
    for number, line in enumerate(lines[1:], start=1):
        label, separator, value = line.partition(":")
        is_label = bool(separator) and 0 < len(label.strip()) <= 40 and ";" not in label
        if section is not None and (_row_like(line) or not is_label):
            section[2].append([cell.strip() for cell in line.split(";")][:MAX_COLUMNS])
            continue
        if is_label:
            following = lines[number + 1] if number + 1 < len(lines) else ""
            follow_label, follow_separator, follow_value = following.partition(":")
            # Never in the product form: there an empty "Bahan:" is its recipe table, even before "Kerja:".
            if (not value.strip() and label.strip().casefold() in GROUP_NAMES and follow_separator
                    and follow_value.strip() and ";" not in following and 0 < len(follow_label.strip()) <= 40
                    and lines[0].casefold() not in PRODUCT_HEADINGS):
                section = None
                items.append(("text", line))  # a group heading, written back as it is
                continue
            if not value.strip() and (label.strip().casefold() in SECTION_NAMES
                                      or (following and ";" in following)):
                section = ("section", label.strip(), [])
                items.append(section)
            else:
                section = None
                items.append(("field", label.strip(), value.strip()))
        else:
            section = None
            items.append(("text", line))
    if not any(item[0] in ("field", "section") for item in items):
        return None
    return lines[0], items


def _form_heading(line):
    """A form starts with plain words ("Pesanan:", "Produk:", "Masukkan data pelanggan:"); a list, a how-to or a
    check starts with an emoji or with words like Cara / Periksa (the Owner saw an edit button on them)."""
    words = line.strip()
    return (len(words) <= 40 and words[0].isalpha()
            and not words.casefold().startswith(NOT_FORM_HEADINGS))


def columns(item):
    """How many cells a section's rows get in the column form."""
    _, label, rows = item
    header = HEADERS.get(label.casefold(), ())
    return max([len(header), 2] + [len(row) for row in rows])


def header(item):
    names = HEADERS.get(item[1].casefold(), ())
    return [names[n] if n < len(names) else f"Isi {n + 1}" for n in range(columns(item))]


def _clean(value, cell=False):
    value = " ".join(str(value or "").split())[:MAX_VALUE]
    return value.replace(";", ",") if cell else value


def rebuild(parsed, value):
    """The bot form text again, with every value from value(name): f<i> for a field, s<i>_<row>_<col> for a
    section cell. Rows with nothing after their first cell are left out."""
    heading, items = parsed
    lines = [heading]
    for number, item in enumerate(items):
        if item[0] == "text":
            lines.append(item[1])
        elif item[0] == "field":
            lines.append(f"{item[1]}: {_clean(value(f'f{number}'))}".rstrip())
        else:
            lines.append(f"{item[1]}:")
            for row in range(min(len(item[2]) + EXTRA_ROWS, MAX_ROWS)):
                cells = [_clean(value(f"s{number}_{row}_{col}"), cell=True) for col in range(columns(item))]
                while cells and not cells[-1]:
                    cells.pop()
                # A row with only its first cell (e.g. a product with no amount) says nothing: left out.
                if len(cells) >= 2 and any(cells[1:]):
                    lines.append("; ".join(cells))
    return "\n".join(lines)


def name_ok(name):
    return re.fullmatch(r"(f\d{1,3}|s\d{1,3}_\d{1,3}_\d)", name) is not None
