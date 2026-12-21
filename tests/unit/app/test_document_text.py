import io
import unittest
import zipfile

from core.app import document_text
from core.app.document_text import DocumentError, kind_of, parts_of, text_of

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
S = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'


def zipped(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, text in files.items():
            archive.writestr(name, text)
    return buffer.getvalue()


def word(body):
    return zipped({"[Content_Types].xml": "<Types/>",
                   "word/document.xml": f"<w:document {W}><w:body>{body}</w:body></w:document>"})


def excel(rows_xml, shared=("Nama", "Ukuran", "Kardus Uji")):
    strings = "".join(f"<si><t>{text}</t></si>" for text in shared)
    return zipped({
        "xl/workbook.xml": f'<workbook {S} {R}><sheets><sheet name="Daftar" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                                      '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>',
        "xl/sharedStrings.xml": f"<sst {S}>{strings}</sst>",
        "xl/worksheets/sheet1.xml": f"<worksheet {S}><sheetData>{rows_xml}</sheetData></worksheet>"})


class DocumentTextTests(unittest.TestCase):
    def test_word_paragraphs_and_tables(self):
        data = word('<w:p><w:r><w:t>Jurnal kemasan</w:t></w:r></w:p><w:p/>'
                    '<w:p><w:r><w:t xml:space="preserve">Gramatur </w:t></w:r><w:r><w:t>150</w:t></w:r></w:p>'
                    '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Bahan</w:t></w:r></w:p></w:tc>'
                    '<w:tc><w:p><w:r><w:t>K150</w:t></w:r></w:p></w:tc></w:tr></w:tbl>')
        self.assertEqual(kind_of("jurnal.docx", data), "word")
        self.assertEqual(text_of("word", data), "Jurnal kemasan\nGramatur 150\nBahan | K150")

    def test_word_text_inside_content_controls(self):
        data = word('<w:sdt><w:sdtContent><w:p><w:r><w:t>Isian formulir</w:t></w:r></w:p></w:sdtContent></w:sdt>'
                    '<w:p><w:r><w:t>Akhir</w:t></w:r></w:p>')
        self.assertEqual(text_of("word", data), "Isian formulir\nAkhir")

    def test_excel_rows_carry_their_column_names(self):
        rows = ('<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
                '<row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2"><v>30.0</v></c><c r="D2" t="inlineStr">'
                '<is><t>catatan</t></is></c></row>')
        data = excel(rows)
        self.assertEqual(kind_of("daftar.xlsx", data), "excel")
        self.assertEqual(text_of("excel", data),
                         "Lembar: Daftar\nNama | Ukuran\nNama: Kardus Uji; Ukuran: 30; Kolom 4: catatan")

    def test_csv_and_text(self):
        data = "Nama;Jumlah\nKardus Uji;12\n".encode()
        self.assertEqual(kind_of("data.csv", data), "csv")
        self.assertEqual(text_of("csv", data), "Nama | Jumlah\nNama: Kardus Uji; Jumlah: 12")
        self.assertEqual(kind_of("catatan.txt", "Catatan uji\r\n\r\n\r\n\r\nbaris dua".encode()), "teks")
        self.assertEqual(text_of("teks", "Catatan uji\r\n\r\n\r\n\r\nbaris dua".encode()), "Catatan uji\n\nbaris dua")

    def test_refused_files_get_a_plain_reason(self):
        old = document_text.OLD_OFFICE + b"\x00" * 20
        self.assertIsNone(kind_of("lama.doc", old))
        self.assertIn(".docx", document_text.why_not("lama.doc", old))
        self.assertIsNone(kind_of("foto.jpg", b"\xff\xd8\xff\x00"))
        self.assertIsNone(kind_of("x.zip", zipped({"a.txt": "x"})))
        self.assertIsNone(kind_of("rusak.docx", b"PK\x03\x04rusak"))
        with self.assertRaises(DocumentError):
            text_of("word", word(""))
        with self.assertRaises(DocumentError):
            text_of("excel", b"PK\x03\x04rusak")

    def test_pdf_uses_the_given_reader_and_its_message(self):
        self.assertEqual(text_of("pdf", b"%PDF-1", lambda data: ["Halaman satu", "dua"]), "Halaman satu\ndua")
        self.assertEqual(kind_of("x.pdf", b"%PDF-1.7"), "pdf")

        def broken(data):
            raise ValueError("PDF tidak bisa dibaca atau masih berkata sandi")
        with self.assertRaisesRegex(DocumentError, "berkata sandi"):
            text_of("pdf", b"%PDF-1", broken)
        with self.assertRaises(DocumentError):
            text_of("pdf", b"%PDF-1")

    def test_parts_are_cut_at_line_ends(self):
        text = "\n".join(f"baris {n} " + "kata " * 30 for n in range(40))
        parts = parts_of(text, size=500)
        self.assertTrue(all(len(part) <= 500 for part in parts))
        self.assertEqual(" ".join(" ".join(parts).split()), " ".join(text.split()))
        long = parts_of("a" * 1200 + " b", size=500)
        self.assertEqual([len(part) for part in long], [500, 500, 202])
        with self.assertRaises(DocumentError):
            parts_of("kata " * 2000, size=5)  # more than MAX_PARTS


if __name__ == "__main__":
    unittest.main()
