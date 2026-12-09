from decimal import Decimal
import unittest

from core.app.purchase_order import grammage_text, input_kind, parse_order, preview_text, size_key, warnings
from core.app.purchase_order_photo import form_from_po_reading

FORM = ("PO pembelian:\nSupplier: PT A\nTanggal: 02-09-2026\nNo. PO:\nDP diminta: 19.584.000\nBarang:\n"
        "EF 1175x525 K125/M125/M125; 6.000; 2.882\n"
        "ef 700 X 565 tl k125 / m125 / m125; 6000 lbr; Rp1.898\n"
        "EF 1175x525 WK 150/M125/M125; 3.000; 3.496")


class PurchaseOrderFormTests(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual(input_kind(" Catat  PO "), "start")
        self.assertEqual(input_kind("batal po"), "cancel")
        self.assertEqual(input_kind("Hasil:\nPO pembelian:\nSupplier: A"), "form")
        for text in ("catat barang masuk", "po", "PO pembelian", None):
            self.assertIsNone(input_kind(text))

    def test_form_reads_category_size_grammage_and_prices(self):
        snapshot = parse_order(FORM)
        self.assertEqual(snapshot["supplier"], "PT A")
        self.assertEqual((snapshot["order_date"], snapshot["document_number"], snapshot["dp_requested"]),
                         ("2026-09-02", None, "19584000"))
        self.assertEqual([(i["name"], i["qty"], i["price"]) for i in snapshot["items"]], [
            ("SH EF 1175x525 K125/M125/M125", "6000", "2882"),
            ("SH EF 700x565 K125/M125/M125", "6000", "1898"),
            ("SH EF 1175x525 WK150/M125/M125", "3000", "3496")])
        self.assertEqual(warnings(snapshot), [])  # DP is exactly 50%

    def test_mistakes_name_the_line(self):
        cases = {
            "EF 1175x525 K125/M125/M125": "barang 1",
            "XX 1175x525 K125/M125/M125; 10": "tidak terbaca",
            "EF 1175x525 kraft; 10": "gramatur",
            "EF 1175x525 K125/M125/M125; 10,5": "jumlah",
            "EF 1175x525 K125/M125/M125; 10; dua ribu": "harga",
        }
        for line, hint in cases.items():
            with self.assertRaises(ValueError) as caught:
                parse_order("PO pembelian:\nSupplier: A\nBarang:\n" + line)
            self.assertIn(hint, caught.exception.hint)
        with self.assertRaises(ValueError):
            parse_order("PO pembelian:\nBarang:\nEF 100x100 K125/M125; 1")  # supplier required

    def test_grammage_and_size_key(self):
        self.assertEqual(grammage_text("TL K125/M125/M125"), "K125/M125/M125")
        self.assertEqual(grammage_text("wk 150 / m125/m125"), "WK150/M125/M125")
        self.assertEqual(size_key("SH EF 525x1175 K125"), size_key("sh ef 1175X525  k125"))

    def test_warnings_dp_missing_price_and_price_change(self):
        text = FORM.replace("19.584.000", "19.439.000").replace("; 3.496", "")
        snapshot = parse_order(text)
        found = warnings(snapshot, [("SH EF 525x1175 K125/M125/M125", Decimal(2000))], same_day=1)
        self.assertEqual(found[0], "⚠️ PO ganda? Sudah ada PO dari supplier ini dengan tanggal yang sama.")
        self.assertIn("⚠️ Barang 3: harga belum ada.", found)
        self.assertIn("⚠️ DP belum bisa diperiksa karena ada harga yang kosong.", found)
        self.assertIn("⚠️ Barang 1: harga Rp2.882, PO terakhir Rp2.000 (naik 44%).", found)
        snapshot = parse_order(FORM.replace("19.584.000", "19.439.000"))
        self.assertEqual(warnings(snapshot), [
            "⚠️ DP diminta Rp19.439.000, padahal 50% dari nilai PO Rp19.584.000 (selisih Rp145.000). "
            "Periksa kertasnya."])
        preview = preview_text(snapshot, warnings(snapshot))
        self.assertIn("💰 Nilai PO: Rp39.168.000\n💵 DP diminta: Rp19.439.000\n\n⚠️ Perlu dicek", preview)
        self.assertLess(len(preview), 4096)

    def test_photo_reading_becomes_the_form(self):
        reading = {"supplier": "PT. UNIVERSAL JASA KEMAS", "document_number": "", "date_text": "2 Sep 2026",
                   "category": "ef", "dp_text": "Rp 19.439.000,-", "unclear": ["DP: 19.439.000 atau 19.434.000"],
                   "items": [{"size_text": "UK 1175 x 525", "grammage_text": "TL K125/M125/M125",
                              "quantity_text": "6000 lbr", "price_text": "Rp. 2882"},
                             {"size_text": "700x565", "grammage_text": "?", "quantity_text": "6.000",
                              "price_text": ""}]}
        form, notes = form_from_po_reading(reading)
        snapshot = parse_order(form)
        self.assertEqual(snapshot["dp_requested"], "19439000")
        self.assertEqual([(i["name"], i["price"]) for i in snapshot["items"]], [
            ("SH EF 1175x525 K125/M125/M125", "2882"), ("SH EF 700x565 K125/M125/M125", None)])
        self.assertIn("⚠️ Gramatur barang 2 tidak terbaca; ditulis K125/M125/M125, ganti bila perlu.", notes)
        self.assertIn("⚠️ Kurang jelas di foto: DP 19.439.000 atau 19.434.000. Cocokkan dengan kertasnya.", notes)
        for written in ("po . 09/09/26", "PO. 02/09/2026", "02/09/26"):
            form, _ = form_from_po_reading(dict(reading, document_number=written))
            self.assertIn("No. PO: \n", form)
        form, _ = form_from_po_reading(dict(reading, document_number="PO-0912"))
        self.assertIn("No. PO: PO-0912\n", form)
        with self.assertRaises(ValueError):
            form_from_po_reading({"items": [{"size_text": "", "grammage_text": "", "quantity_text": "1",
                                             "price_text": ""}]})
