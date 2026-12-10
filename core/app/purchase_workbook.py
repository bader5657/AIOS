"""Lembar PO untuk ekspor terpadu (rencana 8f, docs/business/ekspor_excel.md).

Pure builders: rows for the PO sheets, with Excel formulas so the Owner can
change a number and see the totals follow. Every formula also carries the
value it has now. Layout of the Owner's own workbook (sumber_data_pembelian.md),
without the columns the bot has no data for yet (out per lembar, potensi pcs).

PO-type sheets (PO, EF, SF, Riwayat PO) share one layout, so Rekap and Rekap
bulan can sum them with SUMIFS. Ukuran is written short side first
("565x700") so a size written either way round sums as one.
"""
from decimal import Decimal

from core.app.order_receipts import status
from core.app.xlsx import Formula

ORDER_HEADER = ("Bulan", "Tanggal PO", "Supplier", "No. PO", "No. catatan", "Kategori", "Ukuran", "Gramatur",
                "Bahan", "Dipesan (lbr)", "Harga/lbr", "Nilai", "Diterima (lbr)", "Sisa (lbr)", "Status")
ORDER_WIDTHS = (9, 12, 26, 12, 11, 9, 11, 18, 32, 13, 11, 15, 14, 11, 28)
CANCELLED = "Dibatalkan"
CLOSED = "Diterima (lama)"
REKAP_HEADER = ("Kategori", "Ukuran", "Gramatur", "Dipesan (lbr)", "Diterima (lbr)", "Sisa (lbr)", "Nilai")
REKAP_WIDTHS = (9, 11, 18, 13, 14, 11, 16)
DOCUMENT_HEADER = ("Tanggal PO", "Supplier", "No. PO", "No. catatan", "Nilai PO", "DP diminta", "DP 50% hitung",
                   "Selisih DP", "Status")
DOCUMENT_WIDTHS = (12, 26, 12, 11, 15, 14, 14, 13, 16)
MONTH_HEADER = ("Bulan", "Jumlah PO", "EF (lbr)", "SF (lbr)", "Nilai", "DP diminta", "Diterima (lbr)")
MONTH_WIDTHS = (9, 10, 12, 12, 16, 15, 14)
PRICE_HEADER = ("Bahan", "Satuan", "Supplier", "Harga", "Tanggal", "Sumber")
PRICE_WIDTHS = (34, 8, 26, 12, 12, 13)


def size(line):
    return f"{min(line['width'], line['length'])}x{max(line['width'], line['length'])}"


def line_status(line):
    if line["cancelled"]:
        return CANCELLED
    if line["closed"]:
        return CLOSED
    state, note = status(line["quantity"], line["received"])
    if state == "Sebagian":
        note = f"sisa {int(Decimal(line['quantity']) - Decimal(line['received'])):,} lembar".replace(",", ".")
    return state + (f" ({note})" if note else "")


def _rest(line):
    if line["cancelled"] or line["closed"]:
        return 0
    return max(Decimal(line["quantity"]) - Decimal(line["received"]), 0)


def _value(line):
    return None if line["unit_price"] is None else Decimal(line["quantity"]) * Decimal(line["unit_price"])


def order_rows(lines):
    """One row per PO line; Nilai and Sisa are formulas on the row itself."""
    rows = []
    for number, line in enumerate(lines, 2):
        value = _value(line)
        rows.append([
            line["day"].strftime("%Y-%m"), line["day"], line["supplier_name"], line["document_number"],
            line["order_id"].hex[:8], line["category"], size(line), line["grammage"], line["material_name"],
            line["quantity"], line["unit_price"],
            Formula(f'IF(K{number}="","",J{number}*K{number})', "" if value is None else value),
            line["received"],
            Formula(f'IF(OR(O{number}="{CANCELLED}",O{number}="{CLOSED}"),0,MAX(J{number}-M{number},0))',
                    _rest(line)),
            line_status(line),
        ])
    return rows


def _counted(line):
    return not line["cancelled"]


