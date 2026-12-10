from datetime import date, datetime, timezone
import unittest
from uuid import uuid4

from core.app import order_receipts as match
from core.app.goods_receipt import _cut

A, B = uuid4(), uuid4()


def line(order_id, number, width, length, grammage, quantity, received=0, day=date(2026, 9, 2), category="EF"):
    return {"order_id": order_id, "line_number": number, "category": category, "width": width,
            "length": length, "grammage": grammage, "quantity": quantity, "received": received,
            "order_date": day, "recorded_at": datetime(2026, 9, 2, tzinfo=timezone.utc),
            "document_number": None, "supplier_name": "PT. Universal Jasa Kemas",
            "material_name": f"SH {category} {width}x{length} {grammage}"}


def item(name, qty, unit="sheet"):
    return {"name": name, "qty": str(qty), "unit": unit, "price": None, "colly": None}


class OrderReceiptsTests(unittest.TestCase):
    def test_a_sheet_is_one_key_whatever_way_it_is_written(self):
        key = ("ef", 565, 700, "k125/m125/m125")
        self.assertEqual(match.sheet_key("SH EF 700x565 K125/M125/M125"), key)
        self.assertEqual(match.sheet_key("sh ef 565 X 700 k125 / m125/m125"), key)
        self.assertEqual(match.sheet_key("EF 565×700 K125/M125/M125"), key)
        self.assertEqual(match.line_key(line(A, 1, 700, 565, "K125/M125/M125", 6000)), key)
        self.assertEqual(match.sheet_key("Sheet E Flute 700x565 K125/M125/M125"), key)
        self.assertEqual(match.sheet_key("Sheet E-Flute 565 x 700 TL K125 / M125/M125"), key)
        self.assertEqual(match.sheet_key("SH EF 1175x525 WK 150/M125/M125"), ("ef", 525, 1175, "wk150/m125/m125"))
        self.assertEqual(match.sheet_key("Sheet Single Face 700x565 K125/M125")[0], "sf")
        self.assertIsNone(match.sheet_key("SH EF 700x565 tebal"))
        self.assertIsNone(match.sheet_key("Lem Pelangi"))
        self.assertNotEqual(match.sheet_key("SH SF 700x565 K125/M125/M125"), key)

    def test_status_follows_the_owner_tolerance(self):
        self.assertEqual(match.status(6000, 0), ("Belum diterima", ""))
        self.assertEqual(match.status(6000, 6000), ("Lengkap", ""))
        self.assertEqual(match.status(6000, 6150), ("Lengkap", "lebih 150 lembar"))
        self.assertEqual(match.status(6000, 5800), ("Lengkap", "kurang 200 lembar"))
        self.assertEqual(match.status(6000, 5799), ("Sebagian", ""))
        self.assertEqual(match.status(150, 100), ("Lengkap", "kurang 50 lembar"))

    def test_plan_takes_the_oldest_open_line_and_counts_one_note_in_turn(self):
        lines = [line(A, 1, 700, 565, "K125/M125/M125", 6000, received=5900),  # Lengkap already
                 line(A, 2, 1175, 525, "K125/M125/M125", 6000),
                 line(B, 1, 1175, 525, "K125/M125/M125", 6000, day=date(2026, 12, 1)),
                 line(B, 2, 700, 565, "K125/M125/M125", 6000, day=date(2026, 12, 1))]
        items = [item("SH EF 525x1175 K125/M125/M125", 6100), item("SH EF 1175x525 K125/M125/M125", 2000),
                 item("SH EF 700x565 K125/M125/M125", 100), item("Lem", 10, "kg"),
                 item("SH EF 700x565 K150/M125/M125", 500)]
        chosen = match.plan(items, lines)
        self.assertEqual([(c["order_id"], c["line_number"], c["received"]) if c else None for c in chosen],
                         [(A, 2, 0), (B, 1, 0), (B, 2, 0), None, None])
        self.assertEqual(match.warnings(items, chosen),
                         ['⚠️ "SH EF 700x565 K150/M125/M125": tidak ada PO untuk barang ini.'])
        block = match.preview_lines(items, chosen)
        self.assertEqual(block[:3], ["", "📋 Cocok dengan PO:",
                                     "1. PO 02-09-2026 — pesan 6.000 lembar, sudah datang 0 lembar → Lengkap "
                                     "(lebih 100 lembar)"])
        self.assertEqual(block[3], "2. PO 01-12-2026 — pesan 6.000 lembar, sudah datang 0 lembar → Sebagian "
                                   "(sisa 4.000 lembar)")

    def test_a_picked_complete_line_is_kept_because_the_owner_chose_it(self):
        done = line(A, 1, 700, 565, "K125/M125/M125", 6000, received=5900)  # Lengkap, PO A still open
        waiting = line(B, 1, 700, 565, "K125/M125/M125", 6000)
        sheet = item("SH EF 700x565 K125/M125/M125", 100)
        self.assertEqual(match.candidates(sheet, [done, waiting]), [done, waiting])
        self.assertEqual(match.plan([sheet], [done, waiting])[0]["order_id"], B)
        self.assertEqual(match.plan([sheet], [done, waiting], {"0": match.line_ref(done)})[0]["order_id"], A)

    def test_line_refs_differ_when_po_numbers_share_a_start(self):
        from uuid import UUID
        first, second = UUID("12345678" + "0" * 24), UUID("12345678" + "f" * 24)
        self.assertNotEqual(match.line_ref(line(first, 1, 700, 565, "K125", 1)),
                            match.line_ref(line(second, 1, 700, 565, "K125", 1)))
        self.assertLessEqual(len("bmp:19:" + match.line_ref(line(second, 99, 700, 565, "K125", 1))), 64)

    def test_one_sheet_written_both_ways_in_a_new_note_gets_one_name(self):
        items = [item("SH EF 700x565 K125/M125/M125", 100), item("sh ef 565x700 k125/m125/m125", 50)]
        named = match.uniform_names(items, [])
        self.assertEqual([x["name"] for x in named], ["SH EF 700x565 K125/M125/M125"] * 2)
        self.assertEqual(named[1]["written"], "sh ef 565x700 k125/m125/m125")

    def test_two_lines_of_one_note_fill_the_same_po_line(self):
        lines = [line(A, 1, 700, 565, "K125/M125/M125", 6000), line(B, 1, 700, 565, "K125/M125/M125", 6000)]
        items = [item("SH EF 700x565 K125/M125/M125", 5900), item("SH EF 700x565 K125/M125/M125", 3000)]
        chosen = match.plan(items, lines)
        self.assertEqual([(c["order_id"], c["received"]) for c in chosen], [(A, 0), (B, 0)])

    def test_status_text_lists_only_pos_not_yet_complete_and_stays_short(self):
        self.assertEqual(match.status_text([line(A, 1, 700, 565, "K125/M125/M125", 6000, received=6000)]),
                         "Semua PO sudah lengkap diterima. 👍")
        many = [line(uuid4(), 1, 700, 565, "K125/M125/M125", 6000) for _ in range(80)]
        text = match.status_text(many)
        self.assertTrue(text.startswith("📦 Sisa PO (80 PO belum lengkap"))
        self.assertLessEqual(len(text), match.STATUS_LIMIT)
        self.assertRegex(text, r"\.\.\. dan [0-9]+ PO lain$")

    def test_the_po_block_is_cut_with_a_count(self):
        block = ["", "📋 Cocok dengan PO:"] + [f"{n}. " + "x" * 50 for n in range(1, 21)]
        cut = _cut(block, 300)
        self.assertLessEqual(len("\n".join(cut)), 300)
        self.assertRegex(cut[-1], r"^\.\.\. dan [0-9]+ lainnya$")
        self.assertEqual(_cut(block, 30), [])
        self.assertEqual(_cut(block[:4], 3900), block[:4])


if __name__ == "__main__":
    unittest.main()
