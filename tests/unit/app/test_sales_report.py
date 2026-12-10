from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
import unittest

from core.app.customer_registration import Actor
from core.app.sales import Sales, command_kind
from core.app.sales_report import (
    INVALID, ONLY_DECIDERS, build_receivables, build_report, period, receivables_total,
)

OWNER = Actor(42, 42, "private", False)
ADMIN = Actor(8, 8, "private", False)
KARYAWAN = Actor(7, 7, "private", False)
TODAY = date(2026, 12, 10)


def line(number, product_id, product, pieces, amount, customer=("c1", "Irfan", "Daleman"), direct=False,
         day=date(2026, 12, 1)):
    return dict(number=number, order_date=day, direct=direct, customer_id=customer[0], customer=customer[1],
                city=customer[2], product_id=product_id, product=product, pieces=pieces, amount=Decimal(amount))


def summary(number, total, paid, day, tempo=30, customer=("c1", "Irfan", "Daleman")):
    return dict(number=number, customer=customer[1], city=customer[2], customer_id=customer[0], order_date=day,
                tempo_days=tempo, direct=False, total=Decimal(total), paid=Decimal(paid), ordered=1, delivered=1)


LINES = [line(1, "p1", "Inner EF Pelangi", 800, 1200000), line(1, "p2", "Inner EF Lea", 1000, 2350000),
         line(2, "p2", "Inner EF Lea", 100, 260000, customer=("c2", "Toko Jaya", "Malang"), direct=True)]


class PeriodTests(unittest.TestCase):
    def test_periods(self):
        self.assertEqual(period("laporan penjualan", TODAY),
                         (date(2026, 12, 1), date(2026, 12, 11), "Desember 2026 (sampai 10-12-2026)", True))
        self.assertEqual(period("laporan penjualan 12-2026", TODAY)[1], date(2026, 12, 11))  # not ahead of today
        self.assertEqual(period("Laporan  Penjualan 6-2026", TODAY)[:3],
                         (date(2026, 6, 1), date(2026, 7, 1), "Juni 2026"))
        self.assertEqual(period("laporan penjualan bulan lalu", TODAY)[:2], (date(2026, 11, 1), date(2026, 12, 1)))
        self.assertEqual(period("laporan penjualan bulan ini", TODAY)[0], date(2026, 12, 1))
        self.assertEqual(period("laporan penjualan 01-06-2026 s/d 30-06-2026", TODAY),
                         (date(2026, 6, 1), date(2026, 7, 1), "01-06-2026 s/d 30-06-2026", False))
        self.assertEqual(period("laporan penjualan 01-06-2026 30-06-2026", TODAY)[1], date(2026, 7, 1))
        for text in ("laporan penjualan kemarin", "laporan penjualan 13-2026", "laporan penjualan 30-06-2026 01-06-2026",
                     "laporan penjualan 01-01-2025 01-06-2026", "laporan penjualan 31-02-2026 01-03-2026"):
            with self.subTest(text=text):
                self.assertIsNone(period(text, TODAY))


class ReportTests(unittest.TestCase):
    def test_admin_report_has_no_profit(self):
        text = build_report("Desember 2026", LINES, [("transfer", Decimal(3550000), 1)], (1, 1800),
                            [summary(1, 3550000, 3550000, date(2026, 6, 9))], TODAY, before=Decimal(0))
        self.assertEqual(text.split("\n")[:6], [
            "📊 Laporan penjualan Desember 2026",
            "Penjualan: Rp3.810.000 dari 2 pesanan (1 jual langsung Rp260.000)",
            "Bulan sebelumnya: belum ada penjualan.",
            "Uang masuk: Rp3.550.000 (transfer Rp3.550.000)",
            "Barang diserahkan: 1.800 pcs (1 nota)",
            "💳 Piutang sekarang: Rp0"])
        self.assertIn("Per pelanggan:\n- Irfan (Daleman): Rp3.550.000 · 1 pesanan\n- Toko Jaya (Malang): Rp260.000 · "
                      "1 pesanan", text)
        self.assertIn("Per produk:\n- Inner EF Lea: 1.100 pcs · Rp2.610.000\n- Inner EF Pelangi: 800 pcs · "
                      "Rp1.200.000", text)
        self.assertNotIn("laba", text.casefold())

    def test_owner_sees_profit_from_the_estimated_hpp(self):
        text = build_report("Desember 2026", LINES, [], (0, 0), [summary(1, 3550000, 0, date(2026, 6, 9))], TODAY,
                            costs={"p2": Decimal(2000)}, before=Decimal(1905000))
        self.assertIn("Bulan sebelumnya: Rp1.905.000 (naik 100%)", text)
        self.assertIn("Uang masuk: Rp0\n", text)
        self.assertIn("Laba perkiraan: Rp410.000 (16% dari penjualannya), dari HPP perkiraan sekarang\n"
                      "⚠️ Belum masuk hitungan laba (HPP belum lengkap): Inner EF Pelangi.", text)
        self.assertIn("💳 Piutang sekarang: Rp3.550.000, lewat jatuh tempo Rp3.550.000. Rincian: piutang", text)
        self.assertIn("- Inner EF Lea: 1.100 pcs · Rp2.610.000 · laba Rp410.000\n"
                      "- Inner EF Pelangi: 800 pcs · Rp1.200.000 · HPP belum lengkap", text)
        loss = build_report("x", LINES[:1], [], (0, 0), [], TODAY, costs={"p1": Decimal(2000)})
        self.assertIn("Rugi perkiraan: Rp400.000 (33% dari penjualannya)", loss)
        self.assertIn("rugi Rp400.000", loss)

    def test_empty_and_long_reports(self):
        self.assertIn("Belum ada penjualan.", build_report("Juni 2026", [], [], (0, 0), [], TODAY))
        many = [line(i, f"p{i}", f"Produk nomor {i:03d} yang namanya panjang", 1, 1000 + i,
                     customer=(f"c{i}", f"Pelanggan {i:03d} dengan nama panjang", "Kota")) for i in range(300)]
        text = build_report("Juni 2026", many, [], (0, 0), [], TODAY)
        self.assertLessEqual(len(text), 4000)
        self.assertIn("lainnya", text)


