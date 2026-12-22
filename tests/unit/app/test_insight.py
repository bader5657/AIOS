"""Analisa usaha (rencana L1): patterns computed by code; made-up data only."""
import unittest
from datetime import date

from core.app import insight

TODAY = date(2026, 12, 22)


def po(order, day, material, quantity, price=None, supplier="Pabrik Uji", cancelled=False):
    return {"order_id": order, "day": day, "supplier_name": supplier, "material_name": material,
            "quantity": quantity, "unit_price": price, "cancelled": cancelled}


def sale(number, day, customer_id, product_id=1, pieces=10, amount=100000):
    return {"number": number, "order_date": day, "customer_id": customer_id, "customer": f"Toko Uji {customer_id}",
            "city": "Kota Uji", "product_id": product_id, "product": f"Produk Uji {product_id}",
            "pieces": pieces, "amount": amount}


LINES = [po(1, date(2026, 3, 2), "Bahan Uji A", 1000, 200), po(1, date(2026, 3, 2), "Bahan Uji B", 500),
         po(2, date(2026, 9, 5), "Bahan Uji A", 300, 220), po(3, date(2026, 10, 1), "bahan uji a", 600, 230),
         po(4, date(2026, 11, 3), "Bahan Uji B", 900, None, supplier="Pabrik Contoh"),
         po(5, date(2026, 11, 4), "Bahan Uji A", 9999, 999, cancelled=True)]


class InsightTest(unittest.TestCase):
    def setUp(self):
        self.lines = insight.live_orders(LINES)

    def test_cancelled_pos_are_left_out(self):
        self.assertEqual(len(self.lines), 5)

    def test_po_by_month_and_the_busiest_month(self):
        part = insight.po_by_month(self.lines, TODAY)
        self.assertEqual(len(part.rows), 12)
        march = [row for row in part.sheet if row[0] == "Mar 2026"][0]
        self.assertEqual(march, ("Mar 2026", 1, 1500, 200000))
        self.assertIn("Paling ramai: Mar 2026", part.note)
        self.assertIn("Paling sepi: Sep 2026", part.note)

    def test_materials_join_spellings(self):
        part = insight.top_materials(self.lines, TODAY)
        self.assertEqual(part.sheet[0][:2], ("Bahan Uji A", 1900))
        self.assertEqual(part.sheet[0][2], "Mar 2026")

    def test_forecast_is_the_average_of_three_months(self):
        part = insight.forecast_materials(self.lines, TODAY)
        found = dict((name, average) for name, average, _ in part.sheet)
        # Sep, Okt, Nov 2026: Bahan Uji A 300 + 600 = 900 / 3; Bahan Uji B 900 / 3.
        self.assertEqual(found, {"Bahan Uji A": 300, "Bahan Uji B": 300})
        self.assertIn("Jan 2027", part.columns[1])

    def test_prices_change_from_the_first_to_the_last_priced_po(self):
        part = insight.material_prices(self.lines)
        self.assertEqual(len(part.sheet), 1)
        self.assertEqual(part.sheet[0][0], "Bahan Uji A")
        self.assertEqual(part.sheet[0][5], 15.0)
        self.assertIn("+15,0%", part.rows[0][5])

    def test_factories(self):
        part = insight.factories(self.lines, TODAY)
        self.assertEqual([row[0] for row in part.sheet], ["Pabrik Uji", "Pabrik Contoh"])

    def test_empty_parts_say_why(self):
        for part in (insight.sales_by_month([], TODAY), insight.customers([], TODAY),
                     insight.forecast_products([], TODAY), insight.po_by_month([], TODAY),
                     insight.money_by_month([]), insight.spending([])):
            self.assertEqual(part.rows, [])
            self.assertTrue(part.empty)

    def test_customers_regular_quiet_and_new(self):
        lines = [sale(f"N{index}", date(2026, month, 1), 1) for index, month in enumerate((3, 4, 5, 6))]
        lines += [sale(f"R{index}", date(2026, month, 10), 2) for index, month in enumerate((9, 10, 11, 12))]
        lines += [sale("B1", date(2026, 12, 1), 3)]
        part = insight.customers(lines, TODAY)
        states = {row[0]: row[4] for row in part.sheet}
        self.assertTrue(states["Toko Uji 1 (Kota Uji)"].startswith("⚠️ Mulai jarang"))
        self.assertEqual(states["Toko Uji 2 (Kota Uji)"], "✅ Rutin")
        self.assertTrue(states["Toko Uji 3 (Kota Uji)"].startswith("Baru"))
        self.assertEqual(part.sheet[0][0], "Toko Uji 1 (Kota Uji)")  # the quiet ones first

    def test_money_by_month_and_spending(self):
        totals = [(date(2026, 11, 1), [("penjualan", "IN", 500000), ("bahan baku", "OUT", 300000),
                                       ("listrik", "OUT", 50000)]),
                  (date(2026, 12, 1), [("lain-lain", "OUT", 100000)])]
        part = insight.money_by_month(totals)
        self.assertEqual(part.sheet[0], ("Nov 2026", 500000, 350000, 150000))
        self.assertEqual(part.rows[1][3], "-Rp100.000")
        spent = insight.spending(totals)
        self.assertEqual(spent.sheet[0], ("bahan baku", 300000))
        self.assertIn("lain-lain", spent.note)

    def test_build_reads_only(self):
        class Tx:
            def orders_ready(self):
                return True

            def export_orders(self, start, end, limit):
                return LINES

            def sales_ready(self):
                return False

            def finance_ready(self):
                return True

            def finance_usaha_totals(self, start, end):
                return [("penjualan", "IN", 1000)] if start == date(2026, 12, 1) else []

        parts = insight.build(Tx(), TODAY)
        self.assertEqual([part.code for part in parts],
                         ["L1-a", "L1-a", "L1-a", "L1-b", "L1-b", "L1-c", "L1-c", "L1-c", "L1-d", "L1-d", "L1-d"])


