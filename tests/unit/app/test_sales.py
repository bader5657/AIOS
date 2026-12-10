from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
import unittest

from core.app.customer_registration import Actor
from core.app.goods_receipt import operator_reference
from core.app.sales import (
    NOT_READY, ONLY_DECIDERS, ONLY_PAYERS, FormError, Sales, command_kind, find_customer, parse_order,
)

OWNER = Actor(42, 42, "private", False)
ADMIN = Actor(8, 8, "private", False)
KARYAWAN = Actor(7, 7, "private", False)
NOW = datetime(2026, 12, 10, 3, tzinfo=timezone.utc)
ORDER = "Pesanan:\nPelanggan: Toko Makmur\nTempo: 30 hari\nBarang:\nBox Nasi; 2.000\nKardus Pizza; 500; 2.800"


class FakeTx:
    def __init__(self, s):
        self.s = s

    def owner(self):
        return self.s["owner"]

    def active_member(self, user_id):
        return self.s["members"].get(user_id)

    def sales_ready(self):
        return self.s["ready"]

    def clock(self):
        return self.s["now"]

    def customers(self):
        return self.s["customers"]

    def products(self):
        return [(i, n, None, price, None, None) for i, (n, price) in self.s["products"].items()]

    def units_ready(self):
        return self.s.get("units_ready", True)

    def product_units(self):
        return self.s.get("units", {})

    def add_sales_order(self, customer_id, day, tempo, direct, note, lines, reference):
        number = len(self.s["orders"]) + 1
        self.s["orders"].append(dict(order_id=number, order_number=number, customer_id=customer_id, order_date=day,
                                     tempo_days=tempo, direct=direct, note=note, lines=list(lines),
                                     cancelled_at=None, by=reference))
        return number, number

    def sales_order(self, number):
        if not 0 < number <= len(self.s["orders"]):
            return None
        order = self.s["orders"][number - 1]
        name, city = next((n, c) for i, n, c in self.s["customers"] if i == order["customer_id"])
        return dict(order, customer=name, city=city)

    def _delivered(self, order_id, product_id):
        return sum(n for note in self.s["notes"] if note["order_id"] == order_id
                   for p, n in note["lines"] if p == product_id)

    def sales_order_lines(self, order_id):
        order = self.s["orders"][order_id - 1]
        return [(p, self.s["products"][p][0], n, price, self._delivered(order_id, p), unit, size, count)
                for p, n, price, unit, size, count in order["lines"]]

    def sales_notes_of(self, order_id):
        return [(i + 1, note["mode"], date(2026, 12, 10), sum(n for _, n in note["lines"]))
                for i, note in enumerate(self.s["notes"]) if note["order_id"] == order_id]

    def sales_payments_of(self, order_id):
        return [(amount, method, day) for o, amount, method, day in self.s["payments"] if o == order_id]

    def sales_summaries(self, customer_id=None):
        rows = []
        for order in reversed(self.s["orders"]):
            if order["cancelled_at"] or (customer_id and order["customer_id"] != customer_id):
                continue
            name, city = next((n, c) for i, n, c in self.s["customers"] if i == order["customer_id"])
            rows.append(dict(number=order["order_number"], customer=name, city=city, customer_id=order["customer_id"],
                             order_date=order["order_date"], tempo_days=order["tempo_days"], direct=order["direct"],
                             total=sum(round(line[5] * line[2]) for line in order["lines"]),
                             paid=sum(a for o, a, _, _ in self.s["payments"] if o == order["order_id"]),
                             ordered=sum(line[1] for line in order["lines"]),
                             delivered=sum(self._delivered(order["order_id"], line[0]) for line in order["lines"])))
        return rows

    def add_sales_note(self, order_id, mode, lines, reference):
        self.s["notes"].append(dict(order_id=order_id, mode=mode, lines=list(lines)))
        stock = []
        for product_id, n in lines:
            before = self.s["stock"].get(product_id, 0)
            self.s["stock"][product_id] = before - n
            stock.append((product_id, before, before - n))
        return len(self.s["notes"]), stock

    def add_sales_payment(self, order_id, amount, method, day, reference):
        self.s["payments"].append((order_id, amount, method, day))

    def cancel_sales_order(self, order_id, reference):
        self.s["orders"][order_id - 1]["cancelled_at"] = NOW


