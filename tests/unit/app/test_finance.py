from contextlib import contextmanager
from datetime import date
from decimal import Decimal
import unittest
from unittest import mock

from core.app.customer_registration import Actor
from core.app import finance_import
from core.app.finance import (CHANGES_NOT_READY, HELP_GROUPS, HOW, KEEP, NOT_READY, OWNER_ONLY, STALE, Finance,
                              FinanceError, command_kind, parse_amount, private_sentence)
from core.app.goods_receipt import operator_reference

OWNER = Actor(42, 42, "private", False)
ADMIN = Actor(8, 8, "private", False)
KARYAWAN = Actor(7, 7, "private", False)
TODAY = date(2026, 12, 11)
CATEGORIES = [(1, "bahan baku", "usaha"), (2, "listrik", "usaha"), (3, "lain-lain", "usaha"),
              (4, "penjualan", "usaha")]


def category_id(name):
    return next(row[0] for row in CATEGORIES if row[1] == name)


def lain_lain_id():
    return category_id("lain-lain")


class FakeTx:
    def __init__(self, s):
        self.s = s

    def owner(self):
        return self.s["owner"]

    def active_member(self, user_id):
        return self.s["members"].get(user_id)

    def finance_ready(self):
        return self.s["ready"]

    def finance_wallets(self, include_closed=False):
        return [tuple(w) for w in self.s["wallets"]]

    def sales_payments_between(self, start, end):
        return self.s.get("report", {}).get("sales", [])

    def purchase_total(self, start, end):
        return self.s.get("report", {}).get("receipts", 0)

    def product_purchases_between(self, start, end):
        return self.s.get("report", {}).get("products", 0)

    def finance_expenses_between(self, start, end):
        return self.s.get("report", {}).get("expenses", 0)

    def finance_uncategorized_between(self, start, end):
        return self.s.get("report", {}).get("uncategorized", 0)

    def finance_usaha_totals(self, start, end):
        return self.s.get("report", {}).get("usaha", [])

    def finance_balances(self):
        out = {}
        for wallet_id, _, _, opening, _, method in self.s["wallets"]:
            total = opening + (self.s["sales"].get(method, 0) if method else 0)
            for e in self.s["entries"]:
                if e["cancelled"]:
                    continue
                if e["wallet_id"] == wallet_id:
                    total += e["amount"] if e["kind"] == "IN" else -e["amount"]
                if e["to_wallet_id"] == wallet_id:
                    total += e["amount"]
            out[wallet_id] = total
        return out

    def finance_totals(self, start, end):
        if "bank" in self.s.get("report", {}):
            return self.s["report"]["bank"]
        sides = {c[0]: c[2] for c in self.s["categories"]}
        sums = {}
        for e in self.s["entries"]:
            if not e["cancelled"] and e["kind"] != "TRANSFER" and start <= e["day"] < end:
                key = (e["wallet_id"], sides[e["category_id"]], e["kind"])
                sums[key] = sums.get(key, 0) + e["amount"]
        return [key + (value,) for key, value in sums.items()]

    def finance_sales_totals(self, start, end):
        return list(self.s["sales"].items())

    def add_finance_wallet(self, name, kind, opening, opened_on, reference):
        wallet_id = len(self.s["wallets"]) + 1
        self.s["wallets"].append([wallet_id, name, kind, opening, opened_on, None])
        return wallet_id

    def set_finance_sales_wallet(self, method, wallet_id):
        for w in self.s["wallets"]:
            if w[5] == method:
                w[5] = None
            if w[0] == wallet_id:
                w[5] = method

    def finance_categories(self):
        return [c for c in self.s["categories"] if c[2] == "usaha"]

    def add_finance_category(self, name, side):
        self.s["categories"].append((len(self.s["categories"]) + 1, name, side))

    def add_finance_entry(self, kind, amount, day, wallet_id, to_wallet_id, category_id, note, reference):
        number = len(self.s["entries"]) + 1
        self.s["entries"].append(dict(number=number, kind=kind, amount=amount, day=day, wallet_id=wallet_id,
                                      to_wallet_id=to_wallet_id, category_id=category_id, note=note,
                                      reference=reference, cancelled=False))
        return number

    def finance_entries(self, wallet_ids, limit):
        cats = {c[0]: c for c in self.s["categories"]}
        rows = [e for e in self.s["entries"] if not e["cancelled"] and e["wallet_id"] in wallet_ids
                and (e["to_wallet_id"] is None or e["to_wallet_id"] in wallet_ids)]
        rows.sort(key=lambda e: (e["day"], e["number"]), reverse=True)
        return [(e["number"], e["kind"], e["amount"], e["day"], e["wallet_id"], e["to_wallet_id"], "usaha",
                 cats[e["category_id"]][1] if e["category_id"] else None, e["note"]) for e in rows[:limit]]

    def finance_entry(self, number):
        cats = {c[0]: c for c in self.s["categories"]}
        for e in self.s["entries"]:
            if e["number"] == number:
                return dict(entry_id=number, amount=e["amount"], entry_date=e["day"], wallet_id=e["wallet_id"],
                            to_wallet_id=e["to_wallet_id"], cancelled=e["cancelled"],
                            source=e.get("source", "manual"),
                            side="usaha" if e["category_id"] else None, kind=e["kind"], note=e["note"],
                            category=cats[e["category_id"]][1] if e["category_id"] else None)
        return None

    def cancel_finance_entry(self, entry_id, reference):
        self.s["entries"][entry_id - 1]["cancelled"] = True

    def finance_uncategorized_imports(self, limit):
        cats = {c[0]: c for c in self.s["categories"]}
        rows = [e for e in self.s["entries"] if not e["cancelled"] and e.get("source") == "import"
                and cats[e["category_id"]][1] == "lain-lain"]
        rows.sort(key=lambda e: (e["day"], e["number"]), reverse=True)
        return [(e["number"], e["kind"], e["amount"], e["day"], e["note"], len(rows)) for e in rows[:limit]]

    def finance_category_habits(self, limit=5000):
        return list(self.s.get("habits", ()))

    # Utang (0037): kept in the same store.

    def debts_ready(self):
        return "debts" in self.s

    def suppliers(self):
        return list(self.s.get("suppliers", ()))

    def debts(self):
        return [dict(d) for d in self.s["debts"] if not d["cancelled"]]

    def debt_entries(self):
        live = {d["debt_id"] for d in self.s["debts"] if not d["cancelled"]}
        return [dict(e) for e in self.s["debt_entries"] if not e["cancelled"] and e["debt_id"] in live]

    def add_debt(self, name, kind, principal, installment, installments, due_day, due_date, started_on, reference):
        debt_id = len(self.s["debts"]) + 1
        self.s["debts"].append(dict(debt_id=debt_id, name=name, kind=kind, principal=principal,
                                    installment=installment, installments=installments, due_day=due_day,
                                    due_date=due_date, started_on=started_on, cancelled=False))
        return debt_id

    def add_debt_entry(self, debt_id, kind, day, amount, principal, interest, regular, wallet_id, principal_entry,
                       interest_entry, due_date, reference):
        entry_id = len(self.s["debt_entries"]) + 1
        self.s["debt_entries"].append(dict(entry_id=entry_id, debt_id=debt_id, kind=kind, entry_date=day,
                                           amount=amount, principal_part=principal, interest_part=interest,
                                           regular=regular, wallet_id=wallet_id, principal_entry=principal_entry,
                                           interest_entry=interest_entry, due_date=due_date, cancelled=False))
        return entry_id

    def debt_entry(self, number):
        if not 0 < number <= len(self.s["debt_entries"]):
            return None
        e = self.s["debt_entries"][number - 1]
        debt = self.s["debts"][e["debt_id"] - 1]
        return dict(e, name=debt["name"], cancelled=e["cancelled"] or debt["cancelled"])

    def cancel_debt_entry(self, number, reference):
        self.s["debt_entries"][number - 1]["cancelled"] = True

    def cancel_debt(self, debt_id, reference):
        self.s["debts"][debt_id - 1]["cancelled"] = True

    def debt_entry_of(self, number):
        for e in self.s.get("debt_entries", ()):
            if not e["cancelled"] and number in (e["principal_entry"], e["interest_entry"]):
                return e["entry_id"]
        return None

    def set_finance_entry_category(self, number, category_id, reference):
        entry = self.s["entries"][number - 1]
        if entry["cancelled"] or entry.get("source") != "import":
            return False
        entry["category_id"] = category_id
        entry["category_reference"] = reference
        return True


