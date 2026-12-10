"""Satuan kodi dan ikat/coli (migration 0026, rencana No 10b-2) against a real
disposable PostgreSQL, on top of penjualan (0025) as on the server. Only the
tests below: the inherited suites run in their own modules.
"""
from decimal import Decimal
from pathlib import Path
import sys
import unittest

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_goods_receipt_postgres import MIGRATIONS, OWNER  # noqa: E402
from test_products_postgres import ADMIN  # noqa: E402
from test_sales_postgres import SalesPostgresTests  # noqa: E402

from core.app.sales_photo import form_from_sales_reading  # noqa: E402

PELANGI = "Produk:\nNama: Inner EF Pelangi\nHarga jual: 30.000 per kodi\nBeli jadi: 60.000 per ikat\nIsi ikat: 50"
NOTA = ("Pesanan:\nPelanggan: Toko Makmur\nTempo: 30 hari\nBarang:\nInner EF Pelangi; 40 kodi\n"
        "Inner EF Lea; 50 kd; 47.000")
BOXES = "Pesanan:\nPelanggan: Toko Jaya\nBarang:\nInner EF Lea; 120 box; 2.600\nInner EF Pelangi; 800 lbr"


class ProductUnitsPostgresTests(SalesPostgresTests):
    def setUp(self):
        super().setUp()
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0026_product_units.up.sql").read_text())

    def tearDown(self):
        with self.admin() as connection:
            if connection.execute("SELECT to_regclass('sales_orders')").fetchone()[0] is not None and \
                    connection.execute("SELECT 1 FROM information_schema.columns WHERE table_name = 'products' "
                                       "AND column_name = 'sale_unit'").fetchone() is not None:
                connection.execute((MIGRATIONS / "0026_product_units.down.sql").read_text())
        super().tearDown()

    def test_the_daily_nota_in_kodi_and_ikat(self):
        self.add_member(8, "admin")
        self.stock()
        self.say(OWNER, PELANGI)
        self.say(OWNER, "Produk:\nNama: Inner EF Lea\nBeli jadi: 2.000")
        self.assertEqual(self.query("SELECT sale_price, sale_unit, buy_price, buy_unit, pieces_per_bundle "
                                    "FROM products WHERE name = 'Inner EF Pelangi' AND is_active"),
                         [(Decimal(30000), "kodi", Decimal(60000), "ikat", 50)])
        self.assertIn("+40 kodi = 800 pcs → stok 800 pcs (40 kodi · 16 ikat)",
                      self.record(OWNER, "produksi Inner EF Pelangi 40 kodi")[0])
        self.assertIn("(harga Rp70.000 per ikat)", self.record(OWNER, "beli jadi Inner EF Pelangi 4 coli harga 70.000")[0])
        self.assertEqual(self.query("SELECT quantity_delta, unit_price, price_unit, price_unit_size "
                                    "FROM product_stock_movements WHERE kind = 'PURCHASE'"),
                         [(200, Decimal(70000), "ikat", 50)])
        self.assertEqual(self.query("SELECT buy_price, buy_unit FROM products WHERE name = 'Inner EF Pelangi' "
                                    "AND is_active"), [(Decimal(70000), "ikat")])
        (saved,) = self.sell(OWNER, NOTA)
        self.assertIn("- Inner EF Pelangi: 40 kodi (800 pcs) × Rp30.000/kodi = Rp1.200.000\n"
                      "- Inner EF Lea: 50 kodi (1.000 pcs) × Rp47.000/kodi = Rp2.350.000\n"
                      "Total: Rp3.550.000", saved)
        self.assertEqual(self.query("SELECT quantity, unit_price, unit, unit_size, unit_quantity "
                                    "FROM sales_order_lines ORDER BY line_number"),
                         [(800, Decimal(30000), "kodi", 20, Decimal(40)), (1000, Decimal(47000), "kodi", 20, Decimal(50))])
        self.assertIn("800 pcs (40 kodi · 16 ikat) → stok 200 pcs",
                      self.sell(OWNER, "Nota P-1 kirim:\nInner EF Pelangi; 16 coli")[0])
        self.assertIn("belum lunas Rp3.550.000", self.sell(OWNER, "pesanan Toko Makmur")[0])
        self.assertIn("lunas.", self.sell(ADMIN, "bayar P-1 3.550.000")[0])
        (boxes,) = self.sell(OWNER, BOXES)
        self.assertIn("120 box × Rp2.600/box = Rp312.000\n- Inner EF Pelangi: 800 lembar × Rp1.500/lembar", boxes)
        self.assertEqual(self.query("SELECT unit, unit_size, unit_quantity FROM sales_order_lines l "
                                    "JOIN sales_orders o USING (order_id) WHERE o.order_number = 2 ORDER BY line_number"),
                         [("box", 1, Decimal(120)), ("lembar", 1, Decimal(800))])
        with self.assertRaises(psycopg.errors.CheckViolation), self.admin() as connection:
            connection.execute("UPDATE sales_order_lines SET unit_quantity = 41 WHERE line_number = 1")

    def test_a_nota_photo_is_saved_only_on_simpan(self):
        self.stock()
        self.say(OWNER, PELANGI)
        reading = {"customer": "toko makmur", "place": "", "date_text": "10/12/26", "total_text": "1.200.000",
                   "items": [{"name_text": "Inner EF Pelangy", "quantity_text": "16 coli", "price_text": "",
                              "total_text": ""}]}
        form, preview = self.sales.prepare_read(OWNER, *form_from_sales_reading(reading))
        self.assertIn("16 ikat isi 50 (800 pcs) × Rp75.000/ikat = Rp1.200.000", preview.text)
        self.assertEqual(self.query("SELECT count(*) FROM sales_orders"), [(0,)])
        (saved,) = self.sales.press(OWNER, preview.buttons[0][1])
        self.assertIn("✅ Pesanan tersimpan.", saved.text)
        self.assertEqual(self.query("SELECT quantity, unit_price, unit, unit_size FROM sales_order_lines"),
                         [(800, Decimal(75000), "ikat", 50)])

    def test_the_down_migration_keeps_prices_per_piece(self):
        self.stock()
        self.say(OWNER, PELANGI)
        self.sell(OWNER, NOTA.replace("\nInner EF Lea; 50 kd; 47.000", ""))
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0026_product_units.down.sql").read_text())
        self.assertEqual(self.query("SELECT sale_price, buy_price FROM products WHERE name = 'Inner EF Pelangi' "
                                    "AND is_active"), [(Decimal(1500), Decimal(1200))])
        self.assertEqual(self.query("SELECT quantity, unit_price FROM sales_order_lines"), [(800, Decimal(1500))])


def load_tests(loader, tests, pattern):
    names = [name for name in vars(ProductUnitsPostgresTests) if name.startswith("test_")]
    return unittest.TestSuite(ProductUnitsPostgresTests(name) for name in names)
