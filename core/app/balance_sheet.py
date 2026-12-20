"""Neraca (rencana K2, docs/business/keuangan.md): what the business owns today, an estimate.

Owner decisions: K2 approved 2026-12-11 (laba rugi, arus kas, neraca, rekap pagi); 2026-12-20 "BCA saya
buat bisnis", so every wallet counts as business money. Numbers are worked out here by code from the
records, never by an AI, and only the Owner sees them.

- Harta: wallet balances, piutang, stok bahan at its last price (surat jalan or PO, as HPP uses), stok
  barang jadi at its estimated HPP per piece (No 9). A stock line without a price is counted apart and
  left out of the total, never guessed.
- Utang (rencana K6, 0037): what is left of each supplier debt and bank loan (sisa pokok); before 0037 is
  installed it is named and not counted.
- Modal = harta - utang.
"""
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from core.app import debts as debt_module
from core.app import products as product_module
from core.app.goods_receipt_form import rupiah
from core.app.sales_report import receivables_total


@dataclass
class BalanceSheet:
    day: date
    wallets: list = field(default_factory=list)  # (name, balance)
    receivable: Decimal = Decimal(0)
    receivable_late: Decimal = Decimal(0)
    materials: Decimal = Decimal(0)
    materials_unpriced: list = field(default_factory=list)
    goods: Decimal = Decimal(0)
    goods_unpriced: list = field(default_factory=list)
    debt_rows: list = field(default_factory=list)  # (name, kind label, remaining) of open debts
    parts_missing: list = field(default_factory=list)  # parts whose tables are not installed

    @property
    def cash(self):
        return sum((balance for _, balance in self.wallets), Decimal(0))

    @property
    def assets(self):
        return self.cash + self.receivable + self.materials + self.goods

    @property
    def debts(self):
        return sum((amount for _, _, amount in self.debt_rows), Decimal(0))

    @property
    def equity(self):
        return self.assets - self.debts


def build(tx, today):
    """The balance sheet of today from the records."""
    sheet = BalanceSheet(today)
    if tx.finance_ready():
        balances = tx.finance_balances()
        sheet.wallets = [(name, Decimal(balances.get(wallet_id, opening)))
                         for wallet_id, name, _, opening, *_ in tx.finance_wallets()]
        if tx.debts_ready():
            sheet.debt_rows = [(state.name, "pinjaman bank" if state.loan else "supplier", state.remaining)
                               for state in debt_module.states(tx.debts(), tx.debt_entries()) if not state.settled]
        else:
            sheet.parts_missing.append("utang")
    else:
        sheet.parts_missing.append("dompet")
    if tx.sales_ready():
        sheet.receivable, sheet.receivable_late = receivables_total(tx.sales_summaries(limit=None), today)
    else:
        sheet.parts_missing.append("piutang")
    lookup = product_module.Products._lookup(tx)
    for name, quantity, unit in tx.stock():
        if Decimal(quantity) <= 0:
            continue
        found = lookup(name, unit)
        if found is None:
            sheet.materials_unpriced.append(name)
            continue
        sheet.materials += (Decimal(quantity) * Decimal(found[0])).quantize(Decimal(1))
    if tx.product_stock_ready():
        costs = product_module.piece_costs(tx)
        for product_id, name, _, stock, _ in tx.product_stock():
            if not stock or Decimal(stock) <= 0:
                continue
            if product_id not in costs:
                sheet.goods_unpriced.append(name)
                continue
            sheet.goods += (Decimal(stock) * Decimal(costs[product_id])).quantize(Decimal(1))
    else:
        sheet.parts_missing.append("stok barang jadi")
    return sheet


def _names(names, limit=5):
    shown = ", ".join(names[:limit])
    return shown + (f", dan {len(names) - limit} lainnya" if len(names) > limit else "")


def text(sheet):
    """The balance sheet as a message for the Owner."""
    lines = [f"⚖️ Neraca usaha per {sheet.day:%d-%m-%Y} (perkiraan, dihitung dari catatan AIOS)", "",
             "HARTA"]
    for name, balance in sheet.wallets:
        lines.append(f"- Dompet {name}: {rupiah(balance)}")
    if not sheet.wallets:
        lines.append("- Dompet: belum ada")
    lines.append(f"- Piutang pelanggan: {rupiah(sheet.receivable)}"
                 + (f" (lewat jatuh tempo {rupiah(sheet.receivable_late)})" if sheet.receivable_late else ""))
    lines.append(f"- Stok bahan (harga terakhir): {rupiah(sheet.materials)}")
    lines.append(f"- Stok barang jadi (HPP perkiraan): {rupiah(sheet.goods)}")
    lines.append(f"Jumlah harta: {rupiah(sheet.assets)}")
    lines += ["", "UTANG"]
    lines += [f"- {name} ({kind}): {rupiah(amount)}" for name, kind, amount in sheet.debt_rows]
    if not sheet.debt_rows:
        lines.append("- Belum ada utang yang dicatat (ketik utang untuk caranya)"
                     if "utang" not in sheet.parts_missing else "- Utang belum dipasang di server (tidak dihitung)")
    lines += [f"Jumlah utang: {rupiah(sheet.debts)}", "",
              f"MODAL (harta - utang): {rupiah(sheet.equity)}"]
    notes = []
    if sheet.materials_unpriced:
        notes.append(f"{len(sheet.materials_unpriced)} bahan belum ada harganya, tidak dihitung: "
                     f"{_names(sheet.materials_unpriced)}.")
    if sheet.goods_unpriced:
        notes.append(f"{len(sheet.goods_unpriced)} produk belum lengkap HPP-nya, tidak dihitung: "
                     f"{_names(sheet.goods_unpriced)}.")
    if sheet.parts_missing:
        notes.append("Belum dipasang di server: " + ", ".join(sheet.parts_missing) + ".")
    if notes:
        lines += ["", "Catatan:"] + [f"- {note}" for note in notes]
    lines += ["", "Saldo dompet termasuk rekening bank (keputusan Owner 2026-12-20: rekening bank untuk usaha). "
              "Angka ini tidak "
              "mengubah data apa pun."]
    return "\n".join(lines)
