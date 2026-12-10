"""A small Excel (.xlsx) writer on the standard library only.

Enough for plain report sheets: text, numbers (thousands grouped, up to six
decimals shown) and dates, a bold header row, column widths and a frozen
header. Rows are lists of str, int, Decimal, date, Formula or None.

A Formula is written with the value it has now, so viewers that do not
calculate (phones, Telegram preview) still show it; Excel and LibreOffice
recalculate every formula when the file opens. Text from forms is never a
formula: only Formula cells are.
"""
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
import io
import re
from xml.sax.saxutils import escape
import zipfile

EPOCH = date(1899, 12, 30)
# Characters XML 1.0 does not allow; dropped from text.
_ILLEGAL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]")
MAX_TEXT = 32767  # Excel's limit for one cell
STYLE_HEADER, STYLE_DATE, STYLE_DECIMAL, STYLE_WHOLE = 1, 2, 3, 4

CONTENT_TYPES = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                 '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                 '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                 '<Default Extension="xml" ContentType="application/xml"/>'
                 '<Override PartName="/xl/workbook.xml" '
                 'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                 '<Override PartName="/xl/styles.xml" '
                 'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                 '{sheets}</Types>')
SHEET_TYPE = ('<Override PartName="/xl/worksheets/sheet{n}.xml" '
              'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>')
ROOT_RELS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
             '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
             '<Relationship Id="rId1" '
             'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
             'Target="xl/workbook.xml"/></Relationships>')
NS_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
STYLES = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
          f'<styleSheet xmlns="{NS_MAIN}">'
          '<numFmts count="2"><numFmt numFmtId="164" formatCode="dd-mm-yyyy"/>'
          '<numFmt numFmtId="165" formatCode="#,##0.######"/></numFmts>'
          '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
          '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
          '<fills count="2"><fill><patternFill patternType="none"/></fill>'
          '<fill><patternFill patternType="gray125"/></fill></fills>'
          '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
          '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
          '<cellXfs count="5"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
          '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
          '<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
          '<xf numFmtId="165" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
          '<xf numFmtId="3" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/></cellXfs>'
          '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
          '</styleSheet>')


@dataclass(frozen=True)
class Formula:
    """A cell formula without the leading '=', and its current value (number, text or None)."""
    expression: str
    value: object = None


def column(index):
    """Column letters for a 0-based index: 0 → A, 26 → AA."""
    letters = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        letters = chr(65 + rest) + letters
    return letters


def _text(value):
    return escape(_ILLEGAL.sub("", value)[:MAX_TEXT])


def _cell(reference, value, header):
    if value is None or value == "":
        return ""
    if header:
        return f'<c r="{reference}" s="{STYLE_HEADER}" t="inlineStr"><is><t>{_text(str(value))}</t></is></c>'
    if isinstance(value, Formula):
        return _formula(reference, value)
    if isinstance(value, bool):
        raise TypeError("booleans are not written")
    if isinstance(value, datetime):
        raise TypeError("write a date, not a datetime")
    if isinstance(value, date):
        return f'<c r="{reference}" s="{STYLE_DATE}"><v>{(value - EPOCH).days}</v></c>'
    if isinstance(value, (int, Decimal)):
        number = Decimal(value)
        if not number.is_finite():
            raise ValueError("numbers must be finite")
        style = STYLE_DECIMAL if number != number.to_integral_value() else STYLE_WHOLE
        return f'<c r="{reference}" s="{style}"><v>{format(number.normalize(), "f")}</v></c>'
    if isinstance(value, str):
        space = ' xml:space="preserve"' if value != value.strip() else ""
        return f'<c r="{reference}" t="inlineStr"><is><t{space}>{_text(value)}</t></is></c>'
    raise TypeError(f"cannot write {type(value).__name__}")


def _formula(reference, formula):
    expression = _text(formula.expression.removeprefix("="))
    value = formula.value
    if isinstance(value, (int, Decimal)) and not isinstance(value, bool):
        number = Decimal(value)
        style = STYLE_DECIMAL if number != number.to_integral_value() else STYLE_WHOLE
        return f'<c r="{reference}" s="{style}"><f>{expression}</f><v>{format(number.normalize(), "f")}</v></c>'
    text = "" if value is None else _text(str(value))
    return f'<c r="{reference}" t="str"><f>{expression}</f><v>{text}</v></c>'


def _sheet(header, rows, widths):
    cols = "".join(f'<col min="{n}" max="{n}" width="{w}" customWidth="1"/>'
                   for n, w in enumerate(widths, 1))
    lines = [f'<row r="1">' + "".join(_cell(f"{column(i)}1", v, True) for i, v in enumerate(header)) + "</row>"]
    for number, row in enumerate(rows, 2):
        lines.append(f'<row r="{number}">'
                     + "".join(_cell(f"{column(i)}{number}", v, False) for i, v in enumerate(row)) + "</row>")
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            f'<worksheet xmlns="{NS_MAIN}" xmlns:r="{NS_REL}">'
            '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" '
            'state="frozen"/></sheetView></sheetViews>'
            + (f"<cols>{cols}</cols>" if cols else "")
            + "<sheetData>" + "".join(lines) + "</sheetData></worksheet>")


def workbook(sheets):
    """The .xlsx file as bytes. sheets: (name, header, rows, widths) in order."""
    if not sheets:
        raise ValueError("at least one sheet")
    names = [name for name, *_ in sheets]
    if len(set(n.casefold() for n in names)) != len(names) or any(
            not n or len(n) > 31 or re.search(r"[\[\]:*?/\\]", n) for n in names):
        raise ValueError("sheet names must be unique, 1 to 31 characters, without []:*?/\\")
    entries = "".join(f'<sheet name="{escape(name)}" sheetId="{n}" r:id="rId{n}"/>'
                      for n, name in enumerate(names, 1))
    rels = "".join(f'<Relationship Id="rId{n}" '
                   'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
                   f'Target="worksheets/sheet{n}.xml"/>' for n in range(1, len(names) + 1))
    rels += (f'<Relationship Id="rId{len(names) + 1}" '
             'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
             'Target="styles.xml"/>')
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", CONTENT_TYPES.format(
            sheets="".join(SHEET_TYPE.format(n=n) for n in range(1, len(names) + 1))))
        archive.writestr("_rels/.rels", ROOT_RELS)
        archive.writestr("xl/workbook.xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                         f'<workbook xmlns="{NS_MAIN}" xmlns:r="{NS_REL}"><sheets>{entries}</sheets>'
                         # Excel recalculates every formula when the file opens.
                         '<calcPr calcId="191029" fullCalcOnLoad="1"/></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                         '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                         + rels + "</Relationships>")
        archive.writestr("xl/styles.xml", STYLES)
        for n, (_, header, rows, widths) in enumerate(sheets, 1):
            archive.writestr(f"xl/worksheets/sheet{n}.xml", _sheet(header, rows, widths))
    return buffer.getvalue()
