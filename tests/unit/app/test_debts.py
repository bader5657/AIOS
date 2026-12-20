"""Utang (rencana K6): supplier debts and bank loans, Owner only. Made-up names and amounts only."""
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
import unittest

from core.app import debts
from core.app.finance import NOT_READY, OWNER_ONLY, Finance, command_kind
from tests.unit.app.test_finance import ADMIN, CATEGORIES, OWNER, FakeTx

TODAY = date(2026, 12, 20)
DEBT_CATEGORIES = CATEGORIES + [(5, "angsuran pokok", "usaha"), (6, "bunga pinjaman", "usaha")]


class DebtTests(unittest.TestCase):
    def setUp(self):
        self.today = TODAY
        self.store = {"owner": (42, True), "ready": True, "members": {8: ("admin", "Ani")}, "wallets": [],
                      "categories": list(DEBT_CATEGORIES), "entries": [], "sales": {}, "debts": [],
                      "debt_entries": [], "suppliers": [(1, "Supplier Uji")]}

        @contextmanager
        def transactions():
            yield FakeTx(self.store)

        self.app = Finance(transactions, today=lambda: self.today)
        self.say(OWNER, "buat dompet Kas Uji usaha 50jt tgl 01-12-2026")
        self.say(OWNER, "buat dompet Bank Uji campuran 20jt tgl 01-12-2026")

    def say(self, actor, text):
        (reply,) = self.app.handle(actor, text)
        return reply.text

    def balance(self, wallet_id):
        return FakeTx(self.store).finance_balances()[wallet_id]

    def test_commands(self):
        for text, kind in (("utang", "debts"), ("Hutang", "debts"), ("catat utang Supplier Uji 5jt", "new_debt"),
                           ("catat pinjaman X sisa pokok 1jt angsuran 1rb sisa 3 kali tanggal 5", "new_loan"),
                           ("bayar angsuran X dari Kas", "pay_loan"), ("bayar utang X 1jt dari Kas", "pay_debt"),
                           ("batal utang U-3", "cancel_debt")):
            with self.subTest(text=text):
                self.assertEqual(command_kind(text), kind)
        for text in ("utangku", "bayar P-3 1jt transfer", "piutang", "batal uang K-1"):
            with self.subTest(text=text):
                self.assertNotIn(command_kind(text), ("debts", "new_debt", "pay_debt", "cancel_debt"))

    def test_owner_only_and_not_ready(self):
        self.assertEqual(self.say(ADMIN, "utang"), OWNER_ONLY)
        self.assertEqual(self.say(ADMIN, "bayar utang Supplier Uji 1jt dari Kas Uji"), OWNER_ONLY)
        del self.store["debts"]
        self.assertEqual(self.say(OWNER, "utang"), debts.NOT_READY)
        self.store["ready"] = False
        self.assertEqual(self.say(OWNER, "utang"), NOT_READY)

    def test_a_loan_installment_is_split_into_principal_and_interest(self):
        made = self.say(OWNER, "catat pinjaman Pinjaman Uji sisa pokok 100jt angsuran 3,2jt sisa 36 kali tanggal 5")
        self.assertIn("✅ Pinjaman Pinjaman Uji tercatat: sisa pokok Rp100.000.000, angsuran Rp3.200.000 tiap "
                      "tanggal 5, sisa 36 kali.", made)
        self.assertIn("pokok Rp2.777.778, bunga Rp422.222", made)
        paid = self.say(OWNER, "bayar angsuran pinjaman uji dari Kas Uji")
        self.assertIn("✅ U-1 tercatat: bayar angsuran Pinjaman Uji Rp3.200.000 dari Kas Uji", paid)
        self.assertIn("Pokok Rp2.777.778 (mengurangi utang), bunga Rp422.222 (biaya usaha, perkiraan).", paid)
        self.assertIn("Sisa pokok Rp97.222.222, sisa 35 kali.", paid)
        self.assertIn("Catatan uang: K-1, K-2.", paid)
        self.assertEqual(self.balance(1), Decimal(50_000_000 - 3_200_000))
        principal, interest = self.store["entries"]
        self.assertEqual((principal["category_id"], principal["amount"]), (5, Decimal(2_777_778)))
        self.assertEqual((interest["category_id"], interest["amount"]), (6, Decimal(422_222)))
        # A second installment the same month is still recorded, with a warning.
        self.assertIn("Angsuran bulan ini sudah tercatat", self.say(OWNER, "bayar angsuran Pinjaman Uji dari Kas Uji"))

    def test_another_amount_goes_to_principal_and_can_settle_the_loan(self):
        self.say(OWNER, "catat pinjaman Pinjaman Uji sisa pokok 10jt angsuran 1jt sisa 12 kali tanggal 5")
        extra = self.say(OWNER, "bayar angsuran Pinjaman Uji 4jt dari Kas Uji")
        self.assertIn("Pokok Rp4.000.000 (mengurangi utang).", extra)
        self.assertIn("Sisa pokok Rp6.000.000, sisa 12 kali.", extra)
        self.assertIn("lebih dari sisa pokok", self.say(OWNER, "bayar angsuran Pinjaman Uji 7jt dari Kas Uji"))
        self.assertIn("Lunas! 🎉", self.say(OWNER, "bayar angsuran Pinjaman Uji lunas dari Kas Uji"))
        self.assertIn("sudah lunas", self.say(OWNER, "bayar angsuran Pinjaman Uji dari Kas Uji"))
        self.assertIn("Sudah lunas: Pinjaman Uji.", self.say(OWNER, "utang"))

    def test_the_last_installment_takes_what_is_left(self):
        self.say(OWNER, "catat pinjaman Pinjaman Uji sisa pokok 1jt angsuran 600rb sisa 2 kali tanggal 5")
        first = self.say(OWNER, "bayar angsuran Pinjaman Uji dari Kas Uji")
        self.assertIn("Pokok Rp500.000 (mengurangi utang), bunga Rp100.000", first)
        self.today = date(2027, 1, 5)
        last = self.say(OWNER, "bayar angsuran Pinjaman Uji dari Kas Uji")
        self.assertIn("Pokok Rp500.000 (mengurangi utang), bunga Rp100.000", last)
        self.assertIn("Lunas! 🎉", last)

    def test_a_supplier_debt_is_paid_as_bahan_baku_without_interest(self):
        made = self.say(OWNER, "catat utang Supplier Uji 25jt jatuh tempo 15-01-2027")
        self.assertIn("✅ Utang Supplier Uji tercatat: Rp25.000.000, jatuh tempo 15-01-2027.", made)
        self.assertNotIn("belum ada di daftar supplier", made)
        more = self.say(OWNER, "catat utang supplier uji 5jt jatuh tempo 20-01-2027")
        self.assertIn("✅ U-1 tercatat: utang Supplier Uji bertambah Rp5.000.000, jatuh tempo 20-01-2027.", more)
        self.assertIn("Sisa utang Supplier Uji: Rp30.000.000", more)
        self.assertIn("tulis jumlahnya", self.say(OWNER, "bayar utang Supplier Uji dari Kas Uji"))
        self.assertIn("lebih dari sisa utang", self.say(OWNER, "bayar utang Supplier Uji 31jt dari Kas Uji"))
        self.assertIn("adalah utang supplier", self.say(OWNER, "bayar angsuran Supplier Uji dari Kas Uji"))
        paid = self.say(OWNER, "bayar utang Supplier Uji 10jt dari Bank Uji")
        self.assertIn("✅ U-2 tercatat: bayar utang Supplier Uji Rp10.000.000 dari Bank Uji", paid)
        self.assertIn("Sisa utang Rp20.000.000.", paid)
        (entry,) = self.store["entries"]
        self.assertEqual((entry["category_id"], entry["kind"]), (1, "OUT"))
        listing = self.say(OWNER, "utang")
        self.assertIn("🏢 Supplier Uji (supplier): sisa Rp20.000.000, jatuh tempo 20-01-2027.", listing)
        self.assertIn("Jumlah utang: Rp20.000.000", listing)

    def test_an_unknown_supplier_is_kept_with_a_warning(self):
        made = self.say(OWNER, "catat utang Toko Uji 1jt")
        self.assertIn("belum ada di daftar supplier", made)
        self.assertIn("tidak muncul di pengingat", made)

    def test_cancel_takes_the_money_records_with_it(self):
        self.say(OWNER, "catat pinjaman Pinjaman Uji sisa pokok 100jt angsuran 3,2jt sisa 36 kali tanggal 5")
        self.say(OWNER, "bayar angsuran Pinjaman Uji dari Kas Uji")
        self.assertIn("pembayaran utang U-1; batalkan dengan: batal utang U-1", self.say(OWNER, "batal uang K-1"))
        self.assertIn("sudah punya catatan (U-1)", self.say(OWNER, "batal utang Pinjaman Uji"))
        self.assertIn("U-1 (Pinjaman Uji, Rp3.200.000, 20-12-2026) dibatalkan, catatan uangnya ikut dibatalkan",
                      self.say(OWNER, "batal utang U-1"))
        self.assertTrue(all(entry["cancelled"] for entry in self.store["entries"]))
        self.assertEqual(self.balance(1), Decimal(50_000_000))
        self.assertIn("sudah dibatalkan", self.say(OWNER, "batal utang U-1"))
        self.assertIn("Utang Pinjaman Uji dihapus", self.say(OWNER, "batal utang Pinjaman Uji"))
        self.assertIn("Belum ada utang", self.say(OWNER, "utang"))

    def test_mistakes_are_explained(self):
        self.assertIn("tulis catat pinjaman", self.say(OWNER, "catat pinjaman Pinjaman Uji 100jt"))
        self.assertIn("utang \"Tidak Ada\" tidak ada", self.say(OWNER, "bayar utang Tidak Ada 1jt dari Kas Uji"))
        self.say(OWNER, "catat utang Supplier Uji 1jt")
        self.assertIn("dompet \"Dompet Lain\" tidak ada",
                      self.say(OWNER, "bayar utang Supplier Uji 1jt dari Dompet Lain"))
        self.assertIn("tulis dompetnya di akhir", self.say(OWNER, "bayar utang Supplier Uji 1jt"))
        self.assertIn("sudah ada", self.say(
            OWNER, "catat pinjaman supplier uji sisa pokok 1jt angsuran 100rb sisa 10 kali tanggal 5"))
        self.assertIn("sisa kali harus", self.say(
            OWNER, "catat pinjaman Pinjaman Uji sisa pokok 1jt angsuran 100rb sisa 0 kali tanggal 5"))
        self.assertIn("lebih kecil dari sisa pokok", self.say(
            OWNER, "catat pinjaman Pinjaman Uji sisa pokok 10jt angsuran 100rb sisa 10 kali tanggal 5"))


