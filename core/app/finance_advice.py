"""Penasihat keuangan (rencana K5, docs/business/keuangan.md "K5").

Owner 2026-12-20: "Untuk k5 yang di atas setuju, sekalian buat juga melaporkan saran setiap bulan, ingat hanya
saran". Same rule as the Penasihat usaha (R1e-2, business_advisor.py): every number is computed here from the
records; only the local AI on this server reads them and turns them into advice. Nothing is changed or stored
here. Owner only (money and debts).

`facts(tx, today, month)` gives the lines for one month (the running month for a question, the month just
ended for the monthly report, saran bulanan in monthly_advice.py).
"""
from datetime import date
from decimal import Decimal
import re

from core.app import debts
from core.app.finance import MONTHS, Wallet, profit_numbers
from core.app.goods_receipt_form import rupiah

MONTHS_SHOWN = 3
TOP = 5
MAX_FACTS = 2500
# Words that make an advice question about the business's money.
MONEY_WORDS = re.compile(
    r"\b(?:laba|rugi|untung|keuntungan|uang|kas|saldo|dompet|biaya|ongkos|pengeluaran|pemasukan|pendapatan|"
    r"angsuran|cicilan|bunga|pinjaman|kredit|utang|hutang|modal|arus|neraca|keuangan|hemat|boros|margin|"
    r"duit|gaji|listrik|bank)\b", re.IGNORECASE)

INSTRUCTIONS = (
    "Kamu penasihat keuangan untuk pemilik usaha kecil (pabrik dan toko kardus) di Indonesia. Di bawah ini DATA "
    "keuangan usaha ini, dihitung oleh program dari catatan. Jawab pertanyaan pemilik dengan bahasa Indonesia "
    "sederhana, singkat (paling banyak 6 kalimat atau 5 butir), praktis, dan jujur bila ada risiko (mis. saldo "
    "tidak cukup untuk angsuran, biaya naik, laba turun). Ini hanya SARAN: jangan menyuruh seolah keputusan "
    "sudah diambil, dan jangan menjanjikan hasil. Pakai hanya DATA di bawah; jangan mengarang angka, nama, "
    "atau data lain. Bila DATA tidak cukup, katakan itu dan sarankan perintah yang bisa diketik (mis. laba rugi, "
    "arus kas, neraca, utang). Hanya urusan usaha. Jawab hanya JSON: {\"saran\": \"...\"}\n\nDATA:\n")


def needs_money(sentence):
    """True when an advice question is about the business's money."""
    return type(sentence) is str and MONEY_WORDS.search(sentence) is not None