class SalesTests(unittest.TestCase):
    def setUp(self):
        self.store = {"owner": (42, True), "ready": True, "now": NOW, "orders": [], "notes": [], "payments": [],
                      "members": {7: ("karyawan", "Budi"), 8: ("admin", "Ani")},
                      "customers": [("c1", "Toko Makmur", "Surabaya"), ("c2", "Toko Jaya", "Malang"),
                                    ("c3", "Toko Jaya", "Kediri")],
                      "products": {"p1": ("Box Nasi", Decimal(2500)), "p2": ("Kardus Pizza", None)},
                      "stock": {"p1": 1500, "p2": 600}}

        @contextmanager
        def transactions():
            yield FakeTx(self.store)

        self.app = Sales(transactions)

    def text(self, actor, command):
        return [reply.text for reply in self.app.handle(actor, command)]

    def test_commands(self):
        self.assertEqual(command_kind(ORDER), ("order", False))
        self.assertEqual(command_kind("Jual langsung:\nPelanggan: A"), ("order", True))
        self.assertEqual(command_kind("pesanan")[0], "help")
        self.assertEqual(command_kind("pesanan P-0007")[0], "show")
        self.assertEqual(command_kind("pesanan p7")[1]["number"], "7")
        self.assertEqual(command_kind("pesanan Toko Makmur"), ("customer", "Toko Makmur"))
        self.assertEqual(command_kind("nota P-7 kirim")[0], "note")
        self.assertEqual(command_kind("Nota P-7 ambil:\nBox; 1")[0], "note")
        self.assertEqual(command_kind("bayar P-7 5.000.000 tunai")[0], "pay")
        self.assertEqual(command_kind("batal pesanan P-7")[0], "cancel")
        self.assertEqual(command_kind("bayar P7"), ("help", None))
        for text in ("stok", "produk", "PO pembelian:\nSupplier: A", "Supplier: A\nBarang:\nLem; 1 kg", None,
                     "pesanan\nlain"):
            with self.subTest(text=text):
                self.assertIsNone(command_kind(text))

    def test_customers_are_found_by_name_or_name_and_city(self):
        customers = self.store["customers"]
        self.assertEqual(find_customer("toko  makmur", customers)[0], "c1")
        self.assertEqual(find_customer("Toko Jaya (Kediri)", customers)[0], "c3")
        self.assertEqual(find_customer("toko jaya, malang", customers)[0], "c2")
        with self.assertRaisesRegex(FormError, "ada 2 pelanggan"):
            find_customer("Toko Jaya", customers)
        with self.assertRaisesRegex(FormError, "belum terdaftar"):
            find_customer("Toko Baru", customers)

    def test_order_form(self):
        products = FakeTx(self.store).products()
        order = parse_order(ORDER + "\nCatatan: kirim pagi", self.store["customers"], products, date(2026, 12, 10))
        self.assertEqual((order["customer"][0], order["tempo"], order["note"]), ("c1", 30, "kirim pagi"))
        self.assertEqual([(line[0][0], line[1], line[2]) for line in order["lines"]],
                         [("p1", 2000, Decimal(2500)), ("p2", 500, Decimal(2800))])
        cases = {"Pesanan:\nBarang:\nBox Nasi; 1": "Pelanggan wajib",
                 "Pesanan:\nPelanggan: Toko Makmur": "Barang wajib",
                 "Pesanan:\nPelanggan: Toko Makmur\nBarang:\nKardus Pizza; 5": "harga jual Kardus Pizza belum ada",
                 "Pesanan:\nPelanggan: Toko Makmur\nBarang:\nBox Nasi 5": "nama produk; jumlah",
                 "Pesanan:\nPelanggan: Toko Makmur\nBarang:\nBox Nasi; 1,5": "pcs bulat",
                 "Pesanan:\nPelanggan: Toko Makmur\nBarang:\nKotak; 5": "tidak ada",
                 "Pesanan:\nPelanggan: Toko Makmur\nTempo: lama\nBarang:\nBox Nasi; 5": "tempo",
                 "Pesanan:\nPelanggan: Toko Makmur\nTanggal: kemarin\nBarang:\nBox Nasi; 5": "tanggal",
                 "Pesanan:\nPelanggan: Toko Makmur\nBayar: tunai\nBarang:\nBox Nasi; 5": "hanya untuk jual langsung",
                 "Pesanan:\nPelanggan: Toko Makmur\nWarna: merah\nBarang:\nBox Nasi; 5": "tidak dikenal",
                 "Pesanan:\nPelanggan: Toko Makmur\nBarang:\nBox Nasi; 5\nbox nasi; 6": "dua kali"}
        for text, hint in cases.items():
            with self.subTest(hint=hint), self.assertRaisesRegex(FormError, hint):
                parse_order(text, self.store["customers"], products, date(2026, 12, 10))
        self.assertEqual(parse_order(ORDER.replace("30 hari", "2 bulan"), self.store["customers"], products,
                                     date(2026, 12, 10))["tempo"], 60)

    def test_an_order_is_saved_then_handed_over_in_parts_and_paid(self):
        (saved,) = self.text(OWNER, ORDER)
        self.assertEqual(saved, "✅ Pesanan tersimpan.\n🧾 P-0001 · Toko Makmur (Surabaya)\n"
                                "Tanggal: 10-12-2026 · tempo 30 hari (jatuh tempo 09-01-2027)\n"
                                "- Box Nasi: 2.000 pcs × Rp2.500 = Rp5.000.000\n"
                                "- Kardus Pizza: 500 pcs × Rp2.800 = Rp1.400.000\nTotal: Rp6.400.000\n"
                                "Serahkan barang: nota P-0001 ambil, atau nota P-0001 kirim. Bayar: bayar P-0001 "
                                "<jumlah>.")
        (note,) = self.text(KARYAWAN, "Nota P-1 kirim:\nBox Nasi; 1.000")[:1]
        self.assertIn("🧾 Nota N-0001 · P-0001 · Toko Makmur (Surabaya) · barang dikirim\n"
                      "- Box Nasi: 1.000 pcs → stok 500 pcs\nSisa pesanan: Box Nasi 1.000 pcs, Kardus Pizza 500 pcs",
                      note)
        (rest,) = self.text(OWNER, "nota P-0001 ambil")
        self.assertIn("- Box Nasi: 1.000 pcs → stok -500 pcs\n- Kardus Pizza: 500 pcs → stok 100 pcs\n"
                      "Sisa pesanan: tidak ada, semua sudah diserahkan.\n"
                      "⚠️ Stok Box Nasi menjadi -500 pcs: catat produksi atau update stok.", rest)
        self.assertIn("sudah diserahkan", self.text(OWNER, "nota P-1 kirim")[0])
        self.assertEqual(self.text(KARYAWAN, "bayar P-1 1.000.000"), [ONLY_PAYERS])
        (paid,) = self.text(ADMIN, "bayar P-1 4.000.000 tunai")[:1]
        self.assertIn("Rp4.000.000 (tunai)\nSudah dibayar Rp4.000.000 dari Rp6.400.000; sisa Rp2.400.000.", paid)
        (listing,) = self.text(KARYAWAN, "pesanan")
        self.assertEqual(listing.split("\n")[:2], [
            "Pesanan berjalan (1), belum lunas Rp2.400.000:",
            "- P-0001 · 10-12 · Toko Makmur · Rp6.400.000 · sisa bayar Rp2.400.000 (jatuh tempo 09-01-2027)"])
        (over,) = self.text(OWNER, "bayar P-1 3.000.000")
        self.assertIn("lunas.\n⚠️ Lebih bayar Rp600.000.", over)
        (detail,) = self.text(OWNER, "pesanan P-1")
        self.assertIn("Nota: N-0001 10-12 dikirim 1.000 pcs, N-0002 10-12 diambil 1.500 pcs", detail)
        self.assertIn("Bayar: 10-12 Rp4.000.000 tunai, 10-12 Rp3.000.000 transfer\nLunas.", detail)
        self.assertTrue(self.text(OWNER, "pesanan")[0].startswith("Semua 1 pesanan sudah diserahkan dan lunas."))

    def test_direct_sale_hands_over_and_is_paid_at_once(self):
        replies = self.app.handle(KARYAWAN, "Jual langsung:\nPelanggan: Toko Jaya (Malang)\nBarang:\nBox Nasi; 100\n"
                                            "Bayar: transfer")
        self.assertEqual([r.chat_id for r in replies], [7, 42])
        self.assertIn("Barang diambil (nota N-0001), lunas transfer Rp250.000.", replies[0].text)
        self.assertTrue(replies[1].text.startswith("ℹ️ Budi (Karyawan) mencatat jual langsung:\n🧾 P-0001"))
        self.assertEqual(self.store["payments"], [(1, Decimal(250000), "transfer", date(2026, 12, 10))])
        self.assertEqual(self.store["stock"]["p1"], 1400)
        self.assertIn("jual langsung dibayar saat itu", self.text(OWNER, "Jual langsung:\nPelanggan: Toko Makmur\n"
                                                                         "Tempo: 30 hari\nBarang:\nBox Nasi; 1")[0])

    def test_credit_limit_tempo_and_late_bills_are_warned_not_refused(self):
        self.text(OWNER, ORDER.replace("2.000", "6.000").replace("Tempo: 30 hari", "Tanggal: 01-10-2026"))
        (saved,) = self.text(OWNER, ORDER.replace("Tempo: 30 hari", "Tempo: 90"))
        self.assertIn("⚠️ Tagihan belum lunas Toko Makmur menjadi Rp22.800.000, di atas plafon Rp20.000.000.\n"
                      "⚠️ Tempo 90 hari, lebih dari 60 hari.\n"
                      "⚠️ Toko Makmur punya tagihan lewat jatuh tempo: P-0001 (Rp16.400.000).", saved)
        self.assertEqual(len(self.store["orders"]), 2)
        (customer,) = self.text(OWNER, "pesanan toko makmur")
        self.assertTrue(customer.startswith("Toko Makmur (Surabaya): 2 pesanan, belum lunas Rp22.800.000 "
                                            "(plafon Rp20.000.000)\n"))
        self.assertIn("(jatuh tempo 31-10-2026) ⚠️ lewat", customer)

    def test_cancel_only_before_notes_and_payments(self):
        self.text(OWNER, ORDER)
        self.text(OWNER, ORDER)
        self.assertEqual(self.text(KARYAWAN, "batal pesanan P-1"), [ONLY_DECIDERS])
        replies = self.app.handle(ADMIN, "batal pesanan P-1")
        self.assertEqual([r.text for r in replies], ["Pesanan P-0001 dibatalkan. Ketik pesanan untuk melihat daftar.",
                                                     "ℹ️ Ani (Admin) membatalkan pesanan P-0001 (Toko Makmur)."])
        self.assertIn("sudah dibatalkan", self.text(OWNER, "nota P-1 kirim")[0])
        self.assertIn("❌ Dibatalkan.", self.text(OWNER, "pesanan P-1")[0])
        self.text(OWNER, "nota P-2 ambil")
        self.assertIn("tidak bisa dibatalkan", self.text(OWNER, "batal pesanan P-2")[0])
        self.assertIn("tidak ada", self.text(OWNER, "pesanan P-9")[0])

    def test_bad_notes_and_payments(self):
        self.text(OWNER, ORDER)
        self.assertIn("tidak ada di pesanan", self.text(OWNER, "Nota P-1 kirim:\nTali; 1")[0])
        self.assertIn("ambil, atau nota", self.text(OWNER, "nota P-1 bawa")[0])
        self.assertIn("lebih dari sisa pesanan", self.text(OWNER, "Nota P-1 kirim:\nBox Nasi: 2.500")[0])
        self.assertIn("Tulis: bayar P-0001", self.text(OWNER, "bayar P-1 banyak")[0])
        self.assertIn("Tulis: bayar P-0001", self.text(OWNER, "bayar P-1 1.000 cek")[0])

    def test_access_and_readiness(self):
        for actor in (Actor(43, 43, "private", False), Actor(42, -100, "group", False)):
            self.assertEqual(self.text(actor, "pesanan"), ["Akses ditolak."])
        self.store["ready"] = False
        self.assertEqual(self.text(OWNER, ORDER), [NOT_READY])
        self.assertEqual(self.store["orders"], [])
        self.assertEqual(self.text(OWNER, "pesanan Toko Baru"), [NOT_READY])


    def test_kodi_and_ikat_as_on_the_daily_nota(self):
        self.store["customers"].append(("c4", "Irfan", "Daleman"))
        self.store["products"].update(p3=("Inner EF Pelangi", Decimal(30000)), p4=("Inner EF Lea", None))
        self.store["units"] = {"p3": ("kodi", None, 50)}
        form = ("Pesanan:\nPelanggan: Irfan\nTempo: 30 hari\nBarang:\nInner EF Pelangi; 40 kodi\n"
                "Inner EF Lea; 50 kd; 47.000")
        (saved, _) = self.text(ADMIN, form)
        self.assertIn("- Inner EF Pelangi: 40 kodi (800 pcs) × Rp30.000/kodi = Rp1.200.000\n"
                      "- Inner EF Lea: 50 kodi (1.000 pcs) × Rp47.000/kodi = Rp2.350.000\n"
                      "Total: Rp3.550.000", saved)
        self.assertEqual(self.store["orders"][0]["lines"],
                         [("p3", 800, Decimal(30000), "kodi", 20, Decimal(40)),
                          ("p4", 1000, Decimal(47000), "kodi", 20, Decimal(50))])
        (note,) = self.text(OWNER, "Nota P-1 kirim:\nInner EF Pelangi; 16 coli")
        self.assertIn("- Inner EF Pelangi: 800 pcs (40 kodi · 16 ikat) → stok -800 pcs", note)
        (shown,) = self.text(OWNER, "pesanan P-1")
        self.assertIn("Total: Rp3.550.000", shown)
        self.assertIn("40 kodi (800 pcs) × Rp30.000/kodi = Rp1.200.000 · diserahkan 800 pcs", shown)

    def test_lembar_and_box_are_one_piece_each(self):
        self.store["products"]["p3"] = ("Inner EF Pelangi", Decimal(30000))
        self.store["units"] = {"p3": ("kodi", None, None)}
        (saved,) = self.text(OWNER, "Pesanan:\nPelanggan: Toko Makmur\nBarang:\nInner EF Pelangi; 800 lbr\n"
                                    "Box Nasi; 120 box; 2.600")
        self.assertIn("- Inner EF Pelangi: 800 lembar × Rp1.500/lembar = Rp1.200.000\n"
                      "- Box Nasi: 120 box × Rp2.600/box = Rp312.000\nTotal: Rp1.512.000", saved)
        self.assertEqual([line[3:] for line in self.store["orders"][0]["lines"]],
                         [("lembar", 1, Decimal(800)), ("box", 1, Decimal(120))])

    def test_a_default_price_follows_the_unit_written(self):
        self.store["products"]["p3"] = ("Inner EF Pelangi", Decimal(30000))
        self.store["units"] = {"p3": ("kodi", None, 50)}
        lines = parse_order("Pesanan:\nPelanggan: Toko Makmur\nBarang:\nInner EF Pelangi; 100\nBox Nasi; 2 kodi",
                            self.store["customers"], FakeTx(self.store).products(), date(2026, 12, 10),
                            units=self.store["units"])["lines"]
        self.assertEqual([(line[1], line[2], line[3]) for line in lines],
                         [(100, Decimal(1500), "pcs"), (40, Decimal(50000), "kodi")])
        lines = parse_order("Pesanan:\nPelanggan: Toko Makmur\nBarang:\nInner EF Pelangi; 3 coli isi 40",
                            self.store["customers"], FakeTx(self.store).products(), date(2026, 12, 10),
                            units=self.store["units"])["lines"]
        self.assertEqual((lines[0][1], lines[0][2], lines[0][4]), (120, Decimal(60000), 40))
        self.store["units_ready"] = False  # before migration 0026: kept per piece
        self.text(OWNER, "Pesanan:\nPelanggan: Toko Makmur\nBarang:\nBox Nasi; 2 kodi; 40.000")
        self.assertEqual(self.store["orders"][-1]["lines"], [("p1", 40, Decimal(2000), "pcs", 1, Decimal(40))])
        with self.assertRaisesRegex(FormError, "isi ikat Box Nasi belum dicatat"):
            parse_order("Pesanan:\nPelanggan: Toko Makmur\nBarang:\nBox Nasi; 3 ikat",
                        self.store["customers"], FakeTx(self.store).products(), date(2026, 12, 10))


if __name__ == "__main__":
    unittest.main()