class FinanceTests(unittest.TestCase):
    def setUp(self):
        self.store = {"owner": (42, True), "ready": True, "members": {7: ("karyawan", "Budi"), 8: ("admin", "Ani")},
                      "wallets": [], "categories": list(CATEGORIES), "entries": [], "sales": {}}

        @contextmanager
        def transactions():
            yield FakeTx(self.store)

        self.app = Finance(transactions, today=lambda: TODAY)

    def say(self, actor, text):
        return [reply.text for reply in self.app.handle(actor, text)]

    def wallets(self):
        self.say(OWNER, "buat dompet Kas Toko usaha 1,5jt")
        self.say(OWNER, "buat dompet BCA campuran 20.000.000 tgl 01-12-2026")

    def test_commands(self):
        for text, kind in (("Keuangan", "help"), (" dompet ", "wallets"), ("kategori", "categories"),
                           ("catatan  uang", "recent"), ("buat dompet Kas usaha", "new_wallet"),
                           ("dompet tunai Kas", "sales_wallet"), ("tambah kategori usaha sablon", "new_category"),
                           ("batal uang K-3", "cancel"), ("keluar 850rb listrik", "entry"),
                           ("Masuk Rp2.000.000", "entry"), ("pindah 5jt dari A ke B", "move")):
            with self.subTest(text=text):
                self.assertEqual(command_kind(text), kind)
        for text in ("keluar", "masuk barang", "catat barang masuk", "dompetku", "pindah dompet", None, "",
                     "keluar 5rb\nlagi"):
            with self.subTest(text=text):
                self.assertIsNone(command_kind(text))

    def test_neraca_is_for_the_owner_only(self):
        self.assertEqual(command_kind("Neraca"), "balance_sheet")
        self.assertIsNone(command_kind("neraca lama"))
        self.assertEqual(self.say(ADMIN, "neraca"), [OWNER_ONLY])
        from core.app import balance_sheet
        with mock.patch.object(balance_sheet, "build", return_value="lembar") as build, \
                mock.patch.object(balance_sheet, "text", return_value="⚖️ Neraca uji") as text:
            self.assertEqual(self.say(OWNER, "neraca"), ["⚖️ Neraca uji"])
        build.assert_called_once()
        self.assertEqual(build.call_args.args[1], TODAY)
        text.assert_called_once_with("lembar")

    def test_help_is_one_line_per_command_in_groups(self):
        (text,) = self.say(OWNER, "keuangan")
        self.assertEqual(text, HOW)
        self.assertEqual([title for title, _ in HELP_GROUPS],
                         ["👛 Lihat saldo", "✍️ Catat uang", "🔁 Pindah dompet", "📊 Laporan (Owner)", "💳 Utang (Owner)",
                          "🏷️ Kategori",
                          "📥 Impor (Owner)"])
        for title, lines in HELP_GROUPS:
            self.assertIn(title + "\n" + "\n".join("- " + line for line in lines), text)
        # Every line starts with a command the bot understands (made-up values in the gaps).
        fill = {"<nama>": "Kas Uji", "<usaha|campuran>": "usaha", "<saldo awal>": "1jt", "<jumlah>": "10rb",
                "<keterangan>": "uji", "<dompet>": "Kas Uji", "<supplier>": "Supplier Uji"}
        for _, lines in HELP_GROUPS:
            for line in lines:
                for command in line.split(":")[0].split(",")[0].split(" / "):
                    command = command.split(" (")[0].strip()
                    for gap, value in fill.items():
                        command = command.replace(gap, value)
                    with self.subTest(command=command):
                        self.assertTrue(command_kind(command) or finance_import.command_kind(command), command)
        self.assertEqual(self.say(ADMIN, "keuangan"), [HOW])

    def test_amounts(self):
        for raw, value in (("850rb", 850_000), ("850 rb", 850_000), ("1,5jt", 1_500_000), ("1.5 juta", 1_500_000),
                           ("2 juta", 2_000_000), ("Rp2.000.000", 2_000_000), ("850000", 850_000),
                           ("2.500rb", 2_500_000), ("15k", 15_000), ("1,25jt", 1_250_000), ("rp 50.000", 50_000)):
            with self.subTest(raw=raw):
                self.assertEqual(parse_amount(raw), Decimal(value))
        for raw in ("0", "1,5", "abc", "1.2.3jt", "1,2345jt", "20000000000"):
            with self.subTest(raw=raw), self.assertRaises(FinanceError):
                parse_amount(raw)

    def test_money_talk_stays_local(self):
        self.assertTrue(private_sentence("berapa saldo BCA saya"))
        self.assertTrue(private_sentence("Sudah bayar 850rb buat bahan baku?"))
        self.assertTrue(private_sentence("kemarin habis Rp2.000.000"))
        self.assertFalse(private_sentence("stok kardus pizza berapa"))
        self.assertFalse(private_sentence(None))

    def test_wallets_are_made_by_the_owner_only_and_only_business_kinds(self):
        (made,) = self.say(OWNER, "buat dompet Kas Toko usaha 1,5jt")
        self.assertIn("✅ Dompet Kas Toko (usaha) dibuat, saldo awal Rp1.500.000 per 11-12-2026.", made)
        self.assertIn("Admin ikut melihat", made)
        self.assertIn("sudah ada", self.say(OWNER, "buat dompet kas toko campuran")[0])
        self.assertEqual(self.say(ADMIN, "buat dompet Kas 2 usaha"), [OWNER_ONLY])
        self.assertEqual(self.say(KARYAWAN, "dompet"), ["Akses ditolak."])
        self.assertIn("tulis buat dompet", self.say(OWNER, "buat dompet Dompet Saya pribadi 1rb")[0])
        self.assertIn("tulis buat dompet", self.say(OWNER, "buat dompet BCA")[0])
        (made,) = self.say(OWNER, "buat dompet BCA campuran saldo awal 20jt tgl 01-12-2026")
        self.assertIn("saldo awal Rp20.000.000 per 01-12-2026.\nHanya Owner yang melihat", made)
        self.assertIn("saldo awal Rp0", self.say(OWNER, "buat dompet Laci usaha 0")[0])

    def test_entries_balances_and_categories(self):
        self.wallets()
        (out,) = self.say(OWNER, "keluar 850rb bayar listrik bulan ini dari kas toko")
        self.assertIn("✅ K-1 tercatat: Uang keluar Rp850.000 · listrik (usaha) · Kas Toko · 11-12-2026\n"
                      "Keterangan: bayar listrik bulan ini\nSaldo Kas Toko: Rp650.000", out)
        (out,) = self.say(OWNER, "keluar 50rb sumbangan dari BCA")
        self.assertIn("lain-lain (usaha)", out)
        self.assertIn("Kategori tidak dikenali", out)
        (out,) = self.say(OWNER, "masuk 2jt modal ke BCA")
        self.assertIn("Uang masuk Rp2.000.000 · lain-lain (usaha)", out)
        self.assertIn("tulis dompetnya di akhir", self.say(OWNER, "keluar 10rb listrik")[0])
        (out,) = self.say(OWNER, "pindah 1jt dari BCA ke Kas Toko")
        self.assertIn("Pindah Rp1.000.000 dari BCA ke Kas Toko", out)
        self.assertIn("Kas Toko: Rp1.650.000", out)
        (summary,) = self.say(OWNER, "dompet")
        self.assertIn("- Kas Toko (usaha): Rp1.650.000\n- BCA (campuran): Rp20.950.000\nJumlah: Rp22.600.000",
                      summary)
        self.assertIn("Bulan ini (Desember 2026):\n- Usaha masuk Rp2.000.000, keluar Rp900.000", summary)
        self.assertNotIn("Pribadi", summary)
        self.assertIn("Pembayaran pesanan tunai dan transfer belum masuk dompet", summary)
        (recent,) = self.say(OWNER, "catatan uang")
        self.assertIn("K-2 · 11-12 · keluar Rp50.000 · lain-lain · BCA · sumbangan", recent)
        self.assertNotIn("K-5 ·", recent)
        self.assertEqual(self.store["entries"][0]["reference"], operator_reference(42))

    def test_negative_balance_is_warned_not_refused(self):
        self.wallets()
        (out,) = self.say(OWNER, "keluar 1,6jt listrik dari Kas Toko")
        self.assertIn("✅ K-1 tercatat", out)
        self.assertIn("Saldo Kas Toko: -Rp100.000", out)
        self.assertIn("jadi minus", out)

    def test_sales_payments_go_to_the_chosen_wallet(self):
        self.wallets()
        self.store["sales"] = {"transfer": Decimal(3_550_000)}
        (set_,) = self.say(OWNER, "dompet transfer BCA")
        self.assertIn("✅ Pembayaran pesanan transfer masuk ke dompet BCA, mulai 01-12-2026", set_)
        self.say(OWNER, "dompet tunai Kas Toko")
        (summary,) = self.say(OWNER, "dompet")
        self.assertIn("- BCA (campuran): Rp23.550.000 · terima bayar transfer", summary)
        self.assertIn("Usaha masuk Rp3.550.000 (pembayaran pesanan Rp3.550.000)", summary)
        self.assertNotIn("belum masuk dompet", summary)
        self.assertIn("jangan dicatat dua kali", self.say(OWNER, "masuk 1jt penjualan ke BCA")[0])

    def test_admin_sees_business_wallets_and_owner_is_told(self):
        self.wallets()
        replies = self.app.handle(ADMIN, "keluar 200rb makan siang tukang dari kas")
        self.assertIn("lain-lain (usaha) · Kas Toko", replies[0].text)
        self.assertEqual(replies[1].chat_id, 42)
        self.assertIn("ℹ️ Ani (Admin) keuangan: K-1 Uang keluar Rp200.000", replies[1].text)
        (summary,) = self.say(ADMIN, "dompet")
        self.assertIn("- Kas Toko (usaha): Rp1.300.000", summary)
        self.assertNotIn("BCA", summary)
        (recent,) = self.say(ADMIN, "catatan uang")
        self.assertIn("K-1 ·", recent)
        self.assertIn("dompet \"BCA\" tidak ada", self.say(ADMIN, "pindah 1jt dari BCA ke Kas Toko")[0])
        self.assertIn("catatan K-2 tidak ada", self.say(ADMIN, "batal uang K-2")[0])
        self.assertEqual(self.say(ADMIN, "tambah kategori usaha sablon"), [OWNER_ONLY])

    def test_cancel(self):
        self.wallets()
        self.say(OWNER, "keluar 850rb listrik dari Kas Toko")
        (done,) = self.say(OWNER, "batal uang k-1")
        self.assertIn("✅ K-1 (Rp850.000, 11-12-2026) dibatalkan", done)
        self.assertIn("sudah dibatalkan", self.say(OWNER, "batal uang K-1")[0])
        self.assertIn("catatan K-9 tidak ada", self.say(OWNER, "batal uang K-9")[0])
        self.assertIn("- Kas Toko (usaha): Rp1.500.000", self.say(OWNER, "dompet")[0])

    def test_categories_and_warnings(self):
        self.wallets()
        self.assertIn("✅ Kategori sablon (usaha)", self.say(OWNER, "tambah kategori usaha Sablon")[0])
        self.assertIn("sablon (usaha)", self.say(OWNER, "keluar 1jt sablon kardus dari kas toko")[0])
        self.assertIn("sudah ada", self.say(OWNER, "tambah kategori usaha sablon")[0])
        self.assertIn("Tanggal sebelum dompet dibuka", self.say(OWNER, "keluar 1rb listrik dari BCA tgl 30-11-2026")[0])
        self.assertIn("masa depan", self.say(OWNER, "masuk 1rb ke BCA tgl 30-12-2026")[0])
        self.assertIn("tanggal \"31-02-2026\" tidak terbaca", self.say(OWNER, "masuk 1rb ke BCA tgl 31-02-2026")[0])
        self.assertIn("dompet asal dan tujuan sama", self.say(OWNER, "pindah 1rb dari BCA ke bca")[0])
        self.assertIn("- Usaha: bahan baku, listrik, lain-lain, penjualan", self.say(OWNER, "kategori")[0])

    def test_punctuation_and_unknown_wallet(self):
        self.say(OWNER, "buat dompet Kas Toko usaha 1,5jt")
        # A wallet named but unknown is refused, even with a single wallet.
        self.assertIn("dompet \"BCA\" tidak ada", self.say(OWNER, "keluar 850rb listrik dari BCA")[0])
        self.assertEqual(self.store["entries"], [])
        self.assertIn("listrik (usaha)", self.say(OWNER, "keluar 850rb listrik, bayar tagihan")[0])
        self.assertIn("Kas Toko", self.say(OWNER, "dompet")[0])
        for _ in range(40):
            self.say(OWNER, "keluar 1rb bahan baku dari Kas Toko")
        (recent,) = self.say(ADMIN, "catatan uang")
        self.assertIn("K-41 ·", recent)
        self.assertNotIn("K-25 ·", recent)  # the list shows 15 newest

    def test_not_ready_and_no_wallets(self):
        self.assertIn("Belum ada dompet", self.say(OWNER, "dompet")[0])
        self.assertIn("belum ada dompet", self.say(OWNER, "keluar 1rb listrik")[0])
        self.store["ready"] = False
        self.assertEqual(self.say(OWNER, "dompet"), [NOT_READY])
        self.assertEqual(self.say(Actor(42, -5, "group", False), "dompet"), ["Akses ditolak."])
        self.assertIsNone(self.app.handle(OWNER, "stok"))


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.store = {"owner": (42, True), "ready": True,
                      "members": {8: ("admin", "Ani")},
                      "wallets": [(1, "BCA", "campuran", 0, date(2026, 1, 1), None)],
                      "categories": list(CATEGORIES), "entries": [], "sales": {},
                      "report": {"sales": [("tunai", 3_000_000, 2), ("transfer", 7_000_000, 3)],
                                 "receipts": 4_000_000, "products": 1_000_000, "expenses": 2_500_000, "uncategorized": 700_000,
                                 "usaha": [("bahan baku", "OUT", 6_500_000)],
                                 "bank": [(1, "usaha", "IN", 12_000_000), (1, "usaha", "OUT", 9_000_000)]}}

        @contextmanager
        def transactions():
            yield FakeTx(self.store)

        self.app = Finance(transactions, today=lambda: TODAY)

    def test_the_report_is_a_yearly_estimate_counting_each_sale_and_purchase_once(self):
        self.assertEqual(command_kind("laporan keuangan 2026"), "report")
        text = self.app.handle(OWNER, "laporan keuangan 2026")[0].text
        self.assertIn("Laporan usaha 2026", text)
        self.assertIn("Penjualan (pembayaran pesanan): Rp10.000.000", text)
        self.assertIn("Pembelian bahan (barang masuk): Rp4.000.000", text)
        self.assertIn("Pembelian produk jadi: Rp1.000.000", text)
        self.assertIn("Biaya usaha (tanpa bahan baku, modal, dan lain-lain): Rp2.500.000", text)
        self.assertIn("Belum dikategorikan (lain-lain, tercatat, tidak masuk laba): Rp700.000", text)
        self.assertIn("Laba perkiraan: Rp2.500.000", text)
        self.assertIn("Transfer ke supplier tanpa barang masuk (perkiraan, perlu dicek, tidak masuk laba): "
                      "Rp2.500.000", text)
        self.assertIn("masuk Rp12.000.000, keluar Rp9.000.000", text)

    def test_the_report_is_owner_only(self):
        self.assertEqual([reply.text for reply in self.app.handle(ADMIN, "laporan keuangan 2026")], [OWNER_ONLY])

    def test_the_year_defaults_to_this_year(self):
        self.assertIn("Laporan usaha 2026", self.app.handle(OWNER, "laporan keuangan")[0].text)


