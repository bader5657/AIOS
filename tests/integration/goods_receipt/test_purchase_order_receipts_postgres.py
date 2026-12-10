"""Surat jalan dicocokkan dengan PO (migration 0021, rencana 8d) against a real
disposable PostgreSQL.

Runs on the PO lama setup (migrations up to 0020), with 0021 and its grants
on top, as on the server. Only the tests below: the inherited suites run in
their own modules.
"""
from pathlib import Path
import sys
import unittest

import psycopg
from psycopg import sql

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_goods_receipt_postgres import MIGRATIONS, OWNER, ROOT  # noqa: E402
from test_purchase_order_postgres import PO  # noqa: E402
from test_purchase_order_closure_postgres import PurchaseOrderClosurePostgresTests  # noqa: E402

from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions  # noqa: E402
from core.app.goods_receipt import GoodsReceipt  # noqa: E402
from core.app.order_receipts import NOT_INSTALLED  # noqa: E402
from core.app.goods_export import GoodsExport  # noqa: E402
from datetime import date  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "unit/app"))
from test_xlsx import cells  # noqa: E402

MATCH_GRANTS = (ROOT / "scripts/admin/purchase_order_receipts_runtime_role.sql").read_text()
NOTE = ("Supplier: PT Universal Jasa Kemas\nNo. Surat Jalan: {number}\nTanggal: 05-09-2026\nBarang:\n{items}")


