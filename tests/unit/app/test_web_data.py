import unittest
from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal

from core.app.goods_receipt_form import rupiah
from core.app.web_data import WebData

OWNER = 101
P1, P2 = "p-1", "p-2"


class FakeTx:
    def owner(self):
        return (OWNER, True)

    def active_member(self, user_id):
        return None

    def products(self):
        return [(P1, "Produk Uji A", "M", 10000, None, None), (P2, "Produk Uji B", None, 5000, None, 3000)]

    def product_lines(self):
        return [(P1, 1, "Bahan Uji", "kg", 1, 1)]

    def product_stock_ready(self):
        return True

    def product_stock(self):
        return [(P1, "Produk Uji A", "M", 120, 50), (P2, "Produk Uji B", None, 7, None)]

    def units_ready(self):
        return False

    def stock(self):
        return [("Bahan Uji", Decimal("12.50"), "kg")]

    def sales_ready(self):
        return True

    def sales_summaries(self, customer_id=None, limit=2000):
        base = {"customer": "Toko Uji", "city": "Kota Uji", "customer_id": "c", "direct": False}
        return [dict(base, number="P-2", order_date=date(2026, 12, 1), tempo_days=7, total=100000, paid=40000,
                     ordered=10, delivered=10),
                dict(base, number="P-1", order_date=date(2026, 11, 1), tempo_days=0, total=50000, paid=50000,
                     ordered=5, delivered=5)]

    def sales_report_lines(self, start, end):
        lines = [{"order_date": date(2026, 12, 1), "product": "Produk Uji A", "pieces": 10, "amount": 100000},
                 {"order_date": date(2026, 11, 1), "product": "Produk Uji B", "pieces": 5, "amount": 50000},
                 {"order_date": date(2026, 1, 5), "product": "Produk Uji C", "pieces": 99, "amount": 70000},
                 {"order_date": date(2025, 11, 30), "product": "Produk Uji D", "pieces": 1, "amount": 1}]
        return [line for line in lines if start <= line["order_date"] < end]

    def sales_payments_between(self, start, end):
        return [("transfer", 30000, 1), ("tunai", 10000, 1)] if start == date(2026, 12, 1) else []

    def customers(self):
        return [("c", "Toko Uji", "Kota Uji")]

    def suppliers(self):
        return [("s", "Supplier Uji")]

    def minimums(self):
        return [("m1", "Bahan Uji", "kg", Decimal("12.50"), Decimal("20")),
                ("m2", "Bahan Cukup", "kg", Decimal("50"), Decimal("20"))]

    def finance_ready(self):
        return True

    def finance_wallets(self, include_closed=False):
        return [("w1", "Kas Uji", "BUSINESS", 0, date(2026, 12, 1), None), ("w2", "Bank Uji", "BUSINESS", 0,
                                                                            date(2026, 12, 1), None)]

    # K3: money cards on Ringkasan (Owner), through the neraca.
    def finance_balances(self):
        return {"w1": Decimal("150000"), "w2": Decimal("850000")}

    def last_prices(self):
        return [("Bahan Uji", "kg", Decimal("2000"), date(2026, 12, 1), "Supplier Uji")]

    def order_prices(self):
        return []

    def costs_ready(self):
        return False  # no HPP: finished goods are not counted

    # R1e-1 (Ingatan M3): "biasanya", read from the records.
    def usual_suppliers(self):
        return {"m1": "Supplier Uji"}

    def usual_payment_methods(self):
        return {"c": "transfer"}

    def finance_uncategorized_imports(self, limit):
        return [(9, "keluar", Decimal("1000"), date(2026, 12, 2), "uji", 3)][:limit]

    def debts_ready(self):
        return False

    # Riwayat (catatan 30 hari terakhir).
    def recent_receipts(self, limit):
        return [("r1", "Supplier Uji", "SJ-1", date(2026, 12, 10), datetime(2026, 12, 10, 3, tzinfo=timezone.utc), 2),
                ("r0", "Supplier Uji", "SJ-0", date(2026, 10, 1), datetime(2026, 10, 1, tzinfo=timezone.utc), 1)]

    def orders_ready(self):
        return True

    def recent_orders(self, limit, prefix=None):
        return [("o1", "Supplier Uji", None, date(2026, 12, 12), datetime(2026, 12, 12, tzinfo=timezone.utc), 1,
                 Decimal("250000"), True)]

    def recent_sales_payments(self, limit):
        return [("pay", "P-2", "Toko Uji", 40000, "transfer", date(2026, 12, 15))]

    def finance_entries(self, wallet_ids, limit):
        return [(7, "pindah", Decimal("10000"), date(2026, 12, 16), "w1", "w2", None, None, "setor"),
                (6, "keluar", Decimal("5000"), date(2026, 12, 14), "w1", None, "usaha", "listrik", None)]