class CashFlowTests(unittest.TestCase):
    def setUp(self):
        self.store = {"owner": (42, True), "ready": True,
                      "members": {8: ("admin", "Ani")},
                      "wallets": [(1, "BCA", "campuran", 0, date(2026, 1, 1), None)],
                      "categories": list(CATEGORIES), "entries": [], "sales": {},
                      "report": {"sales": [("tunai", 3_000_000, 2), ("transfer", 7_000_000, 3)],
                                 "receipts": 4_000_000, "products": 1_000_000, "expenses": 2_500_000,
                                 "uncategorized": 700_000,
                                 "usaha": [("penjualan", "IN", 9_000_000), ("modal", "IN", 5_000_000),
                                           ("bahan baku", "OUT", 6_500_000),
                                           ("modal", "OUT", 1_000_000), ("lain-lain", "IN", 300_000),
                                           ("lain-lain", "OUT", 700_000),
                                           ("sewa", "IN", 200_000)],
                                 "bank": [(1, "usaha", "IN", 12_000_000), (1, "usaha", "OUT", 9_000_000)]}}

        @contextmanager
        def transactions():
            yield FakeTx(self.store)

        self.app = Finance(transactions, today=lambda: TODAY)

    def test_cash_flow_counts_each_sale_and_purchase_once_and_keeps_capital_apart(self):
        self.assertEqual(command_kind("arus kas 2026"), "cashflow")
        text = self.app.handle(OWNER, "arus kas 2026")[0].text
        self.assertIn("Arus kas usaha 2026", text)
        self.assertIn("Masuk dari penjualan (pembayaran pesanan): Rp10.000.000", text)
        self.assertIn("Masuk lain usaha: Rp200.000", text)
        self.assertIn("Keluar untuk pembelian bahan (barang masuk): Rp4.000.000", text)
        self.assertIn("Arus kas usaha bersih (sudah termasuk transfer supplier yang perlu dicek): Rp200.000", text)
        self.assertIn("Modal masuk Rp5.000.000, modal keluar Rp1.000.000", text)
        self.assertIn("Belum dikategorikan: masuk Rp300.000, keluar Rp700.000", text)
        self.assertIn("Transfer ke supplier tanpa barang masuk (perkiraan, perlu dicek): Rp2.500.000", text)
        self.assertIn("masuk Rp12.000.000, keluar Rp9.000.000", text)

    def test_cash_flow_is_owner_only_and_the_year_defaults_to_this_year(self):
        self.assertEqual([reply.text for reply in self.app.handle(ADMIN, "arus kas 2026")], [OWNER_ONLY])
        self.assertIn("Arus kas usaha 2026", self.app.handle(OWNER, "arus kas")[0].text)


