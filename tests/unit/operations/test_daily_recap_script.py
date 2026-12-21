from datetime import date
from decimal import Decimal
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts/admin/aios_daily_recap.py"
spec = importlib.util.spec_from_file_location("aios_daily_recap", SCRIPT)
recap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recap)

DAY = date(2026, 12, 5)  # a Saturday


def data(**parts):
    base = {"owner": 42, "members": [{"id": 8, "name": "Ani", "role": "admin"},
                                     {"id": 7, "name": "Budi", "role": "karyawan"}],
            "receipts": [], "cancellations": [], "counts": [], "customers": []}
    base.update(parts)
    return base


def receipt(**overrides):
    base = {"supplier": "PT. UNIVERSAL JASA KEMAS", "number": "SJ-26120861", "at": "14:11",
            "by": recap.operator_reference(7), "cancelled": False,
            "items": [{"name": "SH EF 600x1000", "qty": Decimal("6022.000000"), "unit": "sheet", "price": None},
                      {"name": "Lem", "qty": Decimal("2.5"), "unit": "kg", "price": Decimal("31000.00")}],
            "duplicates": [], "prices": [], "quantities": []}
    base.update(overrides)
    return base


class DailyRecapTests(unittest.TestCase):
    def test_quiet_day_is_one_line(self):
        self.assertEqual(recap.build(DAY, data()), ["🗓️ Rekap AIOS Sabtu 05-12-2026\nTidak ada catatan kemarin."])

    def test_full_day(self):
        (text,) = recap.build(DAY, data(
            receipts=[receipt(duplicates=[{"supplier": "PT. UNIVERSAL JASA", "at": "04-12-2026"}],
                              prices=[{"name": "Lem", "price": Decimal("31000"), "last": Decimal("25000")}],
                              quantities=[{"name": "Lem", "unit": "kg", "qty": Decimal("2.5"),
                                           "largest": Decimal("0.5")}]),
                      receipt(number=None, by=recap.operator_reference(42), cancelled=True,
                              duplicates=[{"supplier": "X", "at": "01-12-2026"}])],
            cancellations=[{"supplier": "Suplier Box", "number": "SJ-01", "recorded": "01-12-2026",
                            "at": "09:10", "by": recap.operator_reference(8)}],
            counts=[{"at": "16:00", "by": recap.operator_reference(7), "lines": [
                {"name": "Kertas", "unit": "sheet", "system": Decimal("100"), "counted": Decimal("120")},
                {"name": "Lem", "unit": "kg", "system": Decimal("250"), "counted": Decimal("200")},
                {"name": "Tali", "unit": "roll", "system": Decimal("3"), "counted": Decimal("3")}]}],
            customers=[{"name": "Toko Maju", "city": "Kediri", "by": 42}]))
        self.assertEqual(text.split("\n")[:3], [
            "🗓️ Rekap AIOS Sabtu 05-12-2026",
            "2 barang masuk, 1 dibatalkan, 1 laporan sisa bahan, 1 pelanggan baru.",
            "⚠️ 4 hal perlu dicek (tanda ⚠️ di bawah).",
        ])
        for line in (
            "1. PT. UNIVERSAL JASA KEMAS · SJ-26120861 · 14:11 oleh Budi (Karyawan)",
            "   - SH EF 600x1000: 6.022 lembar",
            "   - Lem: 2,5 kg × Rp31.000",
            "   ⚠️ No. SJ-26120861 juga tercatat dari PT. UNIVERSAL JASA (04-12-2026)",
            "   ⚠️ Lem: harga Rp31.000, sebelumnya Rp25.000 (naik 24%)",
            "   ⚠️ Lem: 2,5 kg, paling banyak sebelumnya 0,5 kg",
            "2. PT. UNIVERSAL JASA KEMAS · tanpa no. · 14:11 oleh Owner (sudah dibatalkan)",
            "- SJ-01 dari Suplier Box (dicatat 01-12-2026), dibatalkan 09:10 oleh Ani (Admin)",
            "- 16:00 oleh Budi (Karyawan):",
            "   Kertas: 100 lembar → 120 lembar (⚠️ selisih lebih 20 lembar, mohon dicek)",
            "   Lem: 250 kg → 200 kg (terpakai 50 kg)",
            "   Tali: 3 roll → 3 roll (tetap)",
            "- Toko Maju, Kediri (oleh Owner)",
        ):
            self.assertIn(line + "\n", text + "\n")
        self.assertEqual(text.count("⚠️"), 6)  # summary (2) + 4; nothing for the cancelled note

    def test_unknown_people_and_no_checks(self):
        (text,) = recap.build(DAY, data(owner=None, members=[], receipts=[receipt(by="operator:x")]))
        self.assertIn("14:11 oleh tidak diketahui", text)
        self.assertIn("Tidak ada yang perlu dicek.", text)

    def test_long_day_is_split_within_telegram_limit(self):
        items = [{"name": f"Bahan {n} " + "x" * 60, "qty": Decimal(n + 1), "unit": "pcs", "price": None}
                 for n in range(20)]
        texts = recap.build(DAY, data(receipts=[receipt(items=items) for _ in range(20)]))
        self.assertGreater(len(texts), 1)
        self.assertTrue(all(len(t) <= recap.MESSAGE_LIMIT for t in texts))
        self.assertEqual(sum(t.count("Bahan ") for t in texts), 400)
        self.assertEqual(recap._pack(["a" * 5000]), ["a" * (recap.MESSAGE_LIMIT - 1) + "…"])

    def test_low_stock_section_even_on_a_quiet_day(self):
        low = [{"name": "SH EF 600x1000", "unit": "sheet", "stock": Decimal("400.000000"),
                "minimum": Decimal("500.000000")},
               {"name": "Lem", "unit": "kg", "stock": Decimal("2.5"), "minimum": Decimal("2.5")}]
        (text,) = recap.build(DAY, data(low=low))
        self.assertEqual(text, "🗓️ Rekap AIOS Sabtu 05-12-2026\nTidak ada catatan kemarin.\n\n"
                               "📉 Stok menipis (2 bahan, di bawah atau sama dengan batas)\n"
                               "- SH EF 600x1000: stok 400 lembar (batas 500 lembar)\n"
                               "- Lem: stok 2,5 kg (batas 2,5 kg)")
        (text,) = recap.build(DAY, data(low=low[:1], receipts=[receipt()]))
        self.assertIn("Tidak ada yang perlu dicek.\n📉 1 bahan stoknya menipis.\n", text)
        self.assertTrue(text.endswith("- SH EF 600x1000: stok 400 lembar (batas 500 lembar)"))

    def test_minimums_are_read_only_when_turned_on(self):
        self.assertNotIn("material_minimums", recap.recap_sql(DAY))
        self.assertIn("material_minimums", recap.recap_sql(DAY, minimums=True))
        seen = []
        recap.fetch(DAY, lambda *c: (seen.append(c), (1, ""))[1], minimums=True)
        self.assertIn("material_minimums", seen[0][-1])
        self.assertTrue(recap.minimums_enabled({"AIOS_STOCK_MINIMUMS_ENABLED": "1", "AIOS_GOODS_RECEIPT_ENABLED": "1"}))
        for environment in ({"AIOS_STOCK_MINIMUMS_ENABLED": "1"}, {"AIOS_GOODS_RECEIPT_ENABLED": "1"}, {}):
            self.assertFalse(recap.minimums_enabled(environment))

    def test_sales_orders_payments_and_due_bills(self):
        sales = dict(
            orders=[{"number": 3, "customer": "Irfan", "city": "Daleman", "direct": False,
                     "by": recap.operator_reference(8), "total": Decimal("3550000")},
                    {"number": 4, "customer": "Toko Jaya", "city": "Malang", "direct": True,
                     "by": recap.operator_reference(42), "total": Decimal("260000")}],
            payments=[{"number": 1, "customer": "Irfan", "amount": Decimal("1000000"), "method": "transfer",
                       "by": recap.operator_reference(42)}],
            bills=[{"number": 1, "customer": "Irfan", "city": "Daleman", "due": "09-07-2026", "late": 150,
                    "owed": Decimal("2550000")},
                   {"number": 3, "customer": "Irfan", "city": "Daleman", "due": "06-12-2026", "late": 0,
                    "owed": Decimal("3550000")},
                   {"number": 5, "customer": "Toko Jaya", "city": "Malang", "due": "08-12-2026", "late": -2,
                    "owed": Decimal("100000")}])
        (text,) = recap.build(DAY, data(**sales))
        self.assertEqual(text.split("\n")[:4], [
            "🗓️ Rekap AIOS Sabtu 05-12-2026",
            "0 barang masuk, 0 dibatalkan, 0 laporan sisa bahan, 0 pelanggan baru, 2 pesanan, 1 pembayaran.",
            "Tidak ada yang perlu dicek.",
            "💳 3 tagihan jatuh tempo, 1 sudah lewat."])
        for line in ("🧾 Pesanan dicatat (2, Rp3.810.000)",
                     "- P-0003 Irfan (Daleman) Rp3.550.000 (oleh Ani (Admin))",
                     "- P-0004 Toko Jaya (Malang) Rp260.000 · jual langsung (oleh Owner)",
                     "💰 Pembayaran dicatat (1, Rp1.000.000)",
                     "- P-0001 Irfan Rp1.000.000 transfer (oleh Owner)",
                     "💳 Tagihan jatuh tempo (3, belum dibayar Rp6.200.000)",
                     "- P-0001 Irfan (Daleman) Rp2.550.000 · jatuh tempo 09-07-2026 (⚠️ lewat 150 hari)",
                     "- P-0003 Irfan (Daleman) Rp3.550.000 · jatuh tempo 06-12-2026 (hari ini)",
                     "- P-0005 Toko Jaya (Malang) Rp100.000 · jatuh tempo 08-12-2026 (2 hari lagi)"):
            self.assertIn(line + "\n", text + "\n")
        (quiet,) = recap.build(DAY, data(bills=sales["bills"][:1]))
        self.assertEqual(quiet, "🗓️ Rekap AIOS Sabtu 05-12-2026\nTidak ada catatan kemarin.\n\n"
                                "💳 Tagihan jatuh tempo (1, belum dibayar Rp2.550.000)\n"
                                "- P-0001 Irfan (Daleman) Rp2.550.000 · jatuh tempo 09-07-2026 (⚠️ lewat 150 hari)")
        many = [dict(sales["bills"][0], number=n) for n in range(20)]
        (long,) = recap.build(DAY, data(bills=many))
        self.assertIn("... dan 5 lainnya. Ketik piutang di bot.", long)

    def test_a_sales_section_that_could_not_be_read_is_said(self):
        self.assertIn("Bagian penjualan (pesanan, pembayaran, tagihan jatuh tempo) gagal dibaca",
                      "\n".join(recap.build(DAY, data(sales_failed=True))))

    def test_sales_are_read_only_when_turned_on(self):
        self.assertNotIn("sales_orders", recap.recap_sql(DAY))
        query = recap.recap_sql(DAY, sales=True)
        self.assertIn("sales_orders", query)
        self.assertIn("DATE '2026-12-06' + 3", query)
        self.assertTrue(recap.sales_enabled({"AIOS_PRODUCTS_ENABLED": "1", "AIOS_GOODS_RECEIPT_ENABLED": "1"}))
        self.assertFalse(recap.sales_enabled({"AIOS_PRODUCTS_ENABLED": "1"}))

    def test_finance_yesterday_and_the_uncategorized_imports(self):
        finance = {"in_count": 2, "in_total": Decimal("3550000"), "out_count": 1, "out_total": Decimal("850000")}
        text = "\n".join(recap.build(DAY, data(finance=finance, uncategorized={"count": 385})))
        self.assertIn("💰 Keuangan usaha kemarin (dicatat)", text)
        self.assertIn("- masuk: 2 catatan, Rp3.550.000", text)
        self.assertIn("- keluar: 1 catatan, Rp850.000", text)
        self.assertIn("🏷 Belum dikategorikan: 385 catatan impor BCA", text)

    def test_a_quiet_day_still_names_the_uncategorized_imports(self):
        (text,) = recap.build(DAY, data(finance={"in_count": 0, "in_total": 0, "out_count": 0, "out_total": 0},
                                        uncategorized={"count": 3}))
        self.assertIn("Tidak ada catatan kemarin.", text)
        self.assertIn("Belum dikategorikan: 3 catatan impor", text)
        self.assertNotIn("Keuangan usaha kemarin", text)

    def test_a_finance_section_that_could_not_be_read_is_said(self):
        self.assertIn("Bagian keuangan gagal dibaca", "\n".join(recap.build(DAY, data(finance_failed=True))))

    def test_finance_is_read_only_when_asked_for(self):
        self.assertNotIn("finance_entries", recap.recap_sql(DAY))
        query = recap.recap_sql(DAY, finance=True)
        self.assertIn("finance_entries", query)
        self.assertIn("e.created_at >= ((DATE '2026-12-05')", query)

    def test_people_match_the_bot_references(self):
        from core.app.goods_receipt import operator_reference
        self.assertEqual(recap.operator_reference(123456), operator_reference(123456))

    def test_fetch_runs_read_only_and_parses_numbers_as_decimal(self):
        seen = []

        def runner(*command):
            seen.append(command)
            return 0, '{"owner": 42, "receipts": [{"qty": 2.500000}]}'
        result = recap.fetch(DAY, runner)
        self.assertEqual(result["receipts"][0]["qty"], Decimal("2.500000"))
        self.assertIn("PGOPTIONS=-c default_transaction_read_only=on", seen[0])
        self.assertIn("DATE '2026-12-05'", seen[0][-1])
        self.assertIn("DATE '2026-12-06'", seen[0][-1])
        self.assertIsNone(recap.fetch(DAY, lambda *c: (1, "")))
        with self.assertRaises(TypeError):
            recap.recap_sql("2026-12-05")

    def test_units_run_daily_at_eight_wib(self):
        timer = (ROOT / "deploy/systemd/aios-recap.timer").read_text()
        self.assertIn("OnCalendar=*-*-* 08:00:00 Asia/Jakarta", timer)
        self.assertIn("Persistent=true", timer)
        service = (ROOT / "deploy/systemd/aios-recap.service").read_text()
        self.assertIn("ExecStart=/usr/bin/python3 -I /opt/aios-src/scripts/admin/aios_daily_recap.py", service)