@contextmanager
def transactions():
    yield FakeTx()


class WebDataTests(unittest.TestCase):
    def setUp(self):
        self.data = WebData(transactions, today=lambda: date(2026, 12, 18))

    def test_tables(self):
        stock = self.data.table("barang")
        self.assertEqual(stock.rows[0][0], "Produk Uji A")
        self.assertEqual(stock.rows[0][3], "50")
        self.assertEqual(self.data.table("bahan").rows, [("Bahan Uji", "12,5 kg")])
        products = self.data.table("produk").rows
        self.assertEqual(products[0][2], "Produksi")
        self.assertEqual(products[1][2:5], ("Beli jadi", "Rp5.000", "Rp3.000"))
        (order,) = self.data.table("pesanan").rows  # The paid and sent order is done.
        self.assertEqual(order[0], "P-2")
        self.assertEqual(order[5], "Rp60.000")
        self.assertEqual(order[7], "lewat 10 hari")
        self.assertIsNone(self.data.table("hpp"))  # Owner-only and other menus keep the chat's answer.

    def test_summary(self):
        cards = {label: value for label, value, _ in self.data.summary()}
        self.assertEqual(cards["Pesanan berjalan"], "1")
        self.assertEqual(cards["Piutang"], "Rp60.000")
        self.assertEqual(cards["Penjualan bulan ini"], "Rp100.000")  # P-2 (December); P-1 is November.
        self.assertEqual(cards["Lewat jatuh tempo"], "Rp60.000")  # P-2: 7 days from 1 December.
        self.assertNotIn("Saldo dompet", cards)  # money cards: Owner only
        found = self.data.summary(owner=True)
        cards = {label: (value, key) for label, value, key in found}
        self.assertEqual(cards["Saldo dompet"], ("Rp1.000.000", "dompet"))
        # 1.000.000 wallets + 60.000 piutang + 12,5 kg x 2.000 bahan = 1.085.000
        self.assertEqual(cards["Modal (neraca)"], ("Rp1.085.000", "/neraca"))

    def test_attention(self):
        late, low = self.data.attention()
        self.assertEqual(late.rows, [("P-2", "Toko Uji (Kota Uji)", "Rp60.000", "10 hari")])
        self.assertEqual(low.rows, [("Bahan Uji", "12,5 kg", "20 kg", "Supplier Uji")])
        (only_stock,) = self.data.attention(money=False)
        self.assertEqual(only_stock.title, low.title)

    def test_record_form(self):
        self.assertEqual(self.data.record_names("produksi"), (["Produk Uji A"], ["Produk Uji B"]))
        self.assertEqual(self.data.record_names("beli_jadi"), (["Produk Uji B"], ["Produk Uji A"]))
        text = self.data.record_text("produksi", [("Produk Uji A", "84", "ikat", "50", "999"),
                                                  ("Produk Uji B", "", "pcs", "", "")])
        self.assertEqual(text, "Produksi:\nProduk Uji A: 84 ikat isi 50")
        self.assertEqual(self.data.record_text("beli_jadi", [("Produk Uji B", "500", "pcs", "", "2.000")]),
                         "Beli jadi:\nProduk Uji B: 500 harga 2.000")
        self.assertIsNone(self.data.record_text("produksi", [("Produk Uji A", " ", "pcs", "", "")]))



