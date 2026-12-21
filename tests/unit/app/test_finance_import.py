from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bca_statement_fixture import statement_pdf  # noqa: E402
from test_finance import ADMIN, CATEGORIES, KARYAWAN, OWNER, FakeTx  # noqa: E402

from core.adapters.pdf_text import pdf_lines  # noqa: E402
from core.app.business_members import DENIED  # noqa: E402
from core.app.finance_import import (HOW, NEXT_HOW, NOT_READY, OWNER_ONLY, FinanceImport, command_kind,  # noqa: E402
                                     is_callback)

TODAY = date(2026, 12, 11)


class ImportTx(FakeTx):
    def finance_import_ready(self):
        return self.s["import_ready"]

    def suppliers(self):
        return [(1, "PT. Universal Jasa Kemas")]

    def customers(self):
        return [(1, "Irfan", "Mojokerto")]

    def finance_sales_payments(self, start, end):
        return [p for p in self.s["payments"] if start <= p[0] < end]

    def finance_typed_count(self, wallet_id, start, end):
        return sum(1 for e in self.s["entries"] if not e["cancelled"] and e.get("import") is None
                   and wallet_id in (e["wallet_id"], e["to_wallet_id"]) and start <= e["day"] < end)

    def finance_balance_before(self, wallet_id, day):
        wallet = next(w for w in self.s["wallets"] if w[0] == wallet_id)
        total = wallet[3]
        for e in self.s["entries"]:
            if not e["cancelled"] and e["day"] < day:
                if e["wallet_id"] == wallet_id:
                    total += e["amount"] if e["kind"] == "IN" else -e["amount"]
                if e["to_wallet_id"] == wallet_id:
                    total += e["amount"]
        return total

    def finance_imports(self):
        return [(i["wallet_id"], i["period"], i["tail"], i["count"], i["closing"])
                for i in self.s["imports"] if not i["cancelled"]]

    def add_finance_import(self, wallet_id, period, tail, opening, closing, credit, debit, count, reference):
        self.s["imports"].append(dict(wallet_id=wallet_id, period=period, tail=tail, count=count,
                                      closing=closing, cancelled=False))
        return len(self.s["imports"])

    def add_finance_import_entries(self, import_id, wallet_id, entries, reference):
        numbers = []
        for kind, amount, day, category_id, note in entries:
            numbers.append(self.add_finance_entry(kind, amount, day, wallet_id, None, category_id, note, reference))
            self.s["entries"][-1]["import"] = import_id
        return numbers

    def cancel_finance_import(self, wallet_id, period, reference):
        found = next(i for n, i in enumerate(self.s["imports"], 1)
                     if i["wallet_id"] == wallet_id and i["period"] == period and not i["cancelled"])
        found["cancelled"] = True
        number = self.s["imports"].index(found) + 1
        count = 0
        for e in self.s["entries"]:
            if e.get("import") == number and not e["cancelled"]:
                e["cancelled"], count = True, count + 1
        return count