class MondayMapTests(unittest.TestCase):
    """Chief of Staff CS2: the AIOS map on Mondays, with made-up parts."""

    def parts(self, *rows):
        return recap.chief_of_staff.summary([recap.chief_of_staff.Part(*row) for row in rows])

    def test_the_map_lines(self):
        found = self.parts(("A1", "Uji", "Kerja satu", "selesai"), ("A2", "Uji", "Kerja dua", "berjalan"),
                           ("A3", "Uji", "Kerja tiga", "menunggu"), ("A4", "Uji", "Kerja empat", "ditunda"))
        text = recap.map_text(found)
        self.assertIn("AIOS 25% selesai (1 dari 4 bagian, target 90%).", text)
        self.assertIn("🔨 Sedang dikerjakan: Kerja dua", text)
        self.assertIn("⏳ Menunggu keputusan Owner: Kerja tiga", text)
        self.assertIn("💤 Ditunda sampai 90%: 1 pekerjaan", text)
        self.assertNotIn("Berikutnya", text)
        self.assertIsNone(recap.map_text(None))

    def test_at_the_mark_the_postponed_work_is_named(self):
        rows = [(f"A{n}", "Uji", f"Kerja {n}", "selesai") for n in range(9)] + [("B1", "Uji", "Kop nota", "ditunda")]
        text = recap.map_text(self.parts(*rows))
        self.assertIn("✅ Sudah mencapai target: yang ditunda boleh dikerjakan: Kop nota", text)

    def test_the_real_map_reads(self):
        self.assertIn("🗺️ Peta AIOS", recap.map_text(recap.chief_of_staff.load()))