class WebFormTests(unittest.TestCase):
    def setUp(self):
        self.data = WebData(transactions)

    def text(self, key, values, rows=()):
        return WebData.form_text(key, values.get, rows)

    def test_options(self):
        self.assertEqual(self.data.form_options("pesanan"),
                         {"customers": ["Toko Uji (Kota Uji)"], "products": ["Produk Uji A", "Produk Uji B"]})
        (order,) = self.data.form_options("bayar")["orders"]  # P-1 is paid: not offered.
        self.assertEqual(order[0], "P-2")
        self.assertIn("sisa", order[1])
        self.assertEqual(self.data.form_options("uang"), {"wallets": ["Kas Uji", "Bank Uji"]})

    def test_order_form_text(self):
        text, problem = self.text("pesanan", {"jenis": "pesanan", "pelanggan": "Toko Uji (Kota Uji)",
                                              "tanggal": "2026-12-15", "tempo": "1 bulan", "catatan": "Uji; satu"},
                                  [("Produk Uji A", "2.000", ""), ("Produk Uji B", "", "9"), ("Produk Uji C", "3 kodi",
                                                                                          "2.800")])
        self.assertIsNone(problem)
        self.assertEqual(text, "Pesanan:\nPelanggan: Toko Uji (Kota Uji)\nTanggal: 15-12-2026\nTempo: 1 bulan\n"
                               "Catatan: Uji satu\nBarang:\nProduk Uji A; 2.000\nProduk Uji C; 3 kodi; 2.800")
        text, _ = self.text("pesanan", {"jenis": "jual langsung", "pelanggan": "Toko Uji", "bayar": "transfer"},
                            [("Produk Uji A", "5", "")])
        self.assertEqual(text, "Jual langsung:\nPelanggan: Toko Uji\nBayar: transfer\nBarang:\nProduk Uji A; 5")
        self.assertIsNotNone(self.text("pesanan", {"pelanggan": "Toko Uji"}, [("Produk Uji A", "", "")])[1])
        self.assertIsNotNone(self.text("pesanan", {}, [("Produk Uji A", "5", "")])[1])

    def test_payment_and_money_text(self):
        self.assertEqual(self.text("bayar", {"nomor": "P-2", "jumlah": "60.000", "cara": "tunai",
                                             "tanggal": "2026-12-16"})[0], "bayar P-2 60.000 tunai 16-12-2026")
        self.assertEqual(self.text("bayar", {"nomor": "P-2", "jumlah": "5jt", "tanggal": "bukan"})[0],
                         "bayar P-2 5jt transfer")
        self.assertIsNotNone(self.text("bayar", {"nomor": "P-2"})[1])
        self.assertEqual(self.text("uang", {"jenis": "keluar", "jumlah": "850rb", "keterangan": "listrik\nlain",
                                            "dompet": "Kas Uji"})[0], "keluar 850rb listrik lain dari Kas Uji")
        self.assertEqual(self.text("uang", {"jenis": "masuk", "jumlah": "2jt", "keterangan": "modal",
                                            "dompet": "Bank Uji"})[0], "masuk 2jt modal ke Bank Uji")
        self.assertEqual(self.text("uang", {"jenis": "pindah", "jumlah": "1jt", "dompet": "Bank Uji",
                                            "ke": "Kas Uji"})[0], "pindah 1jt dari Bank Uji ke Kas Uji")
        self.assertIsNotNone(self.text("uang", {"jenis": "pindah", "jumlah": "1jt", "dompet": "Kas Uji",
                                                "ke": "Kas Uji"})[1])
        self.assertIsNotNone(self.text("uang", {"jenis": "keluar", "jumlah": "1jt", "dompet": "Kas Uji"})[1])


