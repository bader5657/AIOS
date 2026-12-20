"""Penasihat usaha dengan angka dari catatan (rencana R1e-2, docs/business/orkestrator.md).

Owner 2026-12-19 approved R1e: a question asking advice about the business's own data ("produk mana yang
paling laku?", "siapa yang telat bayar?") is answered from facts this module computes from the records.
The facts carry money, so only the local AI on this server reads them (Owner decision 4 of R1b and K5 in
keuangan.md: numbers are computed by AIOS code; the local AI only explains). The facts are also shown
under the answer, so every number the Owner sees comes from the records. Nothing is changed or stored.

Ingatan (docs/business/ingatan.md, M3): the usual supplier and the usual way to pay are part of the facts.
"""
import re

from core.app.goods_receipt_form import quantity_text, rupiah

MONTHS = ("Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober",
          "November", "Desember")
SALES_MONTHS = 3
TOP = 5
MAX_FACTS = 2500
# Words that make an advice question about this business's own records.
DATA_WORDS = re.compile(
    r"\b(?:laku|laris|terlaris|telat|terlambat|nunggak|menunggak|utang|hutang|piutang|tagih\w*|stok|bahan|"
    r"penjualan|jualan|omzet|omset|pelanggan|langganan|customer|supplier|pemasok|produk|barang|beli|belanja|"
    r"bayar\w*|untung|ramai|sepi|naik|turun)\b", re.IGNORECASE)

INSTRUCTIONS = (
    "Kamu penasihat untuk pemilik usaha kecil (pabrik dan toko kardus) di Indonesia. Di bawah ini DATA dari "
    "catatan usaha ini, dihitung oleh program. Jawab pertanyaan pemilik dengan bahasa Indonesia sederhana, "
    "singkat (paling banyak 6 kalimat atau 5 butir), praktis, dan jujur bila ada risiko. Pakai hanya DATA di "
    "bawah; jangan mengarang angka, nama, atau data lain. Bila DATA tidak cukup untuk menjawab, katakan itu "
    "dan sarankan perintah yang bisa diketik (mis. laporan penjualan, piutang, stok). Hanya urusan usaha. "
    "Jawab hanya JSON: {\"saran\": \"...\"}\n\nDATA:\n")


def needs_data(sentence):
    """True when an advice question is about this business's own records."""
    return type(sentence) is str and DATA_WORDS.search(sentence) is not None


def _month_start(day, back=0):
    month = day.year * 12 + day.month - 1 - back
    return day.replace(year=month // 12, month=month % 12 + 1, day=1)


def _pieces(count):
    return f"{int(count):,}".replace(",", ".") + " pcs"


def facts(tx, today):
    """Lines of facts from the records, newest data first; [] when there is nothing to tell."""
    lines = []
    if tx.sales_ready():
        lines += _sales(tx, today)
        lines += _debts(tx, today)
    lines += _stock(tx)
    text, kept = 0, []
    for line in lines:
        text += len(line) + 1
        if text > MAX_FACTS:
            break
        kept.append(line)
    return kept


def _sales(tx, today):
    first, end = _month_start(today, SALES_MONTHS - 1), _month_start(today, -1)
    found = tx.sales_report_lines(first, end)
    if not found:
        return ["Penjualan 3 bulan terakhir: belum ada pesanan."]
    lines = ["Penjualan per bulan (nilai pesanan menurut tanggal pesanan):"]
    for back in range(SALES_MONTHS - 1, -1, -1):
        start, stop = _month_start(today, back), _month_start(today, back - 1)
        month = [line for line in found if start <= line["order_date"] < stop]
        note = " (berjalan)" if back == 0 else ""
        lines.append(f"- {MONTHS[start.month - 1]} {start.year}{note}: {rupiah(sum(l['amount'] for l in month))}, "
                     f"{_pieces(sum(l['pieces'] for l in month))}")
    sold = {}
    for line in found:
        sold[line["product"]] = sold.get(line["product"], 0) + line["pieces"]
    best = sorted(sold.items(), key=lambda item: (-item[1], item[0]))
    lines.append(f"Produk terlaris sejak {first.strftime('%d-%m-%Y')}: "
                 + "; ".join(f"{name} {_pieces(count)}" for name, count in best[:TOP]))
    if len(best) > TOP:
        lines.append("Paling sedikit dipesan: " + "; ".join(f"{name} {_pieces(count)}"
                                                         for name, count in best[-3:]))
    return lines


def _debts(tx, today):
    orders = [row for row in tx.sales_summaries(limit=None) if row["total"] > row["paid"]]
    if not orders:
        return ["Piutang: tidak ada."]
    usual = tx.usual_payment_methods()
    people = {}
    for row in orders:
        left = row["total"] - row["paid"]
        late = (today - row["order_date"]).days - row["tempo_days"] if row["tempo_days"] else 0
        name = f"{row['customer']} ({row['city']})"
        total, late_left, days, orders_count, customer = people.get(name, (0, 0, 0, 0, row["customer_id"]))
        people[name] = (total + left, late_left + (left if late > 0 else 0), max(days, late), orders_count + 1,
                        customer)
    whole = sum(item[0] for item in people.values())
    late_whole = sum(item[1] for item in people.values())
    lines = [f"Piutang: {rupiah(whole)} dari {len(orders)} pesanan; lewat jatuh tempo {rupiah(late_whole)}."]
    worst = sorted(people.items(), key=lambda item: (-item[1][1], -item[1][0], item[0]))[:TOP]
    lines.append("Pelanggan dengan sisa tagihan terbesar:")
    for name, (total, late_left, days, count, customer) in worst:
        late = f", lewat jatuh tempo {days} hari ({rupiah(late_left)})" if late_left else ", belum jatuh tempo"
        way = f", biasanya bayar {usual[customer]}" if customer in usual else ""
        lines.append(f"- {name}: sisa {rupiah(total)}, {count} pesanan{late}{way}")
    return lines


def _stock(tx):
    low = [row for row in tx.minimums() if row[3] <= row[4]]
    if not low:
        return ["Stok bahan: tidak ada yang di bawah batas minimum."]
    usual = tx.usual_suppliers()
    lines = ["Stok bahan di bawah batas minimum:"]
    for material, name, unit, stock, minimum in low[:10]:
        where = f", biasanya dari {usual[material]}" if material in usual else ""
        lines.append(f"- {name}: {quantity_text(stock, unit)} (batas {quantity_text(minimum, unit)}){where}")
    return lines