class FinanceImportTests(unittest.TestCase):
    def setUp(self):
        self.store = {"owner": (42, True), "ready": True, "import_ready": True,
                      "members": {7: ("karyawan", "Budi"), 8: ("admin", "Ani")}, "wallets": [],
                      "categories": list(CATEGORIES) + [(8, "biaya bank", "usaha")], "entries": [], "sales": {},
                      "payments": [], "imports": []}
        self.clock = [1000.0]

        @contextmanager
        def transactions():
            yield ImportTx(self.store)

        self.app = FinanceImport(transactions, pdf_lines, today=lambda: TODAY, clock=lambda: self.clock[0])

    def preview(self, actor=OWNER, data=None, caption=None):
        (reply,) = self.app.preview(actor, data or statement_pdf(), caption)
        return reply

    def press(self, reply, action="s", actor=OWNER):
        data = reply.buttons[0][0 if action == "s" else 1][1]
        self.assertTrue(is_callback(data))
        return [r.text for r in self.app.press(actor, data)]

    def test_commands(self):
        self.assertEqual(command_kind("impor bca"), "start")
        self.assertEqual(command_kind("impor bank"), "start")
        self.assertEqual(command_kind("Impor BCA ke Rekening"), "start")
        self.assertEqual(command_kind("daftar impor"), "list")
        self.assertEqual(command_kind("batal impor 01-2026"), "cancel")
        self.assertEqual(command_kind("impor"), "help")
        self.assertIsNone(command_kind("dompet"))
        self.assertIsNone(command_kind("impor bca\nlagi"))
        self.assertFalse(is_callback("fimp:zz:s"))

    def test_help_steps_then_follow_up_commands(self):
        steps, follow_up = [reply.text for reply in self.app.handle(OWNER, "impor")]
        self.assertEqual(steps, HOW)
        self.assertIn("1. Unduh e-Statement", steps)
        self.assertIn("3. Periksa pratinjau", steps)
        self.assertNotIn("daftar impor", steps)
        self.assertNotIn("batal impor", steps)
        self.assertEqual(follow_up, NEXT_HOW)
        lines = follow_up.splitlines()
        self.assertEqual(lines[0], "Perintah lanjutan impor:")
        for line in lines[1:]:
            command = line[2:].split(":")[0].replace("<dompet>", "Kas Uji")
            with self.subTest(command=command):
                self.assertIn(command_kind(command), ("list", "cancel"))

    def test_preview_then_save_creates_the_wallet(self):
        reply = self.preview()
        self.assertIn("📄 e-Statement bank Januari 2026 · rek. …2223", reply.text)
        self.assertIn("Saldo awal Rp10.000.000 · masuk Rp3.551.235 (2) · keluar Rp2.985.747 (6) · saldo akhir "
                      "Rp10.565.488", reply.text)
        self.assertIn("- bahan baku: keluar Rp1.500.000 (1)", reply.text)
        self.assertIn("- penjualan: masuk Rp3.550.000 (1)", reply.text)
        self.assertIn("- biaya bank: keluar Rp10.247 (2)", reply.text)
        self.assertIn("- listrik: keluar Rp850.000 (1)", reply.text)
        self.assertIn("⚠️ 3 transaksi belum dikenali kategorinya: dicatat usaha lain-lain.", reply.text)
        self.assertEqual(self.store["entries"], [])
        (saved,) = self.press(reply)
        self.assertIn("✅ Januari 2026 diimpor ke dompet BCA: 8 catatan (K-1 sampai K-8).", saved)
        self.assertIn("Dompet BCA (campuran) dibuat, saldo awal Rp10.000.000 per 01-01-2026.", saved)
        self.assertIn("menurut bot: Rp10.565.488; menurut e-Statement: Rp10.565.488.", saved)
        self.assertEqual(self.store["wallets"], [[1, "BCA", "campuran", Decimal(10000000), date(2026, 1, 1), None]])
        self.assertEqual(self.store["entries"][0]["note"],
                         "TRSF E-BANKING DB 0201/FTSCY/WS95051 1500000.00 UNIVERSAL JASA KEMAS")
        # A button works once.
        self.assertIn("sudah tidak berlaku", self.press(reply)[0])
        self.assertIn("sudah diimpor", self.preview().text)

    def test_a_statement_read_from_a_table_uses_the_same_preview(self):
        from core.app.sheet_import import bank_statement
        statement, _ = bank_statement([("Mutasi", [
            ["Tanggal", "Keterangan", "Debet", "Kredit", "Saldo"],
            ["01-01-2026", "Saldo awal", "", "", "1.000.000"],
            ["05-01-2026", "Transfer dari Toko Uji", "", "250.000", "1.250.000"]])])
        (reply,) = self.app.preview(OWNER, b"", "impor bank", statement)
        self.assertIn("📄 e-Statement bank Januari 2026\n", reply.text + "\n")
        self.assertIn("Saldo awal Rp1.000.000 · masuk Rp250.000 (1)", reply.text)
        self.assertNotIn("rek.", reply.text.splitlines()[0])
        self.assertEqual(self.store["entries"], [])
        self.assertIn("✅ Januari 2026 diimpor", self.press(reply)[0])

    def test_cancel_button_and_expiry_save_nothing(self):
        reply = self.preview()
        self.assertEqual(self.press(reply, "b"), ["Impor Januari 2026 dibatalkan. Tidak ada yang dicatat."])
        reply = self.preview()
        self.clock[0] += 3601
        self.assertIn("sudah tidak berlaku", self.press(reply)[0])
        reply = self.preview()
        self.assertIn("sudah tidak berlaku", self.press(reply, actor=ADMIN)[0])
        self.assertEqual((self.store["wallets"], self.store["entries"]), ([], []))

    def test_only_the_owner_and_only_when_installed(self):
        self.assertEqual(self.preview(ADMIN).text, OWNER_ONLY)
        self.assertEqual(self.preview(KARYAWAN).text, DENIED)
        self.assertEqual(self.app.authorized(ADMIN), OWNER_ONLY)
        self.assertIsNone(self.app.authorized(OWNER))
        self.store["import_ready"] = False
        self.assertEqual(self.preview().text, NOT_READY)
        self.assertEqual([r.text for r in self.app.handle(OWNER, "impor bca")], [NOT_READY])

    def test_window_for_pdfs_without_a_caption(self):
        self.assertFalse(self.app.waiting(42))
        (reply,) = self.app.handle(OWNER, "impor bca")
        self.assertIn("dalam 30 menit", reply.text)
        self.assertTrue(self.app.waiting(42))
        self.clock[0] += 1801
        self.assertFalse(self.app.waiting(42))
        self.app.preview(OWNER, statement_pdf(), "impor bca")  # a caption opens it again
        self.assertTrue(self.app.waiting(42))
        self.assertFalse(self.app.waiting(8))

    def test_unreadable_pdf_is_explained(self):
        reply = self.preview(data=b"%PDF-1.4 rusak")
        self.assertTrue(reply.text.startswith("❌ PDF tidak diimpor: PDF tidak bisa dibaca"))
        self.assertEqual(reply.buttons, ())

    def test_existing_wallet_checks(self):
        # Opened in December: January would be counted twice in its opening balance.
        self.store["wallets"].append([1, "BCA", "campuran", Decimal(5000000), date(2026, 12, 1), "transfer"])
        self.assertIn("dibuka 01-12-2026", self.preview().text)
        self.store["wallets"][0][4] = date(2026, 1, 1)
        self.store["payments"].append((date(2026, 1, 5), Decimal(3550000), "transfer"))
        self.app.handle(OWNER, "impor bca")
        self.store["entries"].append(dict(number=1, kind="OUT", amount=Decimal(1000), day=date(2026, 1, 3),
                                          wallet_id=1, to_wallet_id=None, category_id=3, note=None,
                                          reference="x", cancelled=False))
        text = self.preview().text
        # Every line is recorded (Owner 2026-12-11); a likely double is pointed out, not left out.
        self.assertIn("Dicatat ke dompet BCA (campuran): 8 transaksi.", text)
        self.assertIn("- 05-01 masuk Rp3.550.000: sama dengan pembayaran pesanan yang sudah masuk dompet ini", text)
        self.assertIn("Sudah ada 1 catatan ketikan di dompet BCA", text)
        self.assertIn("Saldo BCA menurut bot sebelum 01-01-2026: Rp5.000.000; menurut e-Statement: Rp10.000.000",
                      text)
        self.store["wallets"].append([2, "Tabungan", "campuran", Decimal(0), date(2026, 1, 1), None])
        self.store["wallets"][0][1] = "Rekening"
        self.assertIn("ada beberapa dompet campuran", self.preview().text)
        self.app.handle(OWNER, "impor bca ke tabungan")
        self.assertIn("Dicatat ke dompet Tabungan (campuran)", self.preview().text)

    def test_every_line_is_recorded_even_below_one_rupiah(self):
        lines = ["REKENING TAHAPAN", "PERIODE : JANUARI 2026", "TANGGAL KETERANGAN CBG MUTASI SALDO",
                 "01/01 SALDO AWAL 100.00", "31/01 BUNGA 0.40", "31/01 PAJAK BUNGA 0.08 DB 100.32",
                 "SALDO AWAL : 100.00", "MUTASI CR : 0.40 1", "MUTASI DB : 0.08 1", "SALDO AKHIR : 100.32"]

        @contextmanager
        def transactions():
            yield ImportTx(self.store)

        app = FinanceImport(transactions, lambda data: lines, today=lambda: TODAY)
        (reply,) = app.preview(OWNER, b"%PDF")
        self.assertIn("lalu mencatat 2 transaksi.", reply.text)
        self.assertIn("- 31-01 BUNGA: kurang dari Rp1, dicatat Rp1", reply.text)

    def test_wallet_target_rules(self):
        # Without a mixed wallet only January may create it (earlier months could never follow).
        march = statement_pdf(period="MARET 2026", rows=[("01/03", ["SALDO AWAL"], "", "", "", "10.00")],
                              summary=[("SALDO AWAL", "10.00", ""), ("MUTASI CR", "0.00", "0"),
                                       ("MUTASI DB", "0.00", "0"), ("SALDO AKHIR", "10.00", "")])
        self.assertIn("kirim Januari 2026 dulu", self.preview(data=march).text)
        # A business wallet called BCA is never used for the mixed account.
        self.store["wallets"].append([1, "BCA", "usaha", Decimal(0), date(2026, 1, 1), None])
        self.assertIn("dompet BCA bukan dompet campuran", self.preview().text)
        # A caption naming a wallet that does not exist stops the preview.
        reply = self.preview(caption="impor bca ke tidakada")
        self.assertIn("tidak ada", reply.text)
        self.assertEqual(reply.buttons, ())

    def test_cancel_names_the_wallet_when_a_month_is_in_two(self):
        self.store["wallets"] += [[1, "Satu", "campuran", Decimal(10000000), date(2026, 1, 1), None],
                                  [2, "Dua", "campuran", Decimal(10000000), date(2026, 1, 1), None]]
        for name in ("satu", "dua"):
            self.app.handle(OWNER, f"impor bca ke {name}")
            self.press(self.preview())
        self.assertIn("tulis dompetnya: batal impor 01-2026 <dompet>",
                      self.app.handle(OWNER, "batal impor 01-2026")[0].text)
        self.assertIn("✅ Impor Januari 2026 dibatalkan: 8 catatan", self.app.handle(OWNER, "batal impor 01-2026 dua")[0].text)
        self.assertEqual([i["cancelled"] for i in self.store["imports"]], [False, True])

    def test_list_and_cancel_a_month(self):
        self.press(self.preview())
        (listing,) = [r.text for r in self.app.handle(OWNER, "daftar impor")]
        self.assertIn("- BCA · Januari 2026 · 8 catatan · saldo akhir Rp10.565.488", listing)
        self.assertIn("Belum (BCA 2026): Februari, Maret, April", listing)
        self.assertIn("November", listing)
        self.assertEqual([r.text for r in self.app.handle(OWNER, "batal impor 02-2026")],
                         ["Februari 2026 belum pernah diimpor. Daftarnya: daftar impor."])
        (cancelled,) = [r.text for r in self.app.handle(OWNER, "batal impor 1-2026")]
        self.assertIn("✅ Impor Januari 2026 dibatalkan: 8 catatan dibatalkan. Saldo BCA sekarang Rp10.000.000",
                      cancelled)
        self.assertIn("Dicatat ke dompet BCA (campuran): 8 transaksi.", self.preview().text)
        self.assertEqual(self.app.handle(ADMIN, "daftar impor")[0].text, OWNER_ONLY)


if __name__ == "__main__":
    unittest.main()