class WebFormTests2(unittest.TestCase):
    def text(self, key, values, rows=()):
        return WebData.form_text(key, values.get, rows)

    def test_the_wallet_form_is_the_chats_own_sentence(self):
        from core.app.finance import _NEW_WALLET, _take_day
        text, problem = self.text("dompet", {"nama": "Kas Uji", "jenis": "usaha", "saldo": "1,5jt",
                                             "tanggal": "2026-12-01"})
        self.assertIsNone(problem)
        self.assertEqual(text, "buat dompet Kas Uji usaha 1,5jt tgl 01-12-2026")
        rest, day = _take_day(text, date(2026, 12, 20))
        self.assertEqual(day, date(2026, 12, 1))
        self.assertEqual(_NEW_WALLET.fullmatch(rest.strip())["amount"], "1,5jt")
        self.assertEqual(self.text("dompet", {"nama": "Bank Uji", "jenis": "campuran"})[0],
                         "buat dompet Bank Uji campuran 0")
        self.assertIsNone(self.text("dompet", {"nama": "Kas Uji", "jenis": "pribadi"})[0])

    def test_debt_forms_are_the_chats_own_sentences(self):
        from core.app import debts as debt_rules
        text, problem = self.text("utang", {"jenis": "pinjaman", "nama": "Bank Uji", "pokok": "100jt",
                                            "angsuran": "3,2jt", "kali": "36", "tanggal": "5"})
        self.assertIsNone(problem)
        self.assertEqual(text, "catat pinjaman Bank Uji sisa pokok 100jt angsuran 3,2jt sisa 36 kali tanggal 5")
        self.assertEqual(debt_rules.parse_loan(text)[3:], (36, 5))
        text, _ = self.text("utang", {"jenis": "utang", "nama": "Supplier Uji", "jumlah": "25jt",
                                      "tempo": "2027-01-15"})
        self.assertEqual(text, "catat utang Supplier Uji 25jt jatuh tempo 15-01-2027")
        self.assertEqual(debt_rules.parse_debt(text)[2], date(2027, 1, 15))
        self.assertEqual(self.text("utang", {"jenis": "utang", "nama": "Supplier Uji", "jumlah": "25jt"})[0],
                         "catat utang Supplier Uji 25jt")
        self.assertEqual(self.text("utang", {"jenis": "bayar", "utang": "angsuran|Bank Uji", "dompet": "Kas Uji"})[0],
                         "bayar angsuran Bank Uji dari Kas Uji")
        text, _ = self.text("utang", {"jenis": "bayar", "utang": "utang|Supplier Uji", "jumlah": "lunas",
                                      "dompet": "Kas Uji"})
        self.assertEqual(debt_rules.parse_pay(text), ("utang", "Supplier Uji", "lunas", "Kas Uji"))
        # What is missing is said, nothing is sent.
        self.assertIsNone(self.text("utang", {"jenis": "pinjaman", "nama": "Bank Uji", "kali": "tiga"})[0])
        self.assertIsNone(self.text("utang", {"jenis": "bayar", "utang": "utang|Supplier Uji",
                                              "dompet": "Kas Uji"})[0])

    def test_customer_form_is_the_chats_own(self):
        from core.app.customer_form import parse_form
        text, problem = self.text("pelanggan", {"nama": "Toko Uji", "alamat": "Jalan Uji 1", "kota": "Kota Uji"})
        self.assertIsNone(problem)
        self.assertEqual(parse_form(text), {"name": "Toko Uji", "address": "Jalan Uji 1", "city": "Kota Uji",
                                            "phone": None, "notes": None})
        self.assertIsNotNone(self.text("pelanggan", {"nama": "T", "alamat": "Jalan Uji 1", "kota": "Kota"})[1])

    def test_product_form_is_the_chats_own(self):
        self.assertEqual(WebData(transactions).form_options("produk"), {"materials": ["Bahan Uji"], "work": []})
        text, problem = self.text("produk", {"nama": "Produk Uji C", "ukuran": "M", "harga": "2.800",
                                             "sambungan": "lem"},
                                  [("Bahan Uji", "out 4", ""), ("", "", ""), ("Bahan Lain", "", "")])
        self.assertIsNone(problem)
        self.assertEqual(text, "Produk:\nNama: Produk Uji C\nUkuran: M\nHarga jual: 2.800\nSambungan: lem\n"
                               "Beli jadi: \nIsi ikat: \nBahan:\nBahan Uji; out 4")
        self.assertIsNotNone(self.text("produk", {"nama": "Produk Uji C"}, [])[1])
        self.assertIsNone(self.text("produk", {"nama": "Produk Uji D", "beli": "3.000", "sambungan": "palsu"})[1])
        self.assertIn("Sambungan: \n", self.text("produk", {"nama": "Produk Uji D", "beli": "3.000",
                                                            "sambungan": "palsu"})[0])