class ProfitLossTests(unittest.TestCase):
    def setUp(self):
        self.store = {"owner": (42, True), "ready": True,
                      "members": {8: ("admin", "Ani")},
                      "wallets": [(1, "BCA", "campuran", 0, date(2026, 1, 1), None)],
                      "categories": list(CATEGORIES), "entries": [], "sales": {},
                      "report": {"sales": [("tunai", 3_000_000, 2), ("transfer", 7_000_000, 3)],
                                 "receipts": 4_000_000, "products": 1_000_000,
                                 "usaha": [("penjualan", "IN", 9_000_000), ("listrik", "OUT", 1_000_000),
                                           ("gaji", "OUT", 1_500_000), ("modal", "OUT", 800_000),
                                           ("lain-lain", "OUT", 700_000), ("bahan baku", "OUT", 6_500_000)]}}

        @contextmanager
        def transactions():
            yield FakeTx(self.store)

        self.app = Finance(transactions, today=lambda: TODAY)

    def test_profit_and_loss_lists_each_expense_category_and_keeps_the_same_profit(self):
        self.assertEqual(command_kind("laba rugi 2026"), "profit_loss")
        text = self.app.handle(OWNER, "laba rugi 2026")[0].text
        self.assertIn("Laba rugi usaha 2026 (per tahun)", text)
        self.assertIn("Pendapatan penjualan (pembayaran pesanan): Rp10.000.000", text)
        self.assertIn("Laba kotor: Rp5.000.000", text)
        self.assertLess(text.index("  gaji: Rp1.500.000"), text.index("  listrik: Rp1.000.000"))
        self.assertNotIn("modal:", text)
        self.assertIn("Jumlah biaya usaha: Rp2.500.000", text)
        self.assertIn("Laba bersih perkiraan: Rp2.500.000", text)
        self.assertIn("belum dikategorikan Rp700.000", text)
        self.assertIn("transfer ke supplier tanpa barang masuk (perkiraan) Rp2.500.000", text)

    def test_profit_and_loss_is_owner_only_and_the_year_defaults_to_this_year(self):
        self.assertEqual([reply.text for reply in self.app.handle(ADMIN, "laba rugi 2026")], [OWNER_ONLY])
        self.assertIn("Laba rugi usaha 2026", self.app.handle(OWNER, "laba rugi")[0].text)


