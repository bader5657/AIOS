import unittest
from datetime import date, timedelta
from decimal import Decimal
from unittest import mock

from core.app import balance_sheet

TODAY = date(2026, 12, 20)


class FakeTx:
    """Made-up records: two wallets, one late order, stock with and without a price."""

    def __init__(self, ready=True, debts=True):
        self.ready = ready
        self.with_debts = debts

    def debts_ready(self):
        return self.with_debts

    def debts(self):
        return [{"debt_id": 1, "name": "Supplier Uji", "kind": "supplier", "principal": Decimal(500000),
                 "installment": None, "installments": None, "due_day": None, "due_date": TODAY, "started_on": TODAY},
                {"debt_id": 2, "name": "Pinjaman Uji", "kind": "pinjaman", "principal": Decimal(1000000),
                 "installment": Decimal(110000), "installments": 10, "due_day": 5, "due_date": None,
                 "started_on": TODAY},
                {"debt_id": 3, "name": "Supplier Lunas", "kind": "supplier", "principal": Decimal(1000),
                 "installment": None, "installments": None, "due_day": None, "due_date": None, "started_on": TODAY}]

    def debt_entries(self):
        return [{"debt_id": 1, "kind": "bayar", "entry_date": TODAY, "amount": Decimal(200000),
                 "principal_part": Decimal(200000), "interest_part": Decimal(0), "regular": False, "due_date": None},
                {"debt_id": 2, "kind": "bayar", "entry_date": TODAY, "amount": Decimal(110000),
                 "principal_part": Decimal(100000), "interest_part": Decimal(10000), "regular": True,
                 "due_date": None},
                {"debt_id": 3, "kind": "bayar", "entry_date": TODAY, "amount": Decimal(1000),
                 "principal_part": Decimal(1000), "interest_part": Decimal(0), "regular": False, "due_date": None}]

    def finance_ready(self):
        return self.ready

    def finance_wallets(self):
        return [(1, "Kas Uji", "usaha", Decimal(100000), TODAY, None),
                (2, "Bank Uji", "campuran", Decimal(0), TODAY, "transfer")]

    def finance_balances(self):
        return {1: Decimal(150000), 2: Decimal(2000000)}

    def sales_ready(self):
        return self.ready

    def sales_summaries(self, limit=None):
        return [{"order_date": TODAY - timedelta(days=40), "tempo_days": 30, "total": 500000, "paid": 200000},
                {"order_date": TODAY, "tempo_days": 30, "total": 100000, "paid": 100000}]

    def stock(self):
        return [("Bahan Uji A", Decimal(10), "sheet"), ("Bahan Uji B", Decimal(5), "kg"),
                ("Bahan Uji C", Decimal(0), "kg")]

    def product_stock_ready(self):
        return self.ready

    def product_stock(self):
        return [("p1", "Produk Uji A", "10x10", 4, None), ("p2", "Produk Uji B", None, 3, None),
                ("p3", "Produk Uji C", None, 0, None)]


def lookup(name, unit):
    return {"Bahan Uji A": (Decimal(2500), "PO 01-12-2026")}.get(name)