class WebWorkTests(unittest.TestCase):
    def setUp(self):
        self.data = WebData(transactions, today=lambda: date(2026, 12, 18))

    def test_todays_work_for_the_owner(self):
        work = self.data.work("owner")
        self.assertEqual(work[0], ("💳 Tagih Toko Uji (Kota Uji): P-2 sisa Rp60.000, lewat 10 hari, biasanya "
                                   "transfer.", "bayar"))
        self.assertEqual(work[1], ("🛒 Beli Bahan Uji: sisa 12,5 kg, batas 20 kg, biasanya dari Supplier Uji.",
                                   "batas"))
        self.assertEqual(work[2][1], "uang")
        self.assertIn("3 catatan uang", work[2][0])
        self.assertEqual(len(work), 3)  # P-2 is fully sent: nothing to send.

    def test_debts_to_pay_come_first_for_the_owner_only(self):
        class Owing(FakeTx):
            def debts_ready(self):
                return True

            def debts(self):
                return [{"debt_id": 1, "name": "Pinjaman Uji", "kind": "pinjaman", "principal": Decimal(10000000),
                         "installment": Decimal(1000000), "installments": 12, "due_day": 20, "due_date": None,
                         "started_on": date(2026, 11, 1)},
                        {"debt_id": 2, "name": "Supplier Uji", "kind": "supplier", "principal": Decimal(5000000),
                         "installment": None, "installments": None, "due_day": None, "due_date": date(2026, 12, 15),
                         "started_on": date(2026, 11, 1)}]

            def debt_entries(self):
                return [{"debt_id": 2, "kind": "bayar", "entry_date": date(2026, 12, 1), "amount": Decimal(1000000),
                         "principal_part": Decimal(1000000), "interest_part": Decimal(0), "regular": False,
                         "due_date": None}]

        @contextmanager
        def owing():
            yield Owing()

        data = WebData(owing, today=lambda: date(2026, 12, 18))
        options = data.form_options("utang")
        self.assertEqual(options["wallets"], ["Kas Uji", "Bank Uji"])
        self.assertEqual([value for value, _ in options["debts"]], ["angsuran|Pinjaman Uji", "utang|Supplier Uji"])
        self.assertIn("sisa Rp4.000.000", options["debts"][1][1])
        work = data.work("owner")
        self.assertEqual(work[0], ("💳 Bayar utang Supplier Uji: sisa Rp4.000.000, jatuh tempo lewat 3 hari.",
                                   "utang"))
        self.assertEqual(work[1], ("💳 Bayar angsuran Pinjaman Uji: Rp1.000.000, jatuh tempo tanggal 20-12 (ketik: "
                                   "bayar angsuran Pinjaman Uji dari <dompet>).", "utang"))
        self.assertNotIn("utang", [key for _, key in data.work("admin")])
        table = data.table("utang")
        self.assertEqual(table.rows[0], ("Pinjaman Uji", "Pinjaman bank", "Rp10.000.000", "Rp1.000.000", "12",
                                         "20-12-2026", "Rp0", "Rp0"))
        self.assertEqual(table.rows[1][:3], ("Supplier Uji", "Supplier", "Rp4.000.000"))
        self.assertIn("Jumlah utang Rp14.000.000", table.note)
        self.assertEqual(WebData(transactions).table("utang").note, "Utang belum dipasang di server (migrasi 0037).")

    def test_each_role_sees_its_own_work(self):
        self.assertEqual([key for _, key in self.data.work("admin")], ["bayar", "batas"])
        self.assertEqual([key for _, key in self.data.work("karyawan")], ["batas"])

    def test_orders_not_fully_sent(self):
        class Waiting(FakeTx):
            def sales_summaries(self, customer_id=None, limit=2000):
                return [dict(row, delivered=4) for row in super().sales_summaries(customer_id, limit)]

        @contextmanager
        def waiting():
            yield Waiting()

        work = WebData(waiting, today=lambda: date(2026, 12, 18)).work("admin")
        self.assertIn(("🚚 Kirim pesanan P-2 ke Toko Uji (Kota Uji): 6 pcs belum dikirim.", "pesanan"), work)


class WebUsualTests(unittest.TestCase):
    def setUp(self):
        self.data = WebData(transactions, today=lambda: date(2026, 12, 18))

    def test_low_stock_shows_the_usual_supplier(self):
        low = [table for table in self.data.attention() if "Stok bahan menipis" in table.title][0]
        self.assertEqual(low.columns, ("Bahan", "Stok", "Batas", "Biasanya dari"))
        self.assertEqual(low.rows[0][0], "Bahan Uji")
        self.assertEqual(low.rows[0][3], "Supplier Uji")
        self.assertIn("paling sedikit 2 surat jalan", low.note)

    def test_the_payment_form_shows_the_usual_way_to_pay(self):
        (order,) = self.data.form_options("bayar")["orders"]
        self.assertEqual(order[1], "P-2 · Toko Uji (Kota Uji) · biasanya transfer · sisa Rp60.000")