class RecategorizeTests(unittest.TestCase):
    def setUp(self):
        self.store = {"owner": (42, True), "ready": True, "members": {8: ("admin", "Ani")},
                      "wallets": [(1, "BCA", "campuran", 0, date(2026, 1, 1), None)],
                      "categories": list(CATEGORIES), "sales": {},
                      "entries": [dict(number=1, kind="OUT", amount=850_000, day=TODAY, wallet_id=1,
                                       to_wallet_id=None, category_id=lain_lain_id(), note="PLN",
                                       reference="imp", cancelled=False, source="import"),
                                  dict(number=2, kind="OUT", amount=100_000, day=TODAY, wallet_id=1,
                                       to_wallet_id=None, category_id=lain_lain_id(), note="ketikan",
                                       reference="x", cancelled=False, source="manual")]}

        @contextmanager
        def transactions():
            yield FakeTx(self.store)

        self.app = Finance(transactions, today=lambda: TODAY)

    def test_an_imported_entry_changes_category_in_place_and_keeps_its_number(self):
        self.assertEqual(command_kind("ubah kategori K-1 listrik"), "recategorize")
        text = self.app.handle(OWNER, "ubah kategori K-1 listrik")[0].text
        self.assertIn("pindah ke kategori listrik", text)
        self.assertIn("Nomornya tetap K-1", text)
        self.assertFalse(self.store["entries"][0]["cancelled"])
        self.assertEqual(self.store["entries"][0]["category_id"], category_id("listrik"))
        self.assertEqual(self.store["entries"][0]["note"], "PLN")
        self.assertEqual(len(self.store["entries"]), 2)

    def test_manual_entries_and_unknown_category_or_entry_are_refused(self):
        self.assertIn("K-2 bukan catatan impor", self.app.handle(OWNER, "ubah kategori K-2 listrik")[0].text)
        self.assertEqual(self.store["entries"][1]["category_id"], lain_lain_id())
        self.assertIn("kategori xyz (usaha) tidak ada", self.app.handle(OWNER, "ubah kategori K-1 xyz")[0].text)
        self.assertIn("catatan K-9 tidak ada", self.app.handle(OWNER, "ubah kategori K-9 listrik")[0].text)

    def test_only_the_owner_can_change_a_category(self):
        self.assertEqual([reply.text for reply in self.app.handle(ADMIN, "ubah kategori K-1 listrik")], [OWNER_ONLY])
        self.assertEqual(self.store["entries"][0]["category_id"], lain_lain_id())