class MondayIdeasTests(unittest.TestCase):
    """Pembuat Konten KT2: content ideas on Mondays, from made-up products."""

    ROWS = [{"name": "Produk Uji A", "stock": 50, "sold": 300, "drafts": 2, "drafted_week": False},
            {"name": "Produk Uji B", "stock": 900, "sold": 0, "drafts": 1, "drafted_week": False},
            {"name": "Produk Uji C", "stock": 0, "sold": 0, "drafts": 0, "drafted_week": False},
            {"name": "Produk Uji D", "stock": 400, "sold": 900, "drafts": 1, "drafted_week": True},
            {"name": "Produk Uji E", "stock": 10, "sold": 0, "drafts": 3, "drafted_week": False},
            {"name": "Produk Uji F", "stock": 999, "sold": 999, "drafts": 1, "drafted_week": False,
             "used_recently": True}]

    def test_the_ideas(self):
        found = recap.content_ideas.ideas(self.ROWS)
        self.assertEqual([(name, channel) for name, _, channel in found],
                         [("Produk Uji A", "instagram"), ("Produk Uji B", "tiktok"), ("Produk Uji E", "facebook"),
                          ("Produk Uji C", "youtube")])  # D drafted this week, F posted lately (KT3)
        self.assertEqual(found[0][1], recap.content_ideas.SOLD)
        self.assertEqual(found[3][1], recap.content_ideas.NEVER)
        text = recap.content_ideas.weekly_text(found)
        self.assertIn("1. Produk Uji A: paling laris 30 hari terakhir: ajak pembeli pesan lagi. Ketik: buat konten "
                      "Produk Uji A untuk instagram", text)
        self.assertNotIn("300", text)  # no numbers in the message
        self.assertIsNone(recap.content_ideas.weekly_text([]))

    def test_the_query_and_a_failed_read(self):
        sql = recap.ideas_sql(recap.date(2026, 12, 20))
        self.assertIn("content_drafts", sql)
        self.assertIn("DATE '2026-12-14'", sql)
        self.assertIn("DATE '2026-12-07'", sql)  # a draft marked used in the last 14 days
        self.assertNotIn("sale_price", sql)
        self.assertIsNone(recap.fetch_ideas(recap.date(2026, 12, 20), runner=lambda *command: (1, "")))
        out = '[{"name": "Produk Uji A", "stock": 5, "sold": 0, "drafts": 0, "drafted_week": false}]'
        self.assertIn("Produk Uji A", recap.fetch_ideas(recap.date(2026, 12, 20), runner=lambda *command: (0, out)))

    def test_cr3_campaign_plan_replaces_the_ideas(self):
        sql = recap.campaign_sql(recap.date(2026, 12, 27))
        self.assertIn("DATE '2026-12-28'", sql)
        self.assertIn("campaign_items", sql)
        calls = []

        def runner(*command):
            calls.append(command[-1])
            if "to_regclass" in command[-1]:
                return 0, "t"
            return 0, ('[{"plan_number": 2, "position": 1, "product_name": "Produk Uji A", "channel": "youtube", '
                       '"theme": "Kardus kuat akhir tahun", "done": true}]')

        text = recap.fetch_campaign(recap.date(2026, 12, 27), runner=runner)
        self.assertEqual(len(calls), 2)
        self.assertIn("🎨 Rencana kampanye minggu ini (K-2", text)
        self.assertIn("1. Produk Uji A · YouTube Shorts: Kardus kuat akhir tahun ✅ sudah dibuat", text)
        self.assertIsNone(recap.fetch_campaign(recap.date(2026, 12, 27), runner=lambda *command: (0, "f")))
        self.assertIsNone(recap.fetch_campaign(recap.date(2026, 12, 27), runner=lambda *command: (1, "")))
        empty = lambda *command: (0, "t") if "to_regclass" in command[-1] else (0, "[]")
        self.assertIsNone(recap.fetch_campaign(recap.date(2026, 12, 27), runner=empty))


if __name__ == "__main__":
    unittest.main()