if __name__ == "__main__":
    unittest.main()


class DraftAndFactsTest(unittest.TestCase):
    def lines(self):
        found = []
        for index, (day, material) in enumerate(((date(2026, 9, 5), "SH EF 1175x525 K125/M125/M125"),
                                                  (date(2026, 10, 5), "SH EF 1175x525 K125/M125/M125"),
                                                  (date(2026, 11, 5), "SH SF 900x600 K150/M125"))):
            category, size, grammage = material.split()[1:]
            width, length = size.split("x")
            row = po(index, day, material, 1000 + index * 100, 2800 + index, supplier="Pabrik Uji")
            row.update(category=category, width=int(width), length=int(length), grammage=grammage)
            found.append(row)
        return insight.live_orders(found)

    def test_a_draft_po_per_factory_reads_as_a_po_form(self):
        from core.app import purchase_order
        part = insight.po_drafts(self.lines(), TODAY)
        self.assertEqual(len(part.drafts), 1)
        factory, text = part.drafts[0]
        self.assertEqual(factory, "Pabrik Uji")
        snapshot = purchase_order.parse_order(text)
        self.assertEqual(snapshot["supplier"], "Pabrik Uji")
        quantities = sorted(int(item["qty"]) for item in snapshot["items"])
        # (1000 + 1100) / 3 = 700 and 1200 / 3 = 400, rounded up to hundreds.
        self.assertEqual(quantities, [400, 700])
        self.assertEqual(len(part.rows), 2)
        self.assertEqual(len(part.sheet), 2)
        self.assertIn("Simpan", part.note)

    def test_no_draft_without_an_estimate(self):
        part = insight.po_drafts([], TODAY)
        self.assertEqual(part.drafts, [])
        self.assertEqual(part.rows, [])

    def test_facts_for_the_monthly_advice(self):
        lines = self.lines()

        class Tx:
            orders_ready = lambda self: True
            export_orders = lambda self, start, end, limit: lines
            sales_ready = lambda self: False

        found = insight.facts(Tx(), TODAY)
        self.assertTrue(found[0].startswith("Pola usaha"))
        text = "\n".join(found)
        self.assertIn("Perkiraan PO bulan depan", text)
        self.assertIn("Perubahan harga bahan", text)
        self.assertIn("Bahan terbanyak", text)