class ReminderTests(unittest.TestCase):
    def loan(self, started, due_day=5, payments=()):
        debt = {"debt_id": 1, "name": "Pinjaman Uji", "kind": debts.LOAN, "principal": Decimal(10_000_000),
                "installment": Decimal(1_000_000), "installments": 12, "due_day": due_day, "due_date": None,
                "started_on": started}
        entries = [{"debt_id": 1, "kind": "bayar", "entry_date": day, "amount": Decimal(1_000_000),
                    "principal_part": Decimal(900_000), "interest_part": Decimal(100_000), "regular": True,
                    "due_date": None} for day in payments]
        return debts.states([debt], entries)

    def test_a_loan_is_shown_from_three_days_before_until_paid(self):
        found = self.loan(date(2026, 11, 1))
        self.assertEqual(debts.reminders(found, date(2026, 12, 1)), [])
        (row,) = debts.reminders(found, date(2026, 12, 2))
        self.assertIn("💳 Bayar angsuran Pinjaman Uji: Rp1.000.000, jatuh tempo tanggal 05-12", row[0])
        self.assertIn("jatuh tempo hari ini", debts.reminders(found, date(2026, 12, 5))[0][0])
        self.assertIn("lewat 3 hari", debts.reminders(found, date(2026, 12, 8))[0][0])
        paid = self.loan(date(2026, 11, 1), payments=(date(2026, 12, 4),))
        self.assertEqual(debts.reminders(paid, date(2026, 12, 8)), [])

    def test_a_loan_recorded_after_this_months_due_day_starts_next_month(self):
        self.assertEqual(debts.reminders(self.loan(date(2026, 12, 20)), date(2026, 12, 20)), [])
        self.assertEqual(len(debts.reminders(self.loan(date(2026, 12, 20)), date(2027, 1, 3))), 1)

    def test_due_day_31_is_the_last_day_of_a_short_month(self):
        found = self.loan(date(2027, 1, 1), due_day=31)
        self.assertIn("jatuh tempo hari ini", debts.reminders(found, date(2027, 2, 28))[0][0])

    def test_a_supplier_debt_near_its_due_day(self):
        debt = {"debt_id": 2, "name": "Supplier Uji", "kind": debts.SUPPLIER, "principal": Decimal(5_000_000),
                "installment": None, "installments": None, "due_day": None, "due_date": date(2027, 1, 15),
                "started_on": date(2026, 12, 1)}
        found = debts.states([debt], [])
        self.assertEqual(debts.reminders(found, date(2027, 1, 11)), [])
        (row,) = debts.reminders(found, date(2027, 1, 12))
        self.assertEqual(row[0], "💳 Bayar utang Supplier Uji: sisa Rp5.000.000, jatuh tempo 15-01-2027.")


if __name__ == "__main__":
    unittest.main()