def month_start(day, back=0):
    month = day.year * 12 + day.month - 1 - back
    return date(month // 12, month % 12 + 1, 1)


def month_name(start):
    return f"{MONTHS[start.month - 1]} {start.year}"


def ready(tx):
    return tx.finance_ready()


def facts(tx, today, month=None):
    """Lines of money facts for the month starting `month` (default: the running month), with the two months
    before it; [] when the finance part is not on the server."""
    if not ready(tx):
        return []
    month = month or month_start(today)
    lines = ["Keuangan usaha (perkiraan dari catatan; bulan berjalan belum lengkap):",
             "Laba rugi per bulan:"]
    outflows, sales_seen, numbers = [], [], {}
    for back in range(MONTHS_SHOWN - 1, -1, -1):
        start = month_start(month, back)
        stop = month_start(month, back - 1)
        found = profit_numbers(tx, start, stop)
        numbers[start] = found
        note = " (berjalan)" if start <= today < stop else ""
        lines.append(f"- {month_name(start)}{note}: penjualan masuk {rupiah(found['sales'])}, bahan "
                     f"{rupiah(found['receipts'])}, produk jadi {rupiah(found['products'])}, biaya usaha "
                     f"{rupiah(found['expense_total'])}, laba bersih {rupiah(found['net'])}")
        if not note:
            outflows.append(found["receipts"] + found["products"] + found["expense_total"] + found["principal"])
            sales_seen.append(found["sales"])
    lines += _costs(numbers, month)
    lines += _cash(tx, outflows)
    lines += _debts(tx, today, sales_seen)
    lines += _bills(tx, today)
    this = numbers[month]
    if this["uncategorized"]:
        lines.append(f"Uang keluar belum dikategorikan {month_name(month)}: {rupiah(this['uncategorized'])} "
                     "(tidak masuk biaya; angka biaya bisa kurang lengkap).")
    kept, size = [], 0
    for line in lines:
        size += len(line) + 1
        if size > MAX_FACTS:
            break
        kept.append(line)
    return kept


def _costs(numbers, month):
    this = dict(numbers[month]["expenses"])
    if not this:
        return [f"Biaya usaha {month_name(month)}: belum ada yang dicatat."]
    before = dict(numbers[month_start(month, 1)]["expenses"])
    shown = sorted(this.items(), key=lambda item: (-item[1], item[0]))[:TOP]
    return [f"Biaya usaha terbesar {month_name(month)} (bulan sebelumnya): " + "; ".join(
        f"{name} {rupiah(total)} ({rupiah(before.get(name, 0))})" for name, total in shown)]


def _cash(tx, outflows):
    wallets = [Wallet(*row) for row in tx.finance_wallets()]
    if not wallets:
        return ["Dompet: belum ada."]
    balances = tx.finance_balances()
    total = sum((Decimal(balances.get(wallet.wallet_id, wallet.opening)) for wallet in wallets), Decimal(0))
    lines = [f"Saldo semua dompet usaha sekarang: {rupiah(total)} ({len(wallets)} dompet)."]
    if outflows and sum(outflows):
        average = sum(outflows) / len(outflows)
        lines.append(f"Rata-rata uang keluar usaha per bulan (bahan, produk jadi, biaya, pokok pinjaman; "
                     f"{len(outflows)} bulan selesai): {rupiah(average)}; saldo sekarang setara "
                     f"{str((total / average).quantize(Decimal('0.1'))).replace('.', ',')} bulan.")
    return lines


def _debts(tx, today, sales_seen):
    if not tx.debts_ready():
        return []
    found = [state for state in debts.states(tx.debts(), tx.debt_entries()) if not state.settled]
    if not found:
        return ["Utang: tidak ada."]
    lines = [f"Utang: jumlah sisa {rupiah(sum((max(s.remaining, 0) for s in found), Decimal(0)))}."]
    monthly = Decimal(0)
    for state in sorted(found, key=lambda s: -s.remaining)[:TOP]:
        if state.loan:
            monthly += state.debt["installment"]
            due = debts.due_in_month(state, today)
            paid = " (bulan ini sudah dibayar)" if debts.paid_this_month(state, today) else ""
            lines.append(f"- {state.name} (pinjaman bank): sisa pokok {rupiah(state.remaining)}, angsuran "
                         f"{rupiah(state.debt['installment'])} tiap tanggal {state.debt['due_day']}"
                         f"{' (berikutnya ' + due.strftime('%d-%m-%Y') + ')' if due and not paid else ''}{paid}, "
                         f"sisa {state.left} kali, bunga sudah dibayar {rupiah(state.interest)}")
        else:
            when = state.due_date.strftime("%d-%m-%Y") if state.due_date else "tanpa jatuh tempo"
            late = " (lewat jatuh tempo)" if state.due_date and state.due_date < today else ""
            lines.append(f"- {state.name} (supplier): sisa {rupiah(state.remaining)}, jatuh tempo {when}{late}")
    if monthly:
        line = f"Angsuran pinjaman tiap bulan: {rupiah(monthly)}"
        if sales_seen and sum(sales_seen):
            share = monthly * 100 / (sum(sales_seen) / len(sales_seen))
            line += f" = {share.quantize(Decimal('1'))}% dari rata-rata penjualan masuk per bulan"
        lines.append(line + ".")
    return lines


def _bills(tx, today):
    if not tx.sales_ready():
        return []
    orders = [row for row in tx.sales_summaries(limit=None) if row["total"] > row["paid"]]
    if not orders:
        return ["Piutang: tidak ada."]
    whole = sum((row["total"] - row["paid"] for row in orders), Decimal(0))
    late = sum((row["total"] - row["paid"] for row in orders
                if row["tempo_days"] and (today - row["order_date"]).days > row["tempo_days"]), Decimal(0))
    return [f"Piutang (uang pelanggan yang belum masuk): {rupiah(whole)}, lewat jatuh tempo {rupiah(late)}."]
