import unittest
from contextlib import contextmanager
from datetime import date
from decimal import Decimal

from core.app import business_advisor
from core.app.admin_brain import ModelChain
from core.app.customer_registration import Actor
from core.app.finance import private_sentence
from core.app.specialist_router import ADVICE_INSTRUCTIONS, DATA_ADVICE_LEAD, FACTS_LEAD, SpecialistRouter

TODAY = date(2026, 12, 18)
OWNER = Actor(42, 42, "private", False)


class FakeTx:
    def owner(self):
        return (42, True)

    def active_member(self, user_id):
        return None

    def sales_ready(self):
        return True

    def sales_report_lines(self, start, end):
        lines = [{"order_date": date(2026, 12, 1), "product": "Produk Uji A", "pieces": 120, "amount": 300000},
                 {"order_date": date(2026, 11, 5), "product": "Produk Uji B", "pieces": 40, "amount": 100000},
                 {"order_date": date(2026, 10, 9), "product": "Produk Uji A", "pieces": 10, "amount": 25000}]
        return [line for line in lines if start <= line["order_date"] < end]

    def sales_summaries(self, customer_id=None, limit=2000):
        base = {"city": "Kota Uji", "direct": False, "ordered": 1, "delivered": 1}
        return [dict(base, number="P-2", customer="Toko Uji", customer_id="c1", order_date=date(2026, 11, 1),
                     tempo_days=30, total=300000, paid=100000),
                dict(base, number="P-1", customer="Toko Dua", customer_id="c2", order_date=date(2026, 12, 10),
                     tempo_days=30, total=50000, paid=0)]

    def usual_payment_methods(self):
        return {"c1": "transfer"}

    def minimums(self):
        return [("m1", "Bahan Uji", "kg", Decimal("5"), Decimal("20")),
                ("m2", "Bahan Cukup", "kg", Decimal("50"), Decimal("20"))]

    def usual_suppliers(self):
        return {"m1": "Supplier Uji"}


class Model:
    name = "uji"

    def __init__(self, *answers):
        self.answers, self.asked, self.instructions = list(answers), [], []

    def answer(self, instructions, sentence, schema):
        self.asked.append(sentence)
        self.instructions.append(instructions)
        return self.answers.pop(0)


class FactsTests(unittest.TestCase):
    def test_facts_come_from_the_records(self):
        text = "\n".join(business_advisor.facts(FakeTx(), TODAY))
        self.assertIn("- Oktober 2026: Rp25.000, 10 pcs", text)
        self.assertIn("- Desember 2026 (berjalan): Rp300.000, 120 pcs", text)
        self.assertIn("Produk terlaris sejak 01-10-2026: Produk Uji A 130 pcs; Produk Uji B 40 pcs", text)
        self.assertIn("Piutang: Rp250.000 dari 2 pesanan; lewat jatuh tempo Rp200.000.", text)
        self.assertIn("- Toko Uji (Kota Uji): sisa Rp200.000, 1 pesanan, lewat jatuh tempo 17 hari (Rp200.000), "
                      "biasanya bayar transfer", text)
        self.assertIn("- Toko Dua (Kota Uji): sisa Rp50.000, 1 pesanan, belum jatuh tempo", text)
        self.assertIn("- Bahan Uji: 5 kg (batas 20 kg), biasanya dari Supplier Uji", text)
        self.assertNotIn("Bahan Cukup", text)

    def test_which_questions_need_the_records(self):
        for sentence in ("produk mana yang paling laku?", "siapa yang telat bayar?", "stok apa yang perlu dibeli?"):
            self.assertTrue(business_advisor.needs_data(sentence), sentence)
        self.assertFalse(business_advisor.needs_data("bagaimana cara promosi di media sosial?"))


class RouterAdviceTests(unittest.TestCase):
    def router(self, claude, local, tx=None):
        @contextmanager
        def transactions():
            yield tx or FakeTx()

        return SpecialistRouter(transactions, ModelChain(claude, local, keep_local=private_sentence),
                                today=lambda: TODAY, clock=lambda: 0.0)

    def test_numbers_are_read_by_the_local_ai_only_and_shown_from_the_records(self):
        claude = Model({"bagian": "saran", "perintah": [], "pilihan": []})
        local = Model({"saran": "Fokus tagih Toko Uji dulu."})
        outcome = self.router(claude, local).think(OWNER, "pelanggan mana yang perlu ditagih dulu?")
        self.assertEqual(len(claude.asked), 1)  # only the sentence, to choose the part; never the facts
        self.assertNotIn("Rp", "".join(claude.instructions))
        self.assertIn("DATA:\n", local.instructions[0])
        self.assertIn("Toko Uji (Kota Uji): sisa Rp200.000", local.instructions[0])
        text = outcome.replies[0].text
        self.assertTrue(text.startswith(DATA_ADVICE_LEAD + "Fokus tagih Toko Uji dulu." + FACTS_LEAD))
        self.assertIn("Piutang: Rp250.000", text)

    def test_without_the_records_the_advice_is_as_before(self):
        class Broken(FakeTx):
            def sales_ready(self):
                raise RuntimeError("down")

        claude = Model({"bagian": "saran", "perintah": [], "pilihan": []}, {"saran": "Saran umum."})
        local = Model()
        outcome = self.router(claude, local, Broken()).think(OWNER, "pelanggan mana yang perlu ditagih dulu?")
        self.assertTrue(claude.instructions[1].endswith(ADVICE_INSTRUCTIONS))
        self.assertNotIn(FACTS_LEAD, outcome.replies[0].text)
        self.assertEqual(local.asked, [])


if __name__ == "__main__":
    unittest.main()
