import unittest
from contextlib import contextmanager
from datetime import date
from decimal import Decimal

from core.app import finance_advice
from core.app.admin_brain import ModelChain
from core.app.customer_registration import Actor
from core.app.finance import private_sentence
from core.app.specialist_router import DATA_ADVICE_LEAD, FACTS_LEAD, MONEY_ADVICE_LEAD, SpecialistRouter

TODAY = date(2026, 12, 18)
OWNER = Actor(42, 42, "private", False)
ADMIN = Actor(7, 7, "private", False)


class MoneyTx:
    """Made-up records: Kas Uji and Bank Uji, one bank loan and one supplier debt."""

    def owner(self):
        return (42, True)

    def active_member(self, user_id):
        return ("admin", "Admin Uji") if user_id == 7 else None

    def finance_ready(self):
        return True

    def sales_ready(self):
        return True

    def sales_payments_between(self, start, end):
        paid = {date(2026, 10, 1): 10000000, date(2026, 11, 1): 12000000, date(2026, 12, 1): 4000000}
        return [("transfer", Decimal(paid[start]), 3)] if start in paid else []

    def purchase_total(self, start, end):
        return Decimal(5000000) if start < date(2026, 12, 1) else Decimal(1000000)

    def product_purchases_between(self, start, end):
        return Decimal(0)

    def finance_usaha_totals(self, start, end):
        rows = [("listrik", "OUT", Decimal(500000)), ("gaji", "OUT", Decimal(2000000)),
                ("angsuran pokok", "OUT", Decimal(2777778)), ("bunga pinjaman", "OUT", Decimal(422222))]
        if start == date(2026, 12, 1):
            rows = [("listrik", "OUT", Decimal(900000)), ("lain-lain", "OUT", Decimal(300000))]
        return rows

    def finance_wallets(self):
        return [(1, "Kas Uji", "usaha", Decimal(0), date(2026, 1, 1), None),
                (2, "Bank Uji", "campuran", Decimal(0), date(2026, 1, 1), "transfer")]

    def finance_balances(self):
        return {1: Decimal(2000000), 2: Decimal(8000000)}

    def debts_ready(self):
        return True

    def debts(self):
        return [{"debt_id": 1, "name": "Pinjaman Uji", "kind": "pinjaman", "principal": Decimal(100000000),
                 "installment": Decimal(3200000), "installments": 36, "due_day": 20, "due_date": None,
                 "started_on": date(2026, 11, 1)},
                {"debt_id": 2, "name": "Supplier Uji", "kind": "supplier", "principal": Decimal(5000000),
                 "installment": None, "installments": None, "due_day": None, "due_date": date(2026, 12, 15),
                 "started_on": date(2026, 11, 1)}]

    def debt_entries(self):
        return []

    def sales_summaries(self, customer_id=None, limit=2000):
        base = {"city": "Kota Uji", "direct": False, "ordered": 1, "delivered": 1}
        return [dict(base, number="P-2", customer="Toko Uji", customer_id="c1", order_date=date(2026, 11, 1),
                     tempo_days=30, total=300000, paid=100000)]

    # The Penasihat usaha's own facts (business_advisor).
    def sales_report_lines(self, start, end):
        return []

    def usual_payment_methods(self):
        return {}

    def minimums(self):
        return []

    def usual_suppliers(self):
        return {}


class Model:
    name = "uji"

    def __init__(self, *answers):
        self.answers, self.asked, self.instructions = list(answers), [], []

    def answer(self, instructions, sentence, schema):
        self.asked.append(sentence)
        self.instructions.append(instructions)
        return self.answers.pop(0)