class UncategorizedTests(unittest.TestCase):
    def setUp(self):
        self.store = {"owner": (42, True), "ready": True, "members": {8: ("admin", "Ani")},
                      "wallets": [(1, "BCA", "campuran", 0, date(2026, 1, 1), None)],
                      "categories": list(CATEGORIES), "sales": {},
                      "entries": [dict(number=1, kind="OUT", amount=850_000, day=date(2026, 1, 5), wallet_id=1,
                                       to_wallet_id=None, category_id=lain_lain_id(), note="PLN MOBILE",
                                       reference="imp", cancelled=False, source="import"),
                                  dict(number=2, kind="OUT", amount=100_000, day=TODAY, wallet_id=1,
                                       to_wallet_id=None, category_id=lain_lain_id(), note="ketikan",
                                       reference="x", cancelled=False, source="manual"),
                                  dict(number=3, kind="OUT", amount=400_000, day=date(2026, 2, 3), wallet_id=1,
                                       to_wallet_id=None, category_id=category_id("listrik"), note="sudah",
                                       reference="imp", cancelled=False, source="import")]}

        @contextmanager
        def transactions():
            yield FakeTx(self.store)

        self.app = Finance(transactions, today=lambda: TODAY)

    def test_lists_uncategorized_imports_with_their_numbers(self):
        self.assertEqual(command_kind("belum dikategorikan"), "uncategorized")
        text = self.app.handle(OWNER, "belum dikategorikan")[0].text
        self.assertIn("Belum dikategorikan: 1 catatan impor.", text)
        self.assertIn("K-1 05-01-2026 keluar Rp850.000 PLN MOBILE", text)
        self.assertNotIn("K-2", text)
        self.assertNotIn("K-3", text)
        self.assertIn("ubah kategori K-<nomor> <kategori>", text)

    def test_the_usual_category_is_suggested_from_earlier_records(self):
        # Ingatan M3c: "PLN MOBILE" went to listrik twice before (bank words and numbers do not count).
        self.store["habits"] = [("OUT", "TRSF E-BANKING DB 0101 PLN MOBILE", "listrik"),
                                ("OUT", "PLN MOBILE 1234", "listrik"),
                                ("IN", "PLN MOBILE", "penjualan")]
        text = self.app.handle(OWNER, "belum dikategorikan")[0].text
        self.assertIn("K-1 05-01-2026 keluar Rp850.000 PLN MOBILE\n   ↳ biasanya listrik: ubah kategori K-1 listrik",
                      text)
        self.assertIn("🧠 1 saran", text)
        self.store["habits"] = [("OUT", "PLN MOBILE", "listrik")]  # once is not a habit
        self.assertNotIn("biasanya", self.app.handle(OWNER, "belum dikategorikan")[0].text)

    def test_listing_is_owner_only_and_empty_is_said(self):
        self.assertEqual([reply.text for reply in self.app.handle(ADMIN, "belum dikategorikan")], [OWNER_ONLY])
        self.store["entries"][0]["category_id"] = category_id("listrik")
        self.assertEqual(self.app.handle(OWNER, "belum dikategorikan")[0].text,
                         "Tidak ada catatan impor yang belum dikategorikan.")