class ReceivablesTests(unittest.TestCase):
    def test_late_first_then_largest(self):
        rows = [summary(1, 3550000, 0, date(2026, 6, 9)),
                summary(2, 5000000, 1000000, date(2026, 12, 1), customer=("c2", "Toko Jaya", "Malang")),
                summary(3, 100000, 100000, date(2026, 12, 1)),
                summary(4, 500000, 0, date(2026, 11, 10), customer=("c2", "Toko Jaya", "Malang")),
                summary(5, 200000, 0, date(2026, 12, 10), tempo=0, customer=("c3", "Toko Baru", "Kediri"))]
        self.assertEqual(receivables_total(rows, TODAY), (Decimal(8250000), Decimal(3550000)))
        self.assertEqual(build_receivables(rows, TODAY).split("\n"), [
            "💳 Piutang Rp8.250.000 dari 3 pelanggan, lewat jatuh tempo Rp3.550.000",
            "- Irfan (Daleman): Rp3.550.000 · P-0001 Rp3.550.000 (⚠️ lewat 154 hari)",
            "- Toko Jaya (Malang): Rp4.500.000 · P-0004 Rp500.000 (jatuh tempo hari ini), "
            "P-0002 Rp4.000.000 (jatuh tempo 31-12-2026)",
            "- Toko Baru (Kediri): Rp200.000 · P-0005 Rp200.000 (jatuh tempo hari ini)",
            "Rincian: pesanan P-7. Catat bayar: bayar P-7 <jumlah>."])
        self.assertEqual(build_receivables(rows[2:3], TODAY), "✅ Tidak ada piutang: semua pesanan sudah lunas.")


class SalesCommandTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        test = self

        class Tx:
            def owner(self):
                return (42, True)

            def active_member(self, user_id):
                return {7: ("karyawan", "Budi"), 8: ("admin", "Ani")}.get(user_id)

            def sales_ready(self):
                return True

            def clock(self):
                return datetime(2026, 12, 10, 3, tzinfo=timezone.utc)

            def sales_report_lines(self, start, end):
                test.calls.append((start, end))
                return LINES if start == date(2026, 12, 1) else []

            def sales_payments_between(self, start, end):
                return []

            def sales_handed_between(self, start, end):
                return (0, 0)

            def sales_summaries(self, customer_id=None, limit=2000):
                return [summary(1, 3550000, 0, date(2026, 6, 9))]

            def costs_ready(self):
                return False

        @contextmanager
        def transactions():
            yield Tx()

        self.app = Sales(transactions)

    def test_commands_and_access(self):
        self.assertEqual(command_kind("laporan penjualan 11-2026"), ("report", "laporan penjualan 11-2026"))
        self.assertEqual(command_kind("Piutang"), ("receivables", None))
        self.assertIsNone(command_kind("laporan pembelian"))
        self.assertEqual([r.text for r in self.app.handle(KARYAWAN, "piutang")], [ONLY_DECIDERS])
        self.assertEqual([r.text for r in self.app.handle(ADMIN, "laporan penjualan kemarin")], [INVALID])
        (owner,) = self.app.handle(OWNER, "laporan penjualan")
        self.assertEqual(self.calls, [(date(2026, 11, 1), date(2026, 12, 1)), (date(2026, 12, 1), date(2026, 12, 11))])
        self.assertIn("⚠️ Belum masuk hitungan laba (HPP belum lengkap): Inner EF Lea, Inner EF Pelangi.", owner.text)
        (admin,) = self.app.handle(ADMIN, "laporan penjualan")
        self.assertNotIn("laba", admin.text.casefold())
        (owing,) = self.app.handle(ADMIN, "piutang")
        self.assertIn("⚠️ lewat 154 hari", owing.text)


if __name__ == "__main__":
    unittest.main()