class WebHistoryTests(unittest.TestCase):
    def setUp(self):
        self.data = WebData(transactions, today=lambda: date(2026, 12, 18))

    def test_the_last_30_days_newest_first(self):
        table = self.data.history(owner=True)
        self.assertEqual(table.columns, ("Tanggal", "Jenis", "Keterangan", "Nilai"))
        self.assertEqual([row[0] for row in table.rows],
                         ["16-12-2026", "15-12-2026", "14-12-2026", "12-12-2026", "10-12-2026", "01-12-2026"])
        self.assertEqual(table.rows[0], ("16-12-2026", "💵 Pindah dompet", "#7 · Kas Uji → Bank Uji · setor",
                                         rupiah(10000)))
        self.assertEqual(table.rows[1], ("15-12-2026", "💰 Pembayaran", "P-2 · Toko Uji · transfer", rupiah(40000)))
        self.assertEqual(table.rows[2][2], "#6 · listrik · Kas Uji")
        self.assertEqual(table.rows[3], ("12-12-2026", "📝 PO", "Supplier Uji · PO - · 1 baris", rupiah(250000)))
        self.assertEqual(table.rows[4], ("10-12-2026", "🚚 Barang masuk", "Supplier Uji · surat jalan SJ-1 · 2 baris",
                                         ""))
        self.assertEqual(table.rows[5][1:], ("🛒 Pesanan", "P-2 · Toko Uji (Kota Uji)", rupiah(100000)))
        # P-1 (1 Nov) and SJ-0 (1 Oct) are older than 30 days.
        self.assertNotIn("P-1", str(table.rows))
        header, cells = table.sheet
        self.assertEqual(cells[0], (date(2026, 12, 16), "Pindah dompet", "#7 · Kas Uji → Bank Uji · setor",
                                    Decimal("10000")))
        self.assertIsNone(cells[4][3])

    def test_money_records_are_for_the_owner(self):
        kinds = [row[1] for row in self.data.history(owner=False).rows]
        self.assertNotIn("💵 Pindah dompet", kinds)
        self.assertIn("💰 Pembayaran", kinds)


class WebChartTests(unittest.TestCase):
    def setUp(self):
        self.data = WebData(transactions, today=lambda: date(2026, 12, 18))

    def test_charts_for_the_owner(self):
        sales, products, debt, stock = self.data.charts()
        self.assertEqual(len(sales.rows), 12)
        self.assertEqual(sales.rows[0][0], "Jan 26")
        self.assertEqual(sales.rows[0][1], [70000, 0])
        self.assertEqual(sales.rows[-1][0], "Des 26")
        self.assertEqual(sales.rows[-1][1], [100000, 40000])
        self.assertEqual(sales.rows[-2][1], [50000, 0])
        # Produk terlaris: only the last 3 months, the most first.
        self.assertEqual([row[0] for row in products.rows], ["Produk Uji A", "Produk Uji B"])
        self.assertEqual(products.rows[0][2], "10 pcs")
        # P-2 (7 days tempo, from 1 Dec) is past due on 18 Dec: all of its 60.000 is late.
        self.assertEqual(debt.rows[0][0], "Toko Uji (Kota Uji)")
        self.assertEqual(debt.rows[0][1], [60000, 0])
        # Stock: the lowest first, red under the minimum.
        self.assertEqual([row[0] for row in stock.rows], ["Bahan Uji", "Bahan Cukup"])
        self.assertEqual(stock.row_classes, ["merah", "hijau"])
        self.assertEqual(stock.rows[1][1], [2.5])

    def test_karyawan_see_the_stock_chart_only(self):
        found = self.data.charts(money=False)
        self.assertEqual([chart.title for chart in found], ["📦 Stok bahan dibanding batas"])

    def test_charts_are_drawn_without_script_or_style(self):
        from core.adapters.web import charts
        for chart in self.data.charts():
            drawn = charts.render(chart)
            self.assertIn("<svg", drawn)
            self.assertIn("Lihat angka", drawn)
            self.assertNotIn("style=", drawn)
            self.assertNotIn("<script", drawn)
        self.assertEqual(charts.compact(1250000), "1,2 jt")
        self.assertEqual(charts.compact(120000), "120 rb")
        self.assertEqual(charts.compact(0), "0")

    def test_an_empty_chart_says_so(self):
        from core.adapters.web import charts
        from core.app.web_data import Chart
        drawn = charts.render(Chart("Uji", "batang", "Nama", ("Nilai",), [], empty="Belum ada data uji."))
        self.assertIn("Belum ada data uji.", drawn)
        self.assertNotIn("<svg", drawn)