class FactsTests(unittest.TestCase):
    def test_money_facts_come_from_the_records(self):
        text = "\n".join(finance_advice.facts(MoneyTx(), TODAY))
        # Oktober: 10jt in, 5jt bahan, biaya 500rb + 2jt + bunga 422.222 (pokok is not a cost).
        self.assertIn("- Oktober 2026: penjualan masuk Rp10.000.000, bahan Rp5.000.000, produk jadi Rp0, biaya "
                      "usaha Rp2.922.222, laba bersih Rp2.077.778", text)
        self.assertIn("- Desember 2026 (berjalan): penjualan masuk Rp4.000.000", text)
        self.assertIn("Biaya usaha terbesar Desember 2026 (bulan sebelumnya): listrik Rp900.000 (Rp500.000)", text)
        self.assertIn("Saldo semua dompet usaha sekarang: Rp10.000.000 (2 dompet).", text)
        # Out per finished month: 5jt + 2.922.222 + 2.777.778 = 10.7jt; 10jt / 10.7jt = 0.9 month.
        self.assertIn("Rp10.700.000; saldo sekarang setara 0,9 bulan.", text)
        self.assertIn("Utang: jumlah sisa Rp105.000.000.", text)
        self.assertIn("- Pinjaman Uji (pinjaman bank): sisa pokok Rp100.000.000, angsuran Rp3.200.000 tiap tanggal "
                      "20 (berikutnya 20-12-2026), sisa 36 kali", text)
        self.assertIn("- Supplier Uji (supplier): sisa Rp5.000.000, jatuh tempo 15-12-2026 (lewat jatuh tempo)", text)
        self.assertIn("Angsuran pinjaman tiap bulan: Rp3.200.000 = 29% dari rata-rata penjualan masuk", text)
        self.assertIn("Piutang (uang pelanggan yang belum masuk): Rp200.000, lewat jatuh tempo Rp200.000.", text)
        self.assertIn("Uang keluar belum dikategorikan Desember 2026: Rp300.000", text)

    def test_a_month_already_ended_has_no_running_month(self):
        text = "\n".join(finance_advice.facts(MoneyTx(), TODAY, date(2026, 11, 1)))
        self.assertIn("- September 2026:", text)
        self.assertIn("- November 2026: penjualan masuk Rp12.000.000", text)
        self.assertNotIn("(berjalan)", text)

    def test_which_questions_are_about_money(self):
        for sentence in ("laba bulan ini kenapa turun?", "aman tidak bayar angsuran bulan depan?",
                         "biaya apa yang bisa dihemat?"):
            self.assertTrue(finance_advice.needs_money(sentence), sentence)
        self.assertFalse(finance_advice.needs_money("produk mana yang paling laku?"))

    def test_nothing_before_the_finance_part_is_installed(self):
        class Before(MoneyTx):
            def finance_ready(self):
                return False

        self.assertEqual(finance_advice.facts(Before(), TODAY), [])


class RouterMoneyTests(unittest.TestCase):
    def router(self, claude, local):
        @contextmanager
        def transactions():
            yield MoneyTx()

        return SpecialistRouter(transactions, ModelChain(claude, local, keep_local=private_sentence),
                                today=lambda: TODAY, clock=lambda: 0.0)

    def test_the_owners_money_question_is_answered_from_the_money_facts_by_the_local_ai(self):
        local = Model({"bagian": "saran", "perintah": [], "pilihan": []}, {"saran": "Simpan dulu untuk angsuran."})
        claude = Model()
        outcome = self.router(claude, local).think(OWNER, "aman tidak bayar angsuran bulan depan?")
        self.assertEqual(claude.asked, [])  # money talk: never to Claude
        self.assertIn("Saldo semua dompet usaha sekarang: Rp10.000.000", local.instructions[1])
        self.assertIn("hanya SARAN", local.instructions[1])
        text = outcome.replies[0].text
        self.assertTrue(text.startswith(MONEY_ADVICE_LEAD + "Simpan dulu untuk angsuran." + FACTS_LEAD))
        self.assertIn("Angsuran pinjaman tiap bulan: Rp3.200.000", text)

    def test_an_admin_never_gets_the_money_facts(self):
        local = Model({"bagian": "saran", "perintah": [], "pilihan": []}, {"saran": "Tagih Toko Uji."})
        outcome = self.router(Model(), local).think(ADMIN, "bagaimana dengan utang pelanggan, laba aman?")
        self.assertNotIn("Saldo semua dompet", local.instructions[1])
        self.assertNotIn("Pinjaman Uji", outcome.replies[0].text)
        self.assertTrue(outcome.replies[0].text.startswith(DATA_ADVICE_LEAD))


if __name__ == "__main__":
    unittest.main()