class MenuTx(FakeTx):
    """FakeTx with migration 0034: wallets renamed and closed."""

    def finance_wallet_changes_ready(self):
        return self.s.get("changes_ready", True)

    def finance_wallets(self, include_closed=False):
        closed = self.s.setdefault("closed", set())
        return [tuple(w) for w in self.s["wallets"] if include_closed or w[0] not in closed]

    def rename_finance_wallet(self, wallet_id, name, reference):
        wallet = next(w for w in self.s["wallets"] if w[0] == wallet_id)
        wallet[1] = name
        return True

    def close_finance_wallet(self, wallet_id, reference):
        if wallet_id in self.s.setdefault("closed", set()):
            return False
        self.s["closed"].add(wallet_id)
        return True


class FinanceMenuTests(unittest.TestCase):
    """💰 Keuangan → ✏️ Ubah / 🗑️ Hapus (rencana M1b-4). Made-up amounts only."""

    def setUp(self):
        self.store = {"owner": (42, True), "ready": True, "members": {7: ("karyawan", "Budi"), 8: ("admin", "Ani")},
                      "wallets": [], "categories": list(CATEGORIES), "entries": [], "sales": {}}

        @contextmanager
        def transactions():
            yield MenuTx(self.store)

        self.app = Finance(transactions, today=lambda: TODAY)
        self.app.handle(OWNER, "buat dompet Kas Uji usaha 100rb")
        self.app.handle(OWNER, "buat dompet Bank Uji campuran 0")
        self.app.handle(OWNER, "keluar 10rb listrik dari Kas Uji tgl 05-12-2026")

    def test_command_kinds(self):
        for text, kind in (("hapus uang", "entry_pick_h"), ("batal uang", "entry_pick_h"),
                           ("Ubah  uang", "entry_pick_u"), ("ubah dompet", "wallet_pick_u"),
                           ("hapus dompet", "wallet_pick_h"), ("ganti nama dompet A menjadi B", "rename_wallet")):
            self.assertEqual(command_kind(text), kind)

    def test_hapus_uang_picks_asks_then_cancels(self):
        (pick,) = self.app.handle(ADMIN, "hapus uang")
        self.assertEqual([row[0][1] for row in pick.buttons], ["fe:h:1"])
        (ask,) = self.app.press(ADMIN, "fe:h:1")
        self.assertEqual(ask.buttons, (("🗑️ Ya, batalkan", "fec:h:1"), ("❌ Batal", KEEP)))
        self.assertFalse(self.store["entries"][0]["cancelled"])
        done = self.app.press(ADMIN, "fec:h:1")
        self.assertTrue(self.store["entries"][0]["cancelled"])
        self.assertIn("dibatalkan", done[0].text)
        self.assertEqual(done[-1].chat_id, 42)  # the Owner is told
        self.assertEqual([r.text for r in self.app.press(ADMIN, "fec:h:1")], [STALE])

    def test_ubah_uang_cancels_then_sends_the_sentence_again(self):
        replies = self.app.press(OWNER, "fec:u:1")
        self.assertTrue(self.store["entries"][0]["cancelled"])
        again = replies[2].text
        self.assertEqual(again, "keluar 10.000 listrik dari Kas Uji tgl 05-12-2026")
        self.assertIn("K-2 tercatat", self.app.handle(OWNER, again)[0].text)
        self.assertEqual(self.store["entries"][1]["amount"], Decimal(10000))
        self.assertEqual(self.store["entries"][1]["day"], date(2026, 12, 5))

    def test_ubah_uang_of_an_import_offers_categories(self):
        self.store["entries"][0]["source"] = "import"
        (ask,) = self.app.press(OWNER, "fe:u:1")
        self.assertNotIn("listrik", [row[0][0] for row in ask.buttons])
        self.assertIn(("bahan baku", "fek:1:1"), [row[0] for row in ask.buttons])
        self.assertIn("pindah ke kategori bahan baku", self.app.press(OWNER, "fek:1:1")[0].text)
        self.assertEqual(self.store["entries"][0]["category_id"], 1)
        self.assertEqual([r.text for r in self.app.press(ADMIN, "fe:u:1")], [OWNER_ONLY])

    def test_ubah_dompet_sends_the_rename_command(self):
        (pick,) = self.app.handle(OWNER, "ubah dompet")
        self.assertEqual([row[0][1] for row in pick.buttons], ["fw:u:1", "fw:u:2"])
        command = self.app.press(OWNER, "fw:u:1")[1].text
        self.assertEqual(command, "ganti nama dompet Kas Uji menjadi Kas Uji")
        self.assertIn("sama", self.app.handle(OWNER, command)[0].text)
        self.assertIn("sudah ada dompet", self.app.handle(OWNER, "ganti nama dompet Kas Uji menjadi bank uji")[0].text)
        renamed = self.app.handle(OWNER, "ganti nama dompet kas uji menjadi Kas Baru")[0].text
        self.assertIn("sekarang bernama Kas Baru", renamed)
        self.assertEqual(self.store["wallets"][0][1], "Kas Baru")
        self.assertEqual(self.app.handle(ADMIN, "ubah dompet")[0].text, OWNER_ONLY)

    def test_hapus_dompet_only_when_empty_and_not_for_sales(self):
        self.assertIn("Saldo Kas Uji masih Rp90.000", self.app.press(OWNER, "fw:h:1")[0].text)
        self.app.handle(OWNER, "dompet transfer Bank Uji")
        self.assertIn("menerima pembayaran pesanan", self.app.press(OWNER, "fw:h:2")[0].text)
        self.app.handle(OWNER, "dompet transfer Kas Uji")
        (ask,) = self.app.press(OWNER, "fw:h:2")
        self.assertEqual(ask.buttons[0][1], "fwc:h:2")
        self.assertIn("dihapus", self.app.press(OWNER, "fwc:h:2")[0].text)
        self.assertNotIn("Bank Uji", self.app.handle(OWNER, "dompet")[0].text)
        self.assertEqual([r.text for r in self.app.press(OWNER, "fwc:h:2")], [STALE])
        self.store["changes_ready"] = False
        self.assertEqual([r.text for r in self.app.handle(OWNER, "hapus dompet")], [CHANGES_NOT_READY])

    def test_not_ours_and_keep(self):
        self.assertIsNone(self.app.press(OWNER, "sr:h:1"))
        self.assertEqual([r.text for r in self.app.press(OWNER, KEEP)], ["Tidak ada yang diubah."])
        group = Actor(42, -5, "group", False)
        self.assertEqual([r.text for r in self.app.press(group, "fec:h:1")], ["Akses ditolak."])

if __name__ == "__main__":
    unittest.main()
