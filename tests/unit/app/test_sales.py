from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
import unittest

from core.app.customer_form import input_kind as customer_input_kind
from core.app.customer_registration import Actor
from core.app.goods_receipt import operator_reference
from core.app.sales import (
    CUSTOMER_HOW, HIDE_HOW, HIDE_NOT_READY, HIDE_STALE, HOW, NO_CUSTOMERS, ONLY_OWNER_HIDE, NOT_READY, ONLY_CORRECTORS, PICK, PICK_STALE, PICK_TEXT, ONLY_DECIDERS, ONLY_PAYERS, FormError, Sales, command_kind, customers_line, find_customer,
    order_form,
    parse_order,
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
        return [(i + 1, note["mode"], note["day"], sum(n for _, n in note["lines"]))
                for i, note in enumerate(self.s["notes"]) if note["order_id"] == order_id]

    def corrections_ready(self):
        return self.s.get("corrections_ready", True)

    def customer_hiding_ready(self):
        return self.s.get("hiding_ready", True)

    def customer_has_orders(self, customer_id):
        return any(order["customer_id"] == customer_id for order in self.s["orders"])

    def hide_customer(self, customer_id, reference):
        if not any(c[0] == customer_id for c in self.s["customers"]):
            return "gone"
        if self.customer_has_orders(customer_id):
            return "orders"
        self.s["customers"] = [c for c in self.s["customers"] if c[0] != customer_id]
        self.s.setdefault("hidden", []).append((customer_id, reference))
        return None

    def customer(self, customer_id):
        i, name, city = next(c for c in self.s["customers"] if c[0] == customer_id)
        extra = self.s.setdefault("customer_data", {}).get(customer_id, {})
        return dict(customer_id=i, name=name, city=city, address=extra.get("address", "Jl. Lama 1"),
                    phone=extra.get("phone"), notes=extra.get("notes"))

    def update_customer(self, customer_id, changes, reference):
        index = next(k for k, c in enumerate(self.s["customers"]) if c[0] == customer_id)
        row = list(self.s["customers"][index])
        extra = self.s.setdefault("customer_data", {}).setdefault(customer_id, {})
        for field, (old, new) in changes.items():
            if field == "name":
                row[1] = new
            elif field == "city":
                row[2] = new
            else:
                extra[field] = new
            self.s.setdefault("changes", []).append(("customer", customer_id, field, old, new, reference))
        self.s["customers"][index] = tuple(row)
        return self.s.pop("twin", None)

    def sales_note(self, number):
        if not 0 < number <= len(self.s["notes"]):
            return None
        note = self.s["notes"][number - 1]
        return dict(note_id=number, order_id=note["order_id"], order_number=note["order_id"], mode=note["mode"],
                    note_date=note["day"])

    def sales_payment_rows(self, order_id):
        return [(k, amount, method, day) for k, (o, amount, method, day) in enumerate(self.s["payments"])
                if o == order_id]

    def set_order_date(self, order_id, old, new, reference):
        self.s["orders"][order_id - 1]["order_date"] = new
        self.s.setdefault("changes", []).append(("order_date", order_id, "date", old, new, reference))

    def set_note_date(self, note_id, old, new, reference):
        self.s["notes"][note_id - 1]["day"] = new
        self.s.setdefault("changes", []).append(("note_date", note_id, "date", old, new, reference))

    def set_payment_date(self, payment_id, old, new, reference):
        o, amount, method, _ = self.s["payments"][payment_id]
        self.s["payments"][payment_id] = (o, amount, method, new)
        self.s.setdefault("changes", []).append(("payment_date", payment_id, "date", old, new, reference))

    def sales_payments_of(self, order_id):
        return [(amount, method, day) for o, amount, method, day in self.s["payments"] if o == order_id]

    def sales_summaries(self, customer_id=None, limit=2000):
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

    def add_sales_note(self, order_id, mode, lines, reference, day=None):
        self.s["notes"].append(dict(order_id=order_id, mode=mode, lines=list(lines), day=day or date(2026, 12, 10)))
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
        done, form = self.text(OWNER, "pesanan")
        self.assertTrue(done.startswith("Semua 1 pesanan sudah diserahkan dan lunas.\n\nCatat pesanan:"))
        self.assertEqual(form, "Pesanan:\nPelanggan:\nTempo:\nBarang:\nBox Nasi;\nKardus Pizza;")

    def test_record_order_sends_the_cara_then_the_form_alone(self):
        self.assertEqual(command_kind("catat pesanan"), ("help", None))
        how = HOW + "\n\nPelanggan terdaftar: Toko Makmur (Surabaya), Toko Jaya (Malang), Toko Jaya (Kediri)."
        form = "Pesanan:\nPelanggan:\nTempo:\nBarang:\nBox Nasi;\nKardus Pizza;"
        for actor in (OWNER, ADMIN, KARYAWAN):
            self.assertEqual(self.text(actor, "Catat  Pesanan"), [how, form])
        self.assertNotIn("Pelanggan:", HOW)
        self.assertEqual(self.text(OWNER, "nota"), [how, form])
        self.assertEqual(customer_input_kind("catat pesanan"), None)

    def test_the_order_form_comes_from_the_registered_customers_and_products(self):
        self.store["customers"] = [("u1", "Pelanggan Uji A", "Kota Uji")]
        self.store["products"] = {"u1": ("Produk Uji A", Decimal(1000)), "u2": ("Produk Uji B", Decimal(2000))}
        self.store["stock"] = {"u1": 100, "u2": 100}
        how, form = self.text(OWNER, "catat pesanan")
        self.assertTrue(how.endswith("Pelanggan terdaftar: Pelanggan Uji A (Kota Uji)."))
        self.assertEqual(form, "Pesanan:\nPelanggan:\nTempo:\nBarang:\nProduk Uji A;\nProduk Uji B;")
        for name in ("Box Nasi", "Toko Makmur", "Kardus Pizza"):
            self.assertNotIn(name, how + form)
        self.store["products"]["u3"] = ("Produk Uji C", Decimal(3000))
        self.assertIn("Produk Uji C;", self.text(OWNER, "catat pesanan")[1])
        # Filled in: empty lines are skipped, "- " and "· size" copied along are ignored.
        filled = form.replace("Pelanggan:", "Pelanggan: - pelanggan uji a").replace(
            "Produk Uji A;", "- produk uji a · 20x20 cm; 10")
        self.assertIn("Produk Uji A: 10 pcs", self.text(OWNER, filled)[0])
        self.assertEqual(customers_line([]), "Belum ada pelanggan terdaftar; catat dulu dengan: catat pelanggan.")

    def test_a_long_product_list_still_fits_and_says_what_is_left_out(self):
        self.store["products"] = {f"u{i}": (f"Produk Uji {i:03d} " + "x" * 20, Decimal(1000)) for i in range(150)}
        self.store["stock"] = {f"u{i}": 100 for i in range(150)}
        how, form = self.text(OWNER, "catat pesanan")
        self.assertIn("produk lain tidak muat", how)
        filled = form.replace("Pelanggan:", "Pelanggan: Toko Makmur").replace(";", "; 1", 3)
        self.assertNotIn("tidak bisa dibaca", self.text(OWNER, filled)[0])

    def test_an_unknown_name_suggests_the_closest_registered_ones(self):
        self.store["products"] = {"u1": ("Produk Uji Batik", Decimal(1000)),
                                  "u2": ("Produk Uji Batik Putih", Decimal(1000)),
                                  "u3": ("Produk Uji Polos", Decimal(1000))}
        error, form = self.text(OWNER, "Pesanan:\nPelanggan: Toko Makmur\nBarang:\nBatik; 10")
        self.assertIn("produk \"Batik\" tidak ada. Yang mirip: Produk Uji Batik, Produk Uji Batik Putih.", error)
        self.assertTrue(form.startswith("Pesanan:\nPelanggan:"))
        (error, _) = self.text(OWNER, "Pesanan:\nPelanggan: Toko Makmr\nBarang:\nProduk Uji Polos; 10")
        self.assertIn("pelanggan \"Toko Makmr\" belum terdaftar. Yang mirip: Toko Makmur", error)
        (error, form) = self.text(OWNER, "Pesanan:\nPelanggan: Toko Makmur\nBarang:\nProduk Uji Polos;")
        self.assertIn("Barang wajib diisi", error)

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

    def test_correction_commands(self):
        self.assertEqual(command_kind("nota P-1 kirim 15-06-2026")[1]["date"], "15-06-2026")
        self.assertEqual(command_kind("Nota P-1 kirim 15-06-2026:\nBox; 1")[1]["date"], "15-06-2026")
        pay = command_kind("bayar P-1 3.550.000 transfer 15-06-2026")[1]
        self.assertEqual((pay["amount"], pay["method"], pay["date"]), ("3.550.000", "transfer", "15-06-2026"))
        pay = command_kind("bayar P-1 3.550.000 15/06/2026")[1]
        self.assertEqual((pay["amount"], pay["method"], pay["date"]), ("3.550.000", None, "15/06/2026"))
        self.assertEqual(command_kind("ubah tanggal P-0001 09-06-2026")[0], "date_order")
        self.assertEqual(command_kind("ubah tanggal pesanan P-1 09-06-2026")[0], "date_order")
        self.assertEqual(command_kind("ubah tanggal N-0001 15-06-2026")[1]["note"], "1")
        self.assertEqual(command_kind("ubah tanggal nota N-2 15-06-2026")[1]["note"], "2")
        match = command_kind("ubah tanggal bayar P-1 2 15-06-2026")[1]
        self.assertEqual((match["number"], match["index"], match["date"]), ("1", "2", "15-06-2026"))
        self.assertIsNone(command_kind("ubah tanggal bayar P-1 15-06-2026")[1]["index"])
        self.assertEqual(command_kind("ubah tanggal"), ("date_help", None))
        self.assertEqual(command_kind("pelanggan"), ("customers", None))
        self.assertEqual(command_kind("ubah pelanggan"), ("customer_help", None))
        self.assertEqual(command_kind("Ubah pelanggan Irfan (Daleman)"), ("customer_show", "Irfan (Daleman)"))
        self.assertEqual(command_kind("Ubah pelanggan Irfan (Daleman):\nAlamat: Jl. Mawar 5"),
                         ("customer_edit", "Irfan (Daleman)"))
        # The registration form must leave the edit form (it has the same labels) to sales.
        self.assertIsNone(customer_input_kind("Ubah pelanggan Irfan:\nAlamat: Jl. Mawar 5"))
        self.assertEqual(customer_input_kind("Nama: Irfan\nAlamat: Jl. Mawar 5\nKota: Daleman"), "form")

    def test_bare_ubah_pelanggan_shows_customer_buttons_and_a_press_sends_the_form(self):
        # Owner 2026-12-17: "ubah pelanggan" without a name must lead to the form.
        (reply,) = self.app.handle(OWNER, "ubah pelanggan")
        self.assertEqual(reply.text, PICK_TEXT)
        labels = [row[0][0] for row in reply.buttons]
        self.assertEqual(labels, ["Toko Makmur (Surabaya)", "Toko Jaya (Malang)", "Toko Jaya (Kediri)"])
        data = reply.buttons[2][0][1]
        self.assertRegex(data, PICK)
        hint, form = [r.text for r in self.app.press(OWNER, data)]
        self.assertIn("Salin teks berikut", hint)
        self.assertTrue(form.startswith("Ubah pelanggan Toko Jaya (Kediri):\nNama: Toko Jaya\n"))
        self.assertEqual([r.text for r in self.app.press(OWNER, data)], [PICK_STALE])  # used once

    def test_customer_buttons_are_for_owner_and_admin_only_and_their_own(self):
        self.assertEqual(self.text(KARYAWAN, "ubah pelanggan"), [ONLY_CORRECTORS])
        (reply,) = self.app.handle(ADMIN, "ubah pelanggan")
        data = reply.buttons[0][0][1]
        self.assertEqual([r.text for r in self.app.press(OWNER, data)], [PICK_STALE])  # not Ani's list
        self.assertEqual([r.text for r in self.app.press(ADMIN, data.rsplit(":", 1)[0] + ":9")], [PICK_STALE])
        self.store["members"][8] = ("karyawan", "Ani")  # role changed after the list was shown
        self.assertEqual([r.text for r in self.app.press(ADMIN, data)], [ONLY_CORRECTORS])

    def test_customer_buttons_expire_and_edge_cases(self):
        clock = [0.0]

        @contextmanager
        def transactions():
            yield FakeTx(self.store)

        app = Sales(transactions, clock=lambda: clock[0])
        (reply,) = app.handle(OWNER, "ubah pelanggan")
        clock[0] = 15 * 60 + 1
        self.assertEqual([r.text for r in app.press(OWNER, reply.buttons[0][0][1])], [PICK_STALE])
        self.store["corrections_ready"] = False
        self.assertEqual(self.text(OWNER, "ubah pelanggan"), [CUSTOMER_HOW])
        self.store["corrections_ready"] = True
        self.store["customers"] = [(f"c{i}", f"Contoh {i:02d}", "Kota") for i in range(35)]
        (reply,) = self.app.handle(OWNER, "ubah pelanggan")
        self.assertEqual(len(reply.buttons), 30)
        self.assertIn("30 dari 35", reply.text)
        self.store["customers"] = []
        self.assertEqual(self.text(OWNER, "ubah pelanggan"), [NO_CUSTOMERS])

    def test_hapus_pelanggan_asks_jalankan_then_hides(self):
        # Owner 2026-12-17 "hapus boleh": Owner only, Jalankan/Batal, only without orders.
        self.assertEqual(command_kind("hapus pelanggan"), ("customer_hide_help", None))
        self.assertEqual(command_kind("Hapus pelanggan  Toko Jaya (Malang)"), ("customer_hide", "Toko Jaya (Malang)"))
        self.assertEqual(self.text(OWNER, "hapus pelanggan"), [HIDE_HOW])
        (reply,) = self.app.handle(OWNER, "hapus pelanggan toko jaya (kediri)")
        self.assertIn("Hapus pelanggan Toko Jaya (Kediri)?", reply.text)
        self.assertEqual([label for label, _ in reply.buttons], ["✅ Jalankan", "❌ Batal"])
        self.assertEqual(len(self.store["customers"]), 3)  # nothing before Jalankan
        done = [r.text for r in self.app.press(OWNER, reply.buttons[0][1])]
        self.assertEqual(done, ["✅ Pelanggan Toko Jaya (Kediri) dihapus dari daftar."])
        self.assertEqual(self.store["hidden"], [("c3", operator_reference(42))])
        self.assertEqual([r.text for r in self.app.press(OWNER, reply.buttons[0][1])], [HIDE_STALE])  # once
        self.assertNotIn("Kediri", self.text(OWNER, "pelanggan")[0])

    def test_hapus_pelanggan_batal_admin_orders_and_not_ready(self):
        (reply,) = self.app.handle(OWNER, "hapus pelanggan Toko Makmur")
        self.assertEqual([r.text for r in self.app.press(OWNER, reply.buttons[1][1])],
                         ["Dibatalkan, tidak ada yang dihapus."])
        self.assertEqual(len(self.store["customers"]), 3)
        self.assertEqual(self.text(ADMIN, "hapus pelanggan Toko Makmur"), [ONLY_OWNER_HIDE])
        self.assertEqual(self.text(KARYAWAN, "hapus pelanggan Toko Makmur"), [ONLY_OWNER_HIDE])
        (reply,) = self.app.handle(OWNER, "hapus pelanggan Toko Makmur")
        self.assertEqual([r.text for r in self.app.press(ADMIN, reply.buttons[0][1])], [HIDE_STALE])  # not Ani's
        self.store["orders"].append({"customer_id": "c1"})  # an order made after the question
        self.assertIn("sudah punya pesanan", self.app.press(OWNER, reply.buttons[0][1])[0].text)
        self.assertIn("sudah punya pesanan", self.text(OWNER, "hapus pelanggan Toko Makmur")[0])
        self.assertIn("ada 2 pelanggan", self.text(OWNER, "hapus pelanggan Toko Jaya")[0])
        self.store["hiding_ready"] = False
        self.assertEqual(self.text(OWNER, "hapus pelanggan Toko Jaya (Malang)"), [HIDE_NOT_READY])

    def test_hapus_pelanggan_rechecks_the_owner_and_expires(self):
        clock = [0.0]

        @contextmanager
        def transactions():
            yield FakeTx(self.store)

        app = Sales(transactions, clock=lambda: clock[0])
        (reply,) = app.handle(OWNER, "hapus pelanggan Toko Makmur")
        clock[0] = 10 * 60 + 1
        self.assertEqual([r.text for r in app.press(OWNER, reply.buttons[0][1])], [HIDE_STALE])
        clock[0] = 0.0
        (reply,) = app.handle(OWNER, "hapus pelanggan Toko Makmur")
        self.store["owner"] = (99, True)  # no longer the Owner when pressing
        self.assertNotIn("dihapus dari daftar", app.press(OWNER, reply.buttons[0][1])[0].text)
        self.assertEqual(len(self.store["customers"]), 3)

    def test_customer_data_is_shown_as_a_form_and_changed(self):
        self.store["customers"].append(("c4", "Irfan", "Daleman"))
        self.store["customer_data"] = {"c4": {"address": "(alamat Irfan, minimal 5 huruf)"}}
        self.assertEqual(self.text(KARYAWAN, "ubah pelanggan Irfan"), [ONLY_CORRECTORS])
        hint, form = self.text(OWNER, "ubah pelanggan irfan")
        self.assertIn("Salin teks berikut", hint)
        self.assertEqual(form, "Ubah pelanggan Irfan (Daleman):\nNama: Irfan\n"
                               "Alamat: (alamat Irfan, minimal 5 huruf)\nKota: Daleman\nNo. Telp: \nKet: ")
        replies = self.app.handle(ADMIN, form.replace("(alamat Irfan, minimal 5 huruf)", "Jl. Mawar  5")
                                  .replace("No. Telp: ", "No. Telp: 0812-345"))
        self.assertEqual(replies[0].text, "✅ Data pelanggan diubah.\n👤 Irfan (Daleman)\n"
                                          "- Alamat: (alamat Irfan, minimal 5 huruf) → Jl. Mawar 5\n"
                                          "- No. Telp: (kosong) → 0812-345")
        self.assertEqual((replies[1].chat_id, replies[1].text.split("\n")[0]),
                         (42, "ℹ️ Ani (Admin) mengubah data pelanggan:"))
        self.assertEqual([c[2:5] for c in self.store["changes"]],
                         [("address", "(alamat Irfan, minimal 5 huruf)", "Jl. Mawar 5"),
                          ("phone", None, "0812-345")])
        self.assertIn("Tidak ada yang berubah", self.text(OWNER, "Ubah pelanggan Irfan:\nKota: Daleman")[0])
        self.assertIn("Jl. Mawar 5 → Jl. Mawar 6",  # brackets copied from the sample text are left out
                      self.text(OWNER, "Ubah pelanggan Irfan:\nAlamat: ( Jl. Mawar 6 )")[0])
        self.text(OWNER, "Ubah pelanggan Irfan:\nAlamat: Jl. Mawar 5")
        (renamed,) = self.text(OWNER, "Ubah pelanggan Irfan:\nNama: Irfan Jaya\nNo. Telp:")
        self.assertIn("👤 Irfan Jaya (Daleman)\n- Nama: Irfan → Irfan Jaya\n- No. Telp: 0812-345 → (kosong)", renamed)
        cases = {"Ubah pelanggan Irfan Jaya:\nAlamat: Jl": "Alamat minimal 5",
                 "Ubah pelanggan Irfan Jaya:\nKota:": "Kota minimal 2",
                 "Ubah pelanggan Irfan Jaya:\nNo. Telp: abc": "No. Telp hanya angka",
                 "Ubah pelanggan Irfan Jaya:\nWarna: biru": "tidak dikenal",
                 "Ubah pelanggan Irfan Jaya:\nKota: A\nKota: B": "dua kali",
                 "Ubah pelanggan Irfan Jaya:\nNama: Toko Jaya\nKota: Malang": "sudah ada pelanggan Toko Jaya",
                 "Ubah pelanggan Budi:\nKota: Malang": "belum terdaftar"}
        for text, hint in cases.items():
            with self.subTest(hint=hint):
                self.assertIn(hint, self.text(OWNER, text)[0])
        self.assertEqual(len(self.store["changes"]), 6)
        self.store["twin"] = ("Irfan Baru", "Daleman")  # registered while the change waited
        self.assertIn("sudah ada pelanggan Irfan Baru (Daleman)",
                      self.text(OWNER, "Ubah pelanggan Irfan Jaya:\nNama: Irfan Baru")[0])
        (listing,) = self.text(KARYAWAN, "pelanggan")
        self.assertTrue(listing.startswith("Pelanggan (4):\n- Toko Makmur (Surabaya)"))

    def test_days_written_with_notes_and_payments(self):
        self.text(OWNER, ORDER.replace("Tempo: 30 hari", "Tanggal: 09-06-2026"))
        (note,) = self.text(OWNER, "nota P-1 kirim 15-06-2026")
        self.assertIn("· barang dikirim · 15-06-2026\n", note)
        (paid,) = self.text(ADMIN, "bayar P-1 6.400.000 transfer 20-06-2026")[:1]
        self.assertIn("Rp6.400.000 (transfer, 20-06-2026)\nSudah dibayar", paid)
        (late,) = self.text(OWNER, "bayar P-1 1.000 01-06-2026")
        self.assertIn("⚠️ Tanggal bayar 01-06-2026 sebelum tanggal pesanan 09-06-2026", late)
        (detail,) = self.text(OWNER, "pesanan P-1")
        self.assertIn("Nota: N-0001 15-06 dikirim 2.500 pcs", detail)
        self.assertIn("Bayar: 20-06 Rp6.400.000 transfer, 01-06 Rp1.000 transfer", detail)
        self.assertIn("tidak terbaca; tulis seperti 15-06-2026.\nKirim perintahnya utuh dalam satu pesan, mis.:\n"
                      "ubah tanggal P-0001 15-06-2026", self.text(OWNER, "ubah tanggal P-1 DD-MM-YYYY")[0])
        self.assertIn("ubah tanggal N-0001 15-06-2026", self.text(OWNER, "ubah tanggal N-1 31-02-2026")[0])
        self.assertIn("ubah tanggal bayar P-0001 15-06-2026", self.text(OWNER, "ubah tanggal bayar P-1 1-13-2026")[0])
        self.assertIn("bayar P-0001 1.000 transfer 15-06-2026", self.text(OWNER, "bayar P-1 1.000 32-06-2026")[0])
        self.assertIn("nota P-0001 kirim 15-06-2026", self.text(OWNER, "nota P-1 kirim 31-06-2026")[0])
        self.store["corrections_ready"] = False
        self.assertIn("migrasi 0027", self.text(OWNER, "nota P-1 kirim 15-06-2026")[0])
        self.assertIn("migrasi 0027", self.text(OWNER, "ubah tanggal P-1 09-06-2026")[0])

    def test_days_already_recorded_are_corrected(self):
        self.text(OWNER, ORDER.replace("Tempo: 30 hari", "Tanggal: 09-06-2026"))
        self.text(OWNER, "nota P-1 kirim")
        self.text(OWNER, "bayar P-1 6.400.000 transfer")
        self.assertEqual(self.text(KARYAWAN, "ubah tanggal N-1 15-06-2026"), [ONLY_CORRECTORS])
        replies = self.app.handle(ADMIN, "ubah tanggal N-0001 15-06-2026")
        self.assertEqual(replies[0].text, "✅ Tanggal nota diubah.\n📅 Nota N-0001 · P-0001 · Toko Makmur (Surabaya): "
                                          "10-12-2026 → 15-06-2026")
        self.assertEqual(replies[1].chat_id, 42)
        (paid,) = self.text(OWNER, "ubah tanggal bayar P-1 15-06-2026")
        self.assertEqual(paid, "✅ Tanggal pembayaran diubah.\n📅 P-0001 · Toko Makmur (Surabaya): bayar "
                               "Rp6.400.000 (transfer) 10-12-2026 → 15-06-2026")
        (detail,) = self.text(OWNER, "pesanan P-1")
        self.assertIn("Nota: N-0001 15-06 dikirim 2.500 pcs\nBayar: 15-06 Rp6.400.000 transfer\nLunas.", detail)
        (moved,) = self.text(OWNER, "ubah tanggal P-1 01-07-2026")
        self.assertIn("tanggal pesanan 09-06-2026 → 01-07-2026\nJatuh tempo sekarang 31-07-2026.", moved)
        self.assertIn("sesudah hari ini", self.text(OWNER, "ubah tanggal N-1 01-01-2027")[0])
        self.text(OWNER, "bayar P-1 1.000")
        self.assertIn("punya 2 pembayaran: 1) 15-06-2026 Rp6.400.000 transfer; 2) 10-12-2026 Rp1.000 transfer",
                      self.text(OWNER, "ubah tanggal bayar P-1 15-06-2026")[0])
        self.assertIn("10-12-2026 → 16-06-2026", self.text(OWNER, "ubah tanggal bayar P-1 2 16-06-2026")[0])
        self.assertIn("Tidak ada yang berubah", self.text(OWNER, "ubah tanggal bayar P-1 2 16-06-2026")[0])
        self.assertIn("Nota N-0009 tidak ada", self.text(OWNER, "ubah tanggal N-9 16-06-2026")[0])
        self.assertEqual([c[0] for c in self.store["changes"]],
                         ["note_date", "payment_date", "order_date", "note_date", "payment_date"])

    def test_ubah_tanggal_sends_the_cara_then_the_form_alone(self):
        from core.app.sales import DATE_BAD, DATE_HOW, DATE_TEMPLATE
        # Two messages: the cara, then the empty form alone (easy to copy).
        self.assertEqual(DATE_HOW, "Ubah tanggal (Owner atau Admin). Kirim form di bawah; isi nomor dan tanggal.")
        self.assertEqual(DATE_TEMPLATE, "Ubah tanggal:\nNomor: P-7\nTanggal: 15-06-2026")
        for actor in (OWNER, ADMIN):
            for command in ("ubah tanggal", "Ubah tanggal:"):
                self.assertEqual(self.text(actor, command), [DATE_HOW, DATE_TEMPLATE])
        self.assertEqual(self.text(KARYAWAN, "ubah tanggal"), [ONLY_CORRECTORS])
        self.assertEqual(self.text(OWNER, "Ubah tanggal:\nNomor: P-1"), [DATE_BAD, DATE_TEMPLATE])
        self.assertEqual(self.text(OWNER, "Ubah tanggal:\nNomor: X-1\nTanggal: 15-06-2026"), [DATE_BAD, DATE_TEMPLATE])

    def test_the_date_form_reads_as_the_one_line_command(self):
        self.assertEqual(command_kind("Ubah tanggal:\nNomor: P-7\nTanggal: 15-06-2026")[0], "date_order")
        self.assertEqual(command_kind("Ubah tanggal:\nNomor: N-3\nTanggal: 15-06-2026")[1]["note"], "3")
        self.assertEqual(command_kind("Ubah tanggal:\nNomor: bayar P-7 2\nTanggal: 15-06-2026")[1]["index"], "2")
        self.text(OWNER, ORDER.replace("Tempo: 30 hari", "Tanggal: 09-06-2026"))
        self.text(OWNER, "nota P-1 kirim")
        (moved,) = self.text(OWNER, "Ubah tanggal:\nNomor: P-1\nTanggal: 01-07-2026")
        self.assertIn("tanggal pesanan 09-06-2026 → 01-07-2026", moved)
        replies = self.app.handle(ADMIN, "Ubah tanggal:\nNomor: N-1\nTanggal: 15-06-2026")
        self.assertTrue(replies[0].text.startswith("✅ Tanggal nota diubah."))
        self.assertEqual(self.text(KARYAWAN, "Ubah tanggal:\nNomor: N-1\nTanggal: 16-06-2026"), [ONLY_CORRECTORS])

    def test_a_direct_sale_moves_its_note_and_payment_with_its_day(self):
        self.text(OWNER, "Jual langsung:\nPelanggan: Toko Makmur\nTanggal: 09-06-2026\nBarang:\nBox Nasi; 10")
        self.assertEqual(self.store["notes"][0]["day"], date(2026, 6, 9))
        self.store["notes"][0]["day"] = date(2026, 12, 10)  # made before 0027: filled in from when it was saved
        (moved,) = self.text(OWNER, "ubah tanggal P-1 08-06-2026")
        self.assertIn("Tanggal nota dan pembayaran jual langsung ikut diubah.", moved)
        self.assertEqual((self.store["notes"][0]["day"], self.store["payments"][0][3]),
                         (date(2026, 6, 8), date(2026, 6, 8)))

    def test_a_nota_pdf_for_the_owner_and_admins_without_the_tempo(self):
        self.store["customers"].append(("c4", "Irfan", "Daleman"))
        self.store["customer_data"] = {"c4": {"address": "Jl. Mawar 5"}}
        self.store["products"].update(p3=("Inner EF Pelangi", Decimal(30000)))
        self.store["units"] = {"p3": ("kodi", None, None)}
        self.text(OWNER, "Pesanan:\nPelanggan: Irfan\nTanggal: 09-06-2026\nTempo: 30 hari\nBarang:\n"
                         "Inner EF Pelangi; 40 kodi\nBox Nasi; 100; 2.000")
        self.text(OWNER, "bayar P-1 1.000.000")
        self.assertEqual(command_kind("nota pdf P-0001")[0], "pdf")
        self.assertEqual(command_kind("cetak P-1")[0], "pdf")
        self.assertEqual(self.text(KARYAWAN, "nota pdf P-1"), ["Nota PDF hanya untuk Owner dan Admin."])
        app = Sales(self.app._transactions, letterhead=["Toko Contoh", "", "Jl. Contoh 1"])
        (document,) = app.handle(ADMIN, "nota pdf P-1")
        self.assertEqual((document.chat_id, document.filename), (8, "Nota-P-0001.pdf"))
        self.assertEqual(document.caption, "Nota P-0001 · Irfan (Daleman) · Rp1.400.000 · sisa Rp400.000. Tempo dan "
                                           "jatuh tempo tidak dicetak. Periksa dulu, lalu teruskan ke pelanggan bila "
                                           "perlu.")
        data = document.data
        self.assertTrue(data.startswith(b"%PDF-1.4") and data.endswith(b"%%EOF\n"))
        for text in (b"(Toko Contoh)", b"(Jl. Contoh 1)", b"(No. P-0001)", b"(Tanggal 09-06-2026)",
                     b"(Irfan \\(Daleman\\))", b"(Jl. Mawar 5)", b"Rp30.000/kodi", b"Rp1.200.000", b"(Rp400.000)",
                     b"(Sisa)"):
            self.assertIn(text, data)
        for text in (b"tempo", b"Tempo", b"09-07-2026"):
            self.assertNotIn(text, data)
        self.text(OWNER, "batal pesanan P-1")
        self.store["orders"].append(dict(self.store["orders"][0], order_id=2, order_number=2, cancelled_at=NOW))
        self.assertIn("sudah dibatalkan", self.text(OWNER, "nota pdf P-2")[0])


if __name__ == "__main__":
    unittest.main()