def rekap_rows(lines, sheet="PO"):
    """Per category, size and grammage of the month, summed from the PO sheet; a Total row last."""
    groups = {}
    for line in lines:
        groups.setdefault((line["category"], size(line), line["grammage"]), []).append(line)
    ref = f"'{sheet}'!" if " " in sheet else f"{sheet}!"
    rows = []
    for number, ((category, written, grammage), group) in enumerate(sorted(groups.items()), 2):
        live = [line for line in group if _counted(line)]
        match = f'{ref}$F:$F,A{number},{ref}$G:$G,B{number},{ref}$H:$H,C{number},{ref}$O:$O,"<>{CANCELLED}"'
        rows.append([category, written, grammage,
                     Formula(f"SUMIFS({ref}$J:$J,{match})", sum(Decimal(line["quantity"]) for line in live)),
                     Formula(f"SUMIFS({ref}$M:$M,{match})", sum(Decimal(line["received"]) for line in live)),
                     Formula(f"SUMIFS({ref}$N:$N,{match})", sum(_rest(line) for line in live)),
                     Formula(f"SUMIFS({ref}$L:$L,{match})",
                             sum((_value(line) or 0) for line in live))])
    if rows:
        last = len(rows) + 1
        rows.append(["Total", None, None] + [
            Formula(f"SUM({letter}2:{letter}{last})", sum(row[index].value for row in rows))
            for index, letter in ((3, "D"), (4, "E"), (5, "F"), (6, "G"))])
    return rows


def document_rows(lines, sheet="PO"):
    """One row per PO of the month: value summed from the PO sheet, DP asked for and 50%."""
    orders = {}
    for line in lines:
        orders.setdefault(line["order_id"], []).append(line)
    ref = f"'{sheet}'!" if " " in sheet else f"{sheet}!"
    rows = []
    for number, group in enumerate(orders.values(), 2):
        head = group[0]
        value = sum((_value(line) or 0) for line in group)
        half = (value * Decimal("0.5")).quantize(Decimal(1))
        dp = head["dp_requested"]
        state = CANCELLED if head["cancelled"] else (CLOSED if head["closed"] else None)
        rows.append([head["day"], head["supplier_name"], head["document_number"], head["order_id"].hex[:8],
                     Formula(f"SUMIFS({ref}$L:$L,{ref}$E:$E,D{number})", value), dp,
                     Formula(f"ROUND(E{number}*0.5,0)", half),
                     Formula(f'IF(F{number}="","",F{number}-G{number})', "" if dp is None else dp - half),
                     state])
    return rows


def month_rows(lines, sheet="Riwayat PO"):
    """Per month of every PO: counts and sums from the history sheet (cancelled POs left out)."""
    months = {}
    for line in lines:
        months.setdefault(line["day"].strftime("%Y-%m"), []).append(line)
    ref = f"'{sheet}'!"
    rows = []
    for number, (month, group) in enumerate(sorted(months.items()), 2):
        live = [line for line in group if _counted(line)]
        heads = {}
        for line in live:
            heads.setdefault(line["order_id"], line)
        where = f'{ref}$A:$A,A{number},{ref}$O:$O,"<>{CANCELLED}"'
        rows.append([
            month, len(heads),
            Formula(f'SUMIFS({ref}$J:$J,{where},{ref}$F:$F,"EF")',
                    sum(Decimal(line["quantity"]) for line in live if line["category"] == "EF")),
            Formula(f'SUMIFS({ref}$J:$J,{where},{ref}$F:$F,"SF")',
                    sum(Decimal(line["quantity"]) for line in live if line["category"] == "SF")),
            Formula(f"SUMIFS({ref}$L:$L,{where})", sum((_value(line) or 0) for line in live)),
            sum((head["dp_requested"] or 0) for head in heads.values()) or None,
            Formula(f"SUMIFS({ref}$M:$M,{where})", sum(Decimal(line["received"]) for line in live)),
        ])
    return rows


def price_rows(receipt_prices, order_prices, unit_labels):
    """Last price per material: from delivery notes, and per supplier from POs (newest first)."""
    rows = [[name, unit_labels.get(unit, unit), supplier, price, day, "Surat jalan"]
            for name, unit, price, day, supplier in receipt_prices]
    seen = set()
    for name, supplier, price, day in order_prices:
        key = (" ".join(name.split()).casefold(), " ".join(supplier.split()).casefold())
        if key in seen:
            continue
        seen.add(key)
        rows.append([name, "lembar", supplier, price, day, "PO"])
    return sorted(rows, key=lambda row: (row[0].casefold(), row[5], row[2].casefold()))
