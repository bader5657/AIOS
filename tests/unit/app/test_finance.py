from contextlib import contextmanager
from datetime import date
from decimal import Decimal
import unittest

from core.app.customer_registration import Actor
from core.app.finance import (NOT_READY, OWNER_ONLY, Finance, FinanceError, command_kind, parse_amount,
                              private_sentence)
from core.app.goods_receipt import operator_reference

OWNER = Actor(42, 42, "private", False)
ADMIN = Actor(8, 8, "private", False)
KARYAWAN = Actor(7, 7, "private", False)
TODAY = date(2026, 12, 11)
CATEGORIES = [(1, "bahan baku", "usaha"), (2, "listrik", "usaha"), (3, "lain-lain", "usaha"),
              (4, "penjualan", "usaha"), (5, "makan", "pribadi"), (6, "lain-lain", "pribadi"),
              (7, "rumah tangga", "pribadi")]


class FakeTx:
    def __init__(self, s):
        self.s = s

    def owner(self):
        return self.s["owner"]

    def active_member(self, user_id):
        return self.s["members"].get(user_id)

    def finance_ready(self):
        return self.s["ready"]

    def finance_wallets(self):
        return [tuple(w) for w in self.s["wallets"]]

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
        return list(self.s["categories"])

    def add_finance_category(self, name, side):
        self.s["categories"].append((len(self.s["categories"]) + 1, name, side))

    def add_finance_entry(self, kind, amount, day, wallet_id, to_wallet_id, category_id, note, reference):
        number = len(self.s["entries"]) + 1
        self.s["entries"].append(dict(number=number, kind=kind, amount=amount, day=day, wallet_id=wallet_id,
                                      to_wallet_id=to_wallet_id, category_id=category_id, note=note,
                                      reference=reference, cancelled=False))
        return number

    def finance_entries(self, wallet_ids, limit, business_only=False):
        cats = {c[0]: c for c in self.s["categories"]}
        rows = [e for e in self.s["entries"] if not e["cancelled"] and e["wallet_id"] in wallet_ids
                and (e["to_wallet_id"] is None or e["to_wallet_id"] in wallet_ids)
                and not (business_only and e["category_id"] and cats[e["category_id"]][2] == "pribadi")]
        rows.sort(key=lambda e: (e["day"], e["number"]), reverse=True)
        return [(e["number"], e["kind"], e["amount"], e["day"], e["wallet_id"], e["to_wallet_id"],
                 cats[e["category_id"]][2] if e["category_id"] else None,
                 cats[e["category_id"]][1] if e["category_id"] else None, e["note"]) for e in rows[:limit]]

    def finance_entry(self, number):
        cats = {c[0]: c for c in self.s["categories"]}
        for e in self.s["entries"]:
            if e["number"] == number:
                return dict(entry_id=number, amount=e["amount"], entry_date=e["day"], wallet_id=e["wallet_id"],
                            to_wallet_id=e["to_wallet_id"], cancelled=e["cancelled"],
                            side=cats[e["category_id"]][2] if e["category_id"] else None)
        return None

    def cancel_finance_entry(self, entry_id, reference):
        self.s["entries"][entry_id - 1]["cancelled"] = True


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
        self.say(OWNER, "buat dompet Dompet Saya pribadi")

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
        self.assertTrue(private_sentence("tadi bayar listrik 850rb"))
        self.assertTrue(private_sentence("Sudah bayar 850rb buat bahan baku?"))
        self.assertTrue(private_sentence("kemarin habis Rp2.000.000"))
        self.assertTrue(private_sentence("tadi habis 1,5jt"))
        self.assertFalse(private_sentence("stok kardus pizza berapa"))
        self.assertFalse(private_sentence(None))

    def test_wallets_are_made_by_the_owner_only(self):
        (made,) = self.say(OWNER, "buat dompet Kas Toko usaha 1,5jt")
        self.assertIn("✅ Dompet Kas Toko (usaha) dibuat, saldo awal Rp1.500.000 per 11-12-2026.", made)
        self.assertIn("Admin ikut melihat", made)
        self.assertIn("sudah ada", self.say(OWNER, "buat dompet kas toko pribadi")[0])
        self.assertEqual(self.say(ADMIN, "buat dompet Kas 2 usaha"), [OWNER_ONLY])
        self.assertEqual(self.say(KARYAWAN, "dompet"), ["Akses ditolak."])
        (made,) = self.say(OWNER, "buat dompet BCA campuran saldo awal 20jt tgl 01-12-2026")
        self.assertIn("saldo awal Rp20.000.000 per 01-12-2026.\nHanya Owner yang melihat", made)
        self.assertIn("tulis buat dompet", self.say(OWNER, "buat dompet BCA")[0])
        self.assertIn("saldo awal Rp0", self.say(OWNER, "buat dompet Laci usaha 0")[0])

    def test_entries_balances_and_categories(self):
        self.wallets()
        (out,) = self.say(OWNER, "keluar 850rb bayar listrik bulan ini dari kas toko")
        self.assertIn("✅ K-1 tercatat: Uang keluar Rp850.000 · listrik (usaha) · Kas Toko · 11-12-2026\n"
                      "Keterangan: bayar listrik bulan ini\nSaldo Kas Toko: Rp650.000", out)
        (out,) = self.say(OWNER, "keluar 100rb makan siang dari BCA tgl 10-12-2026")
        self.assertIn("makan (pribadi) · BCA · 10-12-2026", out)
        (out,) = self.say(OWNER, "keluar 300rb beli galon pribadi dari BCA")
        self.assertIn("lain-lain (pribadi)", out)
        (out,) = self.say(OWNER, "keluar 50rb sumbangan dari BCA")
        self.assertIn("lain-lain (usaha)", out)
        self.assertIn("Bila untuk pribadi", out)
        (out,) = self.say(OWNER, "masuk 2jt modal ke BCA")
        self.assertIn("Uang masuk Rp2.000.000 · lain-lain (usaha)", out)
        self.assertIn("tulis dompetnya di akhir", self.say(OWNER, "keluar 10rb listrik")[0])
        (out,) = self.say(OWNER, "pindah 1jt dari Kas Toko ke dompet saya")
        self.assertIn("Pindah Rp1.000.000 dari Kas Toko ke Dompet Saya (ambil pribadi dari usaha)", out)
        self.assertIn("Saldo Kas Toko: -Rp350.000", out)
        self.assertIn("⚠️ Saldo Kas Toko jadi minus", out)
        (summary,) = self.say(OWNER, "dompet")
        self.assertIn("- Kas Toko (usaha): -Rp350.000\n- BCA (campuran): Rp21.550.000\n"
                      "- Dompet Saya (pribadi): Rp1.000.000\nJumlah: Rp22.200.000", summary)
        self.assertIn("Bulan ini (Desember 2026):\n- Usaha masuk Rp2.000.000, keluar Rp900.000\n"
                      "- Pribadi masuk Rp0, keluar Rp400.000", summary)
        self.assertIn("Pembayaran pesanan tunai dan transfer belum masuk dompet", summary)
        (recent,) = self.say(OWNER, "catatan uang")
        self.assertIn("K-6 · 11-12 · pindah Rp1.000.000 Kas Toko → Dompet Saya", recent)
        self.assertIn("K-2 · 10-12 · keluar Rp100.000 · makan (pribadi) · BCA · makan siang", recent)
        self.assertEqual(self.store["entries"][0]["reference"], operator_reference(42))

    def test_sales_payments_go_to_the_chosen_wallet(self):
        self.wallets()
        self.store["sales"] = {"transfer": Decimal(3_550_000)}
        (set_,) = self.say(OWNER, "dompet transfer BCA")
        self.assertIn("✅ Pembayaran pesanan transfer masuk ke dompet BCA, mulai 01-12-2026", set_)
        self.assertIn("⚠️ Ini dompet pribadi", self.say(OWNER, "dompet tunai dompet saya")[0])
        self.say(OWNER, "dompet tunai Kas Toko")
        (summary,) = self.say(OWNER, "dompet")
        self.assertIn("- BCA (campuran): Rp23.550.000 · terima bayar transfer", summary)
        self.assertIn("Usaha masuk Rp3.550.000 (pembayaran pesanan Rp3.550.000)", summary)
        self.assertNotIn("belum masuk dompet", summary)
        self.assertIn("jangan dicatat dua kali", self.say(OWNER, "masuk 1jt penjualan ke BCA")[0])

    def test_admin_sees_business_only_and_owner_is_told(self):
        self.wallets()
        self.say(OWNER, "keluar 100rb makan dari Kas Toko")  # the Owner's own personal spending
        replies = self.app.handle(ADMIN, "keluar 200rb makan siang tukang dari kas")
        self.assertIn("lain-lain (usaha) · Kas Toko", replies[0].text)
        self.assertEqual(replies[1].chat_id, 42)
        self.assertIn("ℹ️ Ani (Admin) keuangan: K-2 Uang keluar Rp200.000", replies[1].text)
        (summary,) = self.say(ADMIN, "dompet")
        self.assertIn("- Kas Toko (usaha): Rp1.200.000", summary)
        self.assertNotIn("BCA", summary)
        self.assertNotIn("Pribadi", summary)
        self.assertIn("Usaha masuk Rp0, keluar Rp200.000", summary)
        (recent,) = self.say(ADMIN, "catatan uang")
        self.assertNotIn("K-1", recent)
        self.assertIn("dompet \"BCA\" tidak ada", self.say(ADMIN, "pindah 1jt dari BCA ke Kas Toko")[0])
        self.assertIn("catatan K-1 tidak ada", self.say(ADMIN, "batal uang K-1")[0])
        self.assertEqual(self.say(ADMIN, "tambah kategori usaha sablon"), [OWNER_ONLY])
        self.assertNotIn("Pribadi", self.say(ADMIN, "kategori")[0])

    def test_review_findings(self):
        self.say(OWNER, "buat dompet Kas Toko usaha 1,5jt")
        # A wallet named but unknown is refused, even with a single wallet.
        self.assertIn("dompet \"BCA\" tidak ada", self.say(OWNER, "keluar 850rb listrik dari BCA")[0])
        self.assertEqual(self.store["entries"], [])
        self.assertIn("listrik (usaha)", self.say(OWNER, "keluar 850rb listrik, bayar tagihan")[0])
        # Personal, even with a business word in the note.
        self.assertIn("lain-lain (pribadi)", self.say(OWNER, "keluar 50rb listrik pribadi dari Kas Toko")[0])
        for _ in range(40):
            self.say(OWNER, "keluar 1rb makan dari Kas Toko")
        (recent,) = self.say(ADMIN, "catatan uang")
        self.assertIn("K-1 ·", recent)  # the Admin still sees business entries behind 40 personal ones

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
        self.assertIn("rumah tangga (pribadi)", self.say(OWNER, "keluar 1jt rumah tangga dari dompet saya")[0])
        self.assertIn("Tanggal sebelum dompet dibuka", self.say(OWNER, "keluar 1rb listrik dari BCA tgl 30-11-2026")[0])
        self.assertIn("masa depan", self.say(OWNER, "masuk 1rb ke BCA tgl 30-12-2026")[0])
        self.assertIn("tanggal \"31-02-2026\" tidak terbaca", self.say(OWNER, "masuk 1rb ke BCA tgl 31-02-2026")[0])
        self.assertIn("dompet asal dan tujuan sama", self.say(OWNER, "pindah 1rb dari BCA ke bca")[0])
        self.assertIn("Pribadi: makan", self.say(OWNER, "kategori")[0])

    def test_not_ready_and_no_wallets(self):
        self.assertIn("Belum ada dompet", self.say(OWNER, "dompet")[0])
        self.assertIn("belum ada dompet", self.say(OWNER, "keluar 1rb listrik")[0])
        self.store["ready"] = False
        self.assertEqual(self.say(OWNER, "dompet"), [NOT_READY])
        self.assertEqual(self.say(Actor(42, -5, "group", False), "dompet"), ["Akses ditolak."])
        self.assertIsNone(self.app.handle(OWNER, "stok"))


if __name__ == "__main__":
    unittest.main()
