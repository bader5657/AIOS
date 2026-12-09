"""Import of the old PO workbook (rencana 8c) against a real disposable PostgreSQL.

Runs on the koreksi PO setup (migrations up to 0019), as on the server, with
the script's SQL sent as the schema owner like `docker exec ... psql`. Only
the tests below: the inherited suites run in their own modules.
"""
from datetime import date
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
import unittest.mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "unit/operations"))
from test_goods_receipt_postgres import OWNER, ROOT  # noqa: E402
from test_purchase_order_correction_postgres import PurchaseOrderCorrectionPostgresTests  # noqa: E402
from test_import_purchase_orders_excel import workbook  # noqa: E402

spec = importlib.util.spec_from_file_location("import_purchase_orders_excel",
                                              ROOT / "scripts/admin/import_purchase_orders_excel.py")
importer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(importer)

SUPPLIER = "PT. UNIVERSAL JASA KEMAS"


class PurchaseOrderImportPostgresTests(PurchaseOrderCorrectionPostgresTests):
    def setUp(self):
        super().setUp()
        self.folder = tempfile.TemporaryDirectory()
        self.path = workbook(str(Path(self.folder.name) / "po.xlsx"))

    def tearDown(self):
        self.folder.cleanup()
        super().tearDown()

    def database(self, statement):
        with self.admin() as connection:
            rows = connection.execute(statement).fetchall() if statement.lstrip().startswith("SELECT") \
                else connection.execute(statement) and []
        return json.dumps(rows[0][0], default=str) if rows else ""

    def run_import(self, *flags):
        with unittest.mock.patch("builtins.print") as printed:
            code = importer.main(["--supplier", SUPPLIER, *flags, self.path], database=self.database)
        self.assertEqual(code, 0)
        return printed.call_args[0][0]

    def test_old_pos_join_the_price_list_once_and_skip_the_one_typed_in_telegram(self):
        self.save(OWNER, 50)  # the 02-09-2026 PO, typed in Telegram (FOTO-003 in the workbook)
        self.assertTrue(self.run_import().startswith("UJI COBA"))
        self.assertEqual(self.query("SELECT count(*) FROM purchase_orders"), [(1,)])
        text = self.run_import("--apply")
        self.assertIn("Sudah ada di bot  : 1 (dilewati) FOTO-003 02-09-2026", text)
        self.assertEqual(self.query(
            "SELECT source_reference, order_date, dp_requested, created_by_actor_reference FROM purchase_orders "
            "WHERE source_reference LIKE 'excel-import:%' ORDER BY order_date"), [
            ("excel-import:FOTO-001", date(2025, 7, 31), 2125500, "excel-import"),
            ("excel-import:FOTO-002", date(2025, 8, 12), 1585000, "excel-import"),
            ("excel-import:FOTO-004", date(2026, 10, 30), None, "excel-import")])
        self.assertEqual(self.query("SELECT count(*), count(unit_price) FROM purchase_order_lines l "
                                    "JOIN purchase_orders o USING (order_id) "
                                    "WHERE o.source_reference LIKE 'excel-import:%'"), [(4, 3)])
        again = self.run_import("--apply")
        self.assertIn("Sudah diimpor     : 3 (dilewati)", again)
        self.assertEqual(self.query("SELECT count(*) FROM purchase_orders"), [(4,)])
        # The newest price wins; older ones stay as history.
        one = self.history.handle(OWNER, "harga 700x565")[0].text
        self.assertLess(one.index("30-10-2026: Rp1.936"), one.index("02-09-2026: Rp1.898"))
        self.assertIn("Rp1.417", self.history.handle(OWNER, "harga 630x550")[0].text)
        # koreksi po lists by when it was saved (imports at noon on their date) and can cancel an import.
        listing = self.orders.handle(OWNER, 60, "koreksi po")[0]
        self.assertEqual([row[0][0][:5] for row in listing.buttons], ["02-09", "30-10", "12-08", "31-07"])
        self.assertTrue(listing.buttons[1][0][0].endswith("Rp11.616.000+"))
        preview = self.orders.press(OWNER, listing.buttons[3][0][1])[0]
        self.orders.press(OWNER, preview.buttons[0][1])
        self.assertNotIn("Rp1.417", self.history.handle(OWNER, "harga 630x550")[0].text)
        # A cancelled import is not imported again.
        self.assertIn("Sudah diimpor     : 3 (dilewati)", self.run_import("--apply"))


def load_tests(loader, tests, pattern):
    names = [name for name in vars(PurchaseOrderImportPostgresTests) if name.startswith("test_")]
    return unittest.TestSuite(PurchaseOrderImportPostgresTests(name) for name in names)