class CatalogDataTests(unittest.TestCase):
    """AS5: the products for the catalog, with the newest photo, size as P × L × T and the price."""

    def test_catalog(self):
        import tempfile
        from contextlib import contextmanager
        from pathlib import Path
        from unittest import mock
        from core.app import product_images

        class Tx:
            def images_ready(self):
                return True

            def products(self):
                return [("p-1", "Produk Uji A", "29x15,5x9,5", 2800), ("p-2", "Kotak Uji B", None, None),
                        ("p-3", "Sheet Uji EF 100x120", None, 9000)]

            def latest_product_photo(self, product_id):
                return path if product_id == "p-1" else None

        with tempfile.TemporaryDirectory() as root:
            path = f"{root}/foto.jpg"
            with open(path, "wb") as file:
                file.write(b"foto")

            @contextmanager
            def transactions():
                yield Tx()

            general = Path(root) / "umum"
            with mock.patch.object(product_images, "DOCUMENT_ROOT", Path(root)), \
                    mock.patch.object(product_images, "DEFAULT_FOLDER", general):
                plain = WebData(transactions).catalog()
                photos = WebData(transactions).catalog(True)
                self.assertFalse(WebData(transactions).has_catalog_photo())
                WebData(transactions).save_catalog_photo(b"umum")
                used = product_images.default_photo()
                self.assertTrue(WebData(transactions).has_catalog_photo())
                after = WebData(transactions).catalog(True)
        self.assertEqual(plain[0], {"product_id": "p-1", "name": "Produk Uji A", "size": "P 29 x L 15,5 x T 9,5 cm",
                                    "price": "Rp 2.800", "photo": True, "own": True})
        self.assertEqual((plain[1]["photo"], plain[1]["price"], plain[1]["size"]), (None, "", ""))
        self.assertEqual([item["name"] for item in plain], ["Produk Uji A", "Kotak Uji B"])  # no sheet
        self.assertEqual(photos[0]["photo"], b"foto")
        # Owner 2026-12-22: the general photo for every product without its own.
        self.assertEqual([(item["photo"], item["own"]) for item in after], [(b"foto", True), (b"umum", False)])
        self.assertTrue(used.startswith(str(general)))

if __name__ == "__main__":
    unittest.main()


class ContentTableTests(unittest.TestCase):
    """Owner 2026-12-23: the content table shows whether a draft has a picture, and 📤 next to Dipakai."""

    def test_picture_column_and_buttons(self):
        made = datetime(2026, 12, 23, tzinfo=timezone.utc)

        class Tx:
            def content_ready(self):
                return True

            def images_ready(self):
                return True

            def content_drafts(self, limit):
                base = {"created_at": made, "written_by": "claude", "draft": "📣 x\n1️⃣ Teks pendek: uji"}
                return [dict(base, number=3, product_id="p-1", product_name="Produk Uji A", channel="facebook",
                             used_at=None),
                        dict(base, number=2, product_id="p-2", product_name="Kotak Uji B", channel="instagram",
                             used_at=made),
                        dict(base, number=1, product_id="p-3", product_name="Kotak Uji C", channel="youtube",
                             used_at=None)]

            def product_images(self, limit):
                return [{"number": 4, "product_id": "p-1", "draft_number": None}]

        @contextmanager
        def transactions():
            yield Tx()

        table = WebData(transactions, posting=True).table("konten")
        self.assertEqual(table.columns[-2:], ("Gambar", "Dipakai"))
        self.assertEqual([row[-2] for row in table.rows], ["ada (G-4)", "belum", "belum"])
        self.assertIn(("📤 Kirim ke Buffer", "kirim konten D-3 ke buffer"), table.actions[0])
        self.assertEqual(table.actions[1], (("📄 Buka", "konten D-2"),))  # used: no 📤
        self.assertEqual(table.actions[2], (("📄 Buka", "konten D-1"),))  # YouTube: Buffer does not take it
        self.assertEqual(WebData(transactions).table("konten").actions[0], (("📄 Buka", "konten D-3"),))