class BalanceSheetTests(unittest.TestCase):
    def build(self, tx):
        with mock.patch.object(balance_sheet.product_module.Products, "_lookup", return_value=lookup), \
                mock.patch.object(balance_sheet.product_module, "piece_costs", return_value={"p1": Decimal(1250)}):
            return balance_sheet.build(tx, TODAY)

    def test_assets_from_the_records_and_nothing_guessed(self):
        sheet = self.build(FakeTx())
        self.assertEqual(sheet.cash, Decimal(2150000))  # every wallet, the bank account too (Owner 2026-12-20)
        self.assertEqual((sheet.receivable, sheet.receivable_late), (Decimal(300000), Decimal(300000)))
        self.assertEqual(sheet.materials, Decimal(25000))  # 10 x 2.500; B has no price, C is empty
        self.assertEqual(sheet.materials_unpriced, ["Bahan Uji B"])
        self.assertEqual(sheet.goods, Decimal(5000))  # 4 x 1.250; B has no complete HPP
        self.assertEqual(sheet.goods_unpriced, ["Produk Uji B"])
        self.assertEqual(sheet.assets, Decimal(2480000))
        # Utang (K6): what is left of each open debt; a settled one is left out.
        self.assertEqual(sheet.debt_rows, [("Supplier Uji", "supplier", Decimal(300000)),
                                           ("Pinjaman Uji", "pinjaman bank", Decimal(900000))])
        self.assertEqual(sheet.debts, Decimal(1200000))
        self.assertEqual(sheet.equity, Decimal(1280000))

    def test_without_the_debt_tables_nothing_is_counted_and_it_is_named(self):
        sheet = self.build(FakeTx(debts=False))
        self.assertEqual((sheet.debts, sheet.parts_missing), (Decimal(0), ["utang"]))
        self.assertIn("- Utang belum dipasang di server (tidak dihitung)", balance_sheet.text(sheet))

    def test_the_message_names_every_part(self):
        message = balance_sheet.text(self.build(FakeTx()))
        for part in ("⚖️ Neraca usaha per 20-12-2026", "Dompet Kas Uji: Rp150.000", "Dompet Bank Uji: Rp2.000.000",
                     "Piutang pelanggan: Rp300.000 (lewat jatuh tempo Rp300.000)",
                     "Stok bahan (harga terakhir): Rp25.000", "Stok barang jadi (HPP perkiraan): Rp5.000",
                     "Jumlah harta: Rp2.480.000", "- Supplier Uji (supplier): Rp300.000",
                     "- Pinjaman Uji (pinjaman bank): Rp900.000", "Jumlah utang: Rp1.200.000",
                     "MODAL (harta - utang): Rp1.280.000", "Saldo dompet termasuk rekening bank",
                     "1 bahan belum ada harganya, tidak dihitung: Bahan Uji B.",
                     "1 produk belum lengkap HPP-nya, tidak dihitung: Produk Uji B."):
            self.assertIn(part, message)

    def test_parts_not_installed_are_named(self):
        sheet = self.build(FakeTx(ready=False))
        self.assertEqual(sheet.parts_missing, ["dompet", "piutang", "stok barang jadi"])
        self.assertIn("Belum dipasang di server: dompet, piutang, stok barang jadi.", balance_sheet.text(sheet))


class WebBalanceSheetTests(unittest.TestCase):
    def test_the_web_table_has_every_part_and_real_numbers_for_excel(self):
        from contextlib import contextmanager
        from core.app.web_data import WebData

        @contextmanager
        def transactions():
            yield FakeTx()

        with mock.patch.object(balance_sheet.product_module.Products, "_lookup", return_value=lookup), \
                mock.patch.object(balance_sheet.product_module, "piece_costs", return_value={"p1": Decimal(1250)}):
            table = WebData(transactions, today=lambda: TODAY).balance_sheet()
        self.assertEqual(table.columns, ("Bagian", "Pos", "Jumlah"))
        self.assertIn(("Harta", "Jumlah harta", "Rp2.480.000"), table.rows)
        self.assertIn(("Utang", "Pinjaman Uji (pinjaman bank)", "Rp900.000"), table.rows)
        self.assertIn(("Utang", "Jumlah utang", "Rp1.200.000"), table.rows)
        self.assertIn(("Modal", "Modal (harta - utang)", "Rp1.280.000"), table.rows)
        self.assertIn("rekening bank", table.note)
        self.assertIn(("Harta", "Dompet Bank Uji", Decimal(2000000)), table.sheet[1])
        self.assertIn("1 bahan belum ada harganya", table.note)
        self.assertIn("lewat jatuh tempo", table.note)


if __name__ == "__main__":
    unittest.main()
