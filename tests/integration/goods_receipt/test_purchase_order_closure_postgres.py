"""PO lama sudah diterima (migration 0020) against a real disposable PostgreSQL.

Runs on the 8c import setup (migrations up to 0019, old POs imported), with
0020 on top, as on the server. The script's SQL is sent as the schema owner
like `docker exec ... psql`. Only the tests below: the inherited suites run
in their own modules.
"""
import importlib.util
import json
from pathlib import Path
import sys
import unittest
import unittest.mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_goods_receipt_postgres import MIGRATIONS, OWNER, ROOT  # noqa: E402
from test_purchase_order_postgres import PO  # noqa: E402
from test_purchase_order_import_postgres import PurchaseOrderImportPostgresTests  # noqa: E402

spec = importlib.util.spec_from_file_location("close_old_purchase_orders",
                                              ROOT / "scripts/admin/close_old_purchase_orders.py")
closer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(closer)


class PurchaseOrderClosurePostgresTests(PurchaseOrderImportPostgresTests):
    def setUp(self):
        super().setUp()
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0020_purchase_order_closures.up.sql").read_text())

    def tearDown(self):
        with self.admin() as connection:
            if connection.execute("SELECT to_regclass('purchase_order_closures')").fetchone()[0] is not None:
                connection.execute((MIGRATIONS / "0020_purchase_order_closures.down.sql").read_text())
        super().tearDown()

    def closer_database(self, statement):
        with self.admin() as connection:
            if statement.lstrip().startswith("INSERT"):
                connection.execute(statement)
                return ""
            return json.dumps(connection.execute(statement).fetchone()[0], default=str)

    def run_close(self, *flags):
        with unittest.mock.patch("builtins.print") as printed:
            code = closer.main(["--until", "2026-10-31", *flags], database=self.closer_database)
        self.assertEqual(code, 0)
        return printed.call_args[0][0]

    def test_old_pos_are_marked_received_and_newer_ones_stay_open(self):
        self.save(OWNER, 50)  # 02-09-2026, typed in Telegram (FOTO-003 in the workbook)
        self.run_import("--apply")  # FOTO-001 31-07-2025, FOTO-002 12-08-2025, FOTO-004 30-10-2026
        self.save(OWNER, 51, PO.replace("02-09-2026", "01-12-2026"))  # a new PO, goods still to come
        with self.admin() as connection:  # FOTO-001 was cancelled with koreksi po
            connection.execute("INSERT INTO purchase_order_cancellations SELECT order_id, now(), 'test' "
                               "FROM purchase_orders WHERE source_reference = 'excel-import:FOTO-001'")
        text = self.run_close()
        self.assertTrue(text.startswith("UJI COBA"))
        self.assertIn("Ditandai diterima : 3 PO (2 dari Excel, 1 dari bot)", text)
        self.assertIn("Rentang tanggal   : 12-08-2025 s/d 30-10-2026", text)
        self.assertIn("PO dari bot       : 02-09-2026 PT. Universal Jasa Kemas", text)
        self.assertIn("Tetap terbuka     : 1 PO sesudah tanggal itu (01-12-2026)", text)
        self.assertEqual(self.query("SELECT count(*) FROM purchase_order_closures"), [(0,)])
        self.assertTrue(self.run_close("--apply").startswith("TUTUP OK"))
        self.assertEqual(self.query(
            "SELECT o.order_date::text, c.reason, c.closed_by_actor_reference FROM purchase_order_closures c "
            "JOIN purchase_orders o USING (order_id) ORDER BY o.order_date"), [
            ("2025-08-12", "received_before_tracking", "owner-confirmed-old-po"),
            ("2026-09-02", "received_before_tracking", "owner-confirmed-old-po"),
            ("2026-10-30", "received_before_tracking", "owner-confirmed-old-po")])
        again = self.run_close("--apply")
        self.assertIn("Ditandai diterima : 0 PO", again)
        self.assertIn("Sudah ditandai    : 3 (dilewati)", again)
        self.assertEqual(self.query("SELECT count(*) FROM purchase_order_closures"), [(3,)])
        # Closed POs are not changed and still give prices.
        self.assertEqual(self.query("SELECT count(*) FROM purchase_orders"), [(5,)])
        self.assertIn("30-10-2026: Rp1.936", self.history.handle(OWNER, "harga 700x565")[0].text)

    def test_a_date_not_yet_past_is_refused(self):
        with unittest.mock.patch("builtins.print"):
            self.assertEqual(closer.main(["--until", "31-10-2026"], database=self.closer_database), 2)
            self.assertEqual(closer.main(["--until", "2999-01-01"], database=self.closer_database), 2)


def load_tests(loader, tests, pattern):
    names = [name for name in vars(PurchaseOrderClosurePostgresTests) if name.startswith("test_")]
    return unittest.TestSuite(PurchaseOrderClosurePostgresTests(name) for name in names)