class PurchaseOrderReceiptsPostgresTests(PurchaseOrderClosurePostgresTests):
    def setUp(self):
        super().setUp()
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0021_purchase_order_receipts.up.sql").read_text())
            connection.execute(MATCH_GRANTS.replace("aios_goods_receipt_runtime", '"' + self.role + '"'))
        self.app = GoodsReceipt(PostgresGoodsReceiptTransactions(self.dsn), minimums=True, orders=True)

    def tearDown(self):
        with self.admin() as connection:
            if connection.execute("SELECT to_regclass('purchase_order_receipts')").fetchone()[0] is not None:
                connection.execute((MIGRATIONS / "0021_purchase_order_receipts.down.sql").read_text())
        super().tearDown()

    def note(self, message_id, number, *items):
        preview = self.app.handle(OWNER, message_id, NOTE.format(number=number, items="\n".join(items)))
        self.assertIn("konfirmasi_barang", preview, preview)
        self.app.handle(OWNER, message_id + 1, "konfirmasi_barang " + self.token(preview))
        return preview

    def status(self, message_id):
        return self.orders.handle(OWNER, message_id, "sisa po")[0].text

    def test_sheets_go_to_the_oldest_open_po_and_cancelled_notes_stop_counting(self):
        self.save(OWNER, 50)  # 02-09-2026: 1175x525 K125 6.000, 700x565 6.000, 1175x525 WK150 3.000
        self.save(OWNER, 51, PO.replace("02-09-2026", "01-12-2026"))
        first = self.note(60, "SJ-1",
                          "Sheet E Flute 525x1175 K125 / M125/M125; 6.150 lembar",  # as printed, size reversed
                          "SH EF 700x565 K125/M125/M125; 2.000 lembar",
                          "Lem Pelangi; 10 kg",
                          "SH SF 900x900 K150/M125; 500 lembar")
        self.assertIn("📋 Cocok dengan PO:\n"
                      "1. PO 02-09-2026 — pesan 6.000 lembar, sudah datang 0 lembar → Lengkap (lebih 150 lembar) · harga PO Rp2.882\n"
                      "2. PO 02-09-2026 — pesan 6.000 lembar, sudah datang 0 lembar → Sebagian "
                      "(sisa 4.000 lembar)", first)
        self.assertIn('⚠️ "SH SF 900x900 K150/M125": tidak ada PO untuk barang ini.', first)
        # Stored under one uniform name; the note's own words are kept with the line.
        self.assertEqual(self.query(
            "SELECT candidate_material_description, canonical_display_name, m.name FROM material_receipt_items i "
            "JOIN material_stock m USING (material_id) WHERE line_number = 1"),
            [("Sheet E Flute 525x1175 K125/M125/M125", "SH EF 525x1175 K125/M125/M125",
              "SH EF 525x1175 K125/M125/M125")])
        self.assertNotIn('"Lem Pelangi": tidak ada PO', first)
        self.assertEqual(self.query(
            "SELECT o.order_date::text, p.line_number, i.total_qty::int FROM purchase_order_receipts p "
            "JOIN purchase_orders o USING (order_id) JOIN material_receipt_items i USING (receipt_item_id) "
            "ORDER BY p.line_number"), [("2026-09-02", 1, 6150), ("2026-09-02", 2, 2000)])
        # The 02-09 line 1 is Lengkap now, so the next one goes to 01-12; 3.900 more is
        # 100 short of 6.000 on 02-09, which counts as Lengkap.
        second = self.note(62, "SJ-2", "SH EF 1175x525 K125/M125/M125; 3.000 lembar",
                           "SH EF 700x565 K125/M125/M125; 3.900 lembar")
        self.assertIn("1. PO 01-12-2026 — pesan 6.000 lembar, sudah datang 0 lembar → Sebagian "
                      "(sisa 3.000 lembar)", second)
        self.assertIn("2. PO 02-09-2026 — pesan 6.000 lembar, sudah datang 2.000 lembar → Lengkap "
                      "(kurang 100 lembar)", second)
        status = self.status(70)
        self.assertTrue(status.startswith("📦 Sisa PO (2 PO belum lengkap, terlama di atas):"), status)
        self.assertIn("- SH EF 1175x525 K125/M125/M125: pesan 6.000 lembar, datang 6.150 lembar → Lengkap "
                      "(lebih 150 lembar)", status)
        self.assertIn("- SH EF 700x565 K125/M125/M125: pesan 6.000 lembar, datang 5.900 lembar → Lengkap "
                      "(kurang 100 lembar)", status)
        self.assertIn("- SH EF 1175x525 K125/M125/M125: pesan 6.000 lembar, datang 3.000 lembar → Sebagian "
                      "(sisa 3.000 lembar)", status)
        self.assertIn("- SH EF 1175x525 WK150/M125/M125: pesan 3.000 lembar, datang 0 lembar → Belum diterima",
                      status)
        # Cancelling SJ-2 (newest first in koreksi) gives its sheets back to the POs.
        (preview,) = self.correction.press(OWNER, self.first_note())
        self.correction.press(OWNER, preview.buttons[0][1])
        status = self.status(71)
        self.assertIn("pesan 6.000 lembar, datang 2.000 lembar → Sebagian (sisa 4.000 lembar)", status)
        self.assertNotIn("datang 3.000 lembar", status)
        # A closed PO is never matched: WK150 then goes to 01-12.
        with self.admin() as connection:
            connection.execute("INSERT INTO purchase_order_closures SELECT order_id, 'received_before_tracking', "
                               "now(), 'test' FROM purchase_orders WHERE order_date = '2026-09-02'")
        third = self.note(80, "SJ-3", "SH EF 1175x525 WK 150/M125/M125; 3.000 lembar")
        self.assertIn("1. PO 01-12-2026 — pesan 3.000 lembar, sudah datang 0 lembar → Lengkap", third)
        self.assertTrue(self.status(82).startswith("📦 Sisa PO (1 PO belum lengkap"))
        # Matches are add-only for the runtime role.
        with self.assertRaises(psycopg.errors.InsufficientPrivilege), psycopg.connect(self.dsn) as connection:
            connection.execute("DELETE FROM purchase_order_receipts")

    def test_complete_pos_are_left_out_of_the_query_not_cut_off(self):
        with self.admin() as connection:  # three older POs, one sheet each
            connection.execute("""
                INSERT INTO purchase_orders SELECT md5(n::text)::uuid, 'PT. Universal Jasa Kemas',
                    DATE '2026-11-01', NULL, NULL, now(), 'test:' || n, 'test' FROM generate_series(1, 3) n;
                INSERT INTO purchase_order_lines SELECT md5(n::text)::uuid, 1, 'EF', 500 + n, 600,
                    'K125/M125/M125', 'SH EF ' || (500 + n) || 'x600 K125/M125/M125', 1000, NULL
                    FROM generate_series(1, 3) n;""")
        self.save(OWNER, 50, PO.replace("02-09-2026", "01-12-2026"))
        self.note(60, "SJ-0", *[f"SH EF {500 + n}x600 K125/M125/M125; 1.000 lembar" for n in (1, 2)],
                  "SH EF 503x600 K125/M125/M125; 300 lembar")
        with PostgresGoodsReceiptTransactions(self.dsn)() as tx:
            lines = tx.open_order_lines(200)
        self.assertEqual([(line["material_name"], line["received"]) for line in lines], [
            ("SH EF 503x600 K125/M125/M125", 300),  # Sebagian: still waits
            ("SH EF 1175x525 K125/M125/M125", 0), ("SH EF 700x565 K125/M125/M125", 0),
            ("SH EF 1175x525 WK150/M125/M125", 0)])
        self.assertTrue(self.status(70).startswith("📦 Sisa PO (2 PO belum lengkap"))

    def test_another_po_or_none_can_be_picked_and_po_prices_value_the_note(self):
        self.save(OWNER, 50)  # 02-09-2026, 700x565 at Rp1.898
        self.save(OWNER, 51, PO.replace("02-09-2026", "01-12-2026").replace("1898", "1950"))
        preview = self.app.handle(OWNER, 60, NOTE.format(
            number="SJ-1", items="SH EF 700x565 K125/M125/M125; 2.000 lembar\n"
                                 "SH EF 1175x525 K125/M125/M125; 1.000 lembar; 3.000"))
        self.assertTrue(preview.choose)
        self.assertIn("1. PO 02-09-2026 — pesan 6.000 lembar, sudah datang 0 lembar → Sebagian "
                      "(sisa 4.000 lembar) · harga PO Rp1.898", preview)
        self.assertIn("💰 Nilai dari harga PO: Rp3.796.000", preview)
        self.assertIn('⚠️ "SH EF 1175x525 K125/M125/M125": harga Rp3.000, di PO Rp2.882.', preview)
        token = self.token(preview)
        choices = self.app.handle(OWNER, 61, "ganti_po " + token)
        labels = [row[0][0] for row in choices.buttons]
        self.assertEqual(labels, ["✅ 1. PO 02-09-2026 · sisa 6.000 lembar", "1. PO 01-12-2026 · sisa 6.000 lembar",
                                  "1. Tanpa PO", "✅ 2. PO 02-09-2026 · sisa 6.000 lembar",
                                  "2. PO 01-12-2026 · sisa 6.000 lembar", "2. Tanpa PO"])
        from unittest import mock
        with mock.patch("core.app.goods_receipt.CHOICE_BUTTONS", 4):  # more sheets than buttons: pages
            first = self.app.handle(OWNER, 61, "ganti_po " + token)
            self.assertEqual([row[0] for row in first.buttons][-1],
                             ("➡️ Lembaran berikutnya (2 dst.)", f"ganti_po {token} 1"))
            second = self.app.handle(OWNER, 61, f"ganti_po {token} 1")
            self.assertEqual([row[0][0] for row in second.buttons],
                             ["✅ 2. PO 02-09-2026 · sisa 6.000 lembar", "2. PO 01-12-2026 · sisa 6.000 lembar",
                              "2. Tanpa PO"])
            self.assertIn("tidak berlaku", self.app.handle(OWNER, 61, f"ganti_po {token} 9"))
        again = self.app.handle(OWNER, 62, choices.buttons[1][0][1])  # item 1 to 01-12
        self.assertIn("1. PO 01-12-2026 — pesan 6.000 lembar, sudah datang 0 lembar → Sebagian "
                      "(sisa 4.000 lembar) · harga PO Rp1.950", again)
        self.assertEqual(self.token(again), token)  # the same draft
        none = self.app.handle(OWNER, 63, choices.buttons[5][0][1])  # item 2 without PO
        self.assertIn('"SH EF 1175x525 K125/M125/M125": tidak ada PO untuk barang ini.', none)
        self.assertNotIn("di PO", none)
        self.app.handle(OWNER, 64, "konfirmasi_barang " + token)
        self.assertEqual(self.query(
            "SELECT o.order_date::text, p.line_number FROM purchase_order_receipts p JOIN purchase_orders o "
            "USING (order_id)"), [("2026-12-01", 2)])
        # The PO price is the note's price: price list and purchase report follow it.
        self.assertEqual(self.query(
            "SELECT line_number, unit_price::int, line_total::int FROM material_receipt_items ORDER BY line_number"),
            [(1, 1950, 3900000), (2, 3000, 3000000)])
        # A stale or foreign pick is refused; an unknown line is not stored.
        self.assertIn("tidak berlaku", self.app.handle(OWNER, 65, choices.buttons[0][0][1]))

    def test_the_unified_export_reads_pos_receipts_and_closures(self):
        self.save(OWNER, 50)  # 02-09-2026
        self.save(OWNER, 51, PO.replace("02-09-2026", "01-12-2026"))
        self.note(60, "SJ-1", "SH EF 700x565 K125/M125/M125; 2.000 lembar")
        with self.admin() as connection:
            connection.execute("INSERT INTO purchase_order_closures SELECT order_id, 'received_before_tracking', "
                               "now(), 'test' FROM purchase_orders WHERE order_date = '2026-09-02'")
        export = GoodsExport(PostgresGoodsReceiptTransactions(self.dsn), today=lambda: date(2026, 9, 10))
        (document,) = export.handle(OWNER, "ekspor")
        self.assertTrue(document.caption.startswith("PO September 2026: 1 PO, Rp39.168.000."), document.caption)
        order = cells(document.data, 2)
        self.assertEqual([order[f"{c}3"][0] for c in "GJMNO"], ["565x700", "6000", "2000", "0", "Diterima (lama)"])
        history = cells(document.data, 8)
        self.assertEqual(history["A5"][0], "2026-12")  # every PO, oldest first
        (document,) = export.handle(OWNER, "ekspor po 12-2026")
        order = cells(document.data)
        self.assertEqual([order[f"{c}2"][0] for c in "BJMO"], ["46357", "6000", "0", "Belum diterima"])

    def test_a_note_from_a_supplier_without_po_is_saved_with_a_warning(self):
        preview = self.note(60, "SJ-9", "SH EF 700x565 K125/M125/M125; 2.000 lembar")
        self.assertNotIn("Cocok dengan PO", preview)
        self.assertIn("tidak ada PO untuk barang ini", preview)
        self.assertEqual(self.query("SELECT count(*) FROM material_receipts"), [(1,)])
        self.assertEqual(self.query("SELECT count(*) FROM purchase_order_receipts"), [(0,)])
        self.assertEqual(self.status(61), "Semua PO sudah lengkap diterima. 👍")

    def test_matches_need_the_migration_and_an_add_only_role(self):
        self.save(OWNER, 50)
        for grant in ("UPDATE ON purchase_order_receipts", "INSERT ON purchase_order_closures"):
            with self.admin() as connection:
                connection.execute(sql.SQL("GRANT " + grant + " TO {}").format(sql.Identifier(self.role)))
            with self.assertRaises(PermissionError):
                self.status(60)
            with self.admin() as connection:
                connection.execute(sql.SQL("REVOKE " + grant + " FROM {}").format(sql.Identifier(self.role)))
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0021_purchase_order_receipts.down.sql").read_text())
        self.assertEqual(self.status(61), NOT_INSTALLED)
        preview = self.note(62, "SJ-1", "SH EF 700x565 K125/M125/M125; 2.000 lembar")
        self.assertNotIn("Cocok dengan PO", preview)
        self.assertNotIn("tidak ada PO", preview)
        self.assertEqual(self.query("SELECT count(*) FROM material_receipts"), [(1,)])


def load_tests(loader, tests, pattern):
    names = [name for name in vars(PurchaseOrderReceiptsPostgresTests) if name.startswith("test_")]
    return unittest.TestSuite(PurchaseOrderReceiptsPostgresTests(name) for name in names)
