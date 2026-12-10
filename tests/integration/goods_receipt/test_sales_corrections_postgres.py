"""Ubah pelanggan dan tanggal penjualan (migration 0027, rencana No 10b-5)
against a real disposable PostgreSQL, on top of satuan (0026) as on the
server, with the runtime role's grants. Only the tests below: the inherited
suites run in their own modules.
"""
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_goods_receipt_postgres import MIGRATIONS, OWNER, ROOT  # noqa: E402
from test_product_units_postgres import NOTA, PELANGI, ProductUnitsPostgresTests  # noqa: E402
from test_products_postgres import ADMIN  # noqa: E402

from core.app.goods_receipt import operator_reference  # noqa: E402

WIB = timezone(timedelta(hours=7))
CHANGES_GRANTS = (ROOT / "scripts/admin/sales_changes_runtime_role.sql").read_text()


class SalesCorrectionsPostgresTests(ProductUnitsPostgresTests):
    def setUp(self):
        super().setUp()
        with self.admin() as connection:  # the server has 0008 (customer phone)
            connection.execute("ALTER TABLE customers ADD COLUMN IF NOT EXISTS phone TEXT NULL")
        self.migrate()

    def migrate(self):
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0027_sales_corrections.up.sql").read_text())
            connection.execute(CHANGES_GRANTS.replace("aios_goods_receipt_runtime", '"' + self.role + '"'))

    def tearDown(self):
        with self.admin() as connection:
            if connection.execute("SELECT to_regclass('sales_changes')").fetchone()[0] is not None:
                connection.execute((MIGRATIONS / "0027_sales_corrections.down.sql").read_text())
        super().tearDown()

    def order(self):
        self.add_member(8, "admin")
        self.stock()
        self.say(OWNER, PELANGI)
        self.say(OWNER, "Produk:\nNama: Inner EF Lea\nBeli jadi: 2.000")
        self.sell(OWNER, NOTA.replace("Tempo: 30 hari", "Tanggal: 09-06-2026"))

    def test_customer_data_is_changed_and_logged(self):
        self.add_member(8, "admin")
        hint, form = self.sell(OWNER, "ubah pelanggan Toko Makmur")
        self.assertEqual(form, "Ubah pelanggan Toko Makmur (Surabaya):\nNama: Toko Makmur\nAlamat: Jl. A\n"
                               "Kota: Surabaya\nNo. Telp: \nKet: ")
        (changed, notice) = self.sell(ADMIN, "Ubah pelanggan Toko Makmur:\nAlamat: Jl. Mawar 5\nNo. Telp: 0812 345")
        self.assertIn("- Alamat: Jl. A → Jl. Mawar 5\n- No. Telp: (kosong) → 0812 345", changed)
        self.assertEqual(self.query("SELECT address, phone, city FROM customers WHERE customer_id = 'c1'"),
                         [("Jl. Mawar 5", "0812 345", "Surabaya")])
        self.assertEqual(self.query("SELECT kind, target, field, old_value, new_value, changed_by_actor_reference "
                                    "FROM sales_changes ORDER BY field"),
                         [("customer", "c1", "address", "Jl. A", "Jl. Mawar 5", operator_reference(8)),
                          ("customer", "c1", "phone", None, "0812 345", operator_reference(8))])
        self.assertIn("sudah ada pelanggan Toko Jaya",
                      self.sell(OWNER, "Ubah pelanggan Toko Makmur:\nNama: Toko Jaya\nKota: Malang")[0])

    def test_days_written_and_corrected(self):
        self.order()
        (note,) = self.sell(OWNER, "nota P-1 kirim 15-06-2026")
        self.assertIn("barang dikirim · 15-06-2026", note)
        self.sell(ADMIN, "bayar P-1 3.550.000 transfer")
        self.assertEqual(self.query("SELECT note_date FROM sales_notes"), [(date(2026, 6, 15),)])
        self.assertIn("✅ Tanggal pembayaran diubah.", self.sell(OWNER, "ubah tanggal bayar P-1 20-06-2026")[0])
        self.assertIn("✅ Tanggal nota diubah.", self.sell(ADMIN, "ubah tanggal N-1 16-06-2026")[0])
        self.assertIn("Jatuh tempo sekarang 10-07-2026.", self.sell(OWNER, "ubah tanggal P-1 10-06-2026")[0])
        (detail,) = self.sell(OWNER, "pesanan P-1")
        self.assertIn("Tanggal: 10-06-2026 · tempo 30 hari (jatuh tempo 10-07-2026)", detail)
        self.assertIn("Nota: N-0001 16-06 dikirim 1.800 pcs\nBayar: 20-06 Rp3.550.000 transfer\nLunas.", detail)
        self.assertEqual(self.query("SELECT kind, field, old_value, new_value FROM sales_changes ORDER BY changed_at"),
                         [("payment_date", "date", str(datetime.now(WIB).date()), "2026-06-20"),  # paid today
                          ("note_date", "date", "2026-06-15", "2026-06-16"),
                          ("order_date", "date", "2026-06-09", "2026-06-10")])

    def test_a_note_made_before_0027_keeps_its_day_and_the_down_migration(self):
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0027_sales_corrections.down.sql").read_text())
        self.order()
        self.sell(OWNER, "nota P-1 ambil")
        self.assertIn("migrasi 0027", self.sell(OWNER, "ubah tanggal N-1 15-06-2026")[0])
        self.migrate()
        self.assertEqual(self.query("SELECT note_date = (created_at AT TIME ZONE 'Asia/Jakarta')::date "
                                    "FROM sales_notes"), [(True,)])
        self.sell(OWNER, "Jual langsung:\nPelanggan: Toko Jaya\nTanggal: 01-06-2026\nBarang:\nInner EF Lea; 10; 2.600")
        self.assertEqual(self.query("SELECT note_date FROM sales_notes ORDER BY note_number"),
                         self.query("SELECT (created_at AT TIME ZONE 'Asia/Jakarta')::date FROM sales_notes "
                                    "WHERE note_number = 1") + [(date(2026, 6, 1),)])
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0027_sales_corrections.down.sql").read_text())
        self.assertIn("Nota: N-0001", self.sell(OWNER, "pesanan P-1")[0])

    def test_a_direct_sale_made_before_0027_moves_with_its_day(self):
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0027_sales_corrections.down.sql").read_text())
        self.add_member(8, "admin")
        self.stock()
        self.say(OWNER, "Produk:\nNama: Inner EF Lea\nBeli jadi: 2.000")
        self.sell(OWNER, "Jual langsung:\nPelanggan: Toko Jaya\nTanggal: 01-06-2026\nBarang:\nInner EF Lea; 10; 2.600")
        self.migrate()  # the note's day is filled in from when it was saved, not 01-06
        self.assertNotEqual(self.query("SELECT note_date FROM sales_notes"), [(date(2026, 6, 1),)])
        self.sell(OWNER, "ubah tanggal P-1 03-06-2026")
        self.assertEqual(self.query("SELECT note_date FROM sales_notes"), [(date(2026, 6, 3),)])
        self.assertEqual(self.query("SELECT DISTINCT paid_on FROM sales_payments"), [(date(2026, 6, 3),)])

    def test_amounts_stay_closed_to_the_runtime_role(self):
        for grant in ("UPDATE (amount) ON sales_payments", "UPDATE (customer_id) ON customers",
                      "UPDATE (mode) ON sales_notes", "UPDATE (new_value) ON sales_changes",
                      "DELETE ON sales_changes", "UPDATE (created_at) ON sales_payments",
                      "UPDATE (created_by_actor_reference) ON sales_payments",
                      "UPDATE (created_at) ON sales_notes", "UPDATE (order_number) ON sales_orders"):
            with self.subTest(grant=grant):
                with self.admin() as connection:
                    connection.execute(f'GRANT {grant} TO "{self.role}"')
                with self.assertRaisesRegex(PermissionError, "overprivileged"):
                    self.sell(OWNER, "pesanan")
                with self.admin() as connection:
                    connection.execute(f'REVOKE {grant.replace(" TO", "")} FROM "{self.role}"')
        self.assertTrue(self.sell(OWNER, "pesanan")[0].startswith("Belum ada pesanan."))


def load_tests(loader, tests, pattern):
    names = [name for name in vars(SalesCorrectionsPostgresTests) if name.startswith("test_")]
    return unittest.TestSuite(SalesCorrectionsPostgresTests(name) for name in names)
