import tempfile
import unittest
from pathlib import Path

from core.app import chief_of_staff
from core.app.chief_of_staff import headline, load, parse, reached, summary, with_status

SAMPLE = """# Uji

| Kode | Bagian | Pekerjaan | Status |
|---|---|---|---|
| A1 | Uji | Pekerjaan satu | selesai |
| A2 | Uji | Pekerjaan dua | berjalan |
| A3 | Uji | Pekerjaan tiga | ditunda |
| A4 | Uji | Pekerjaan empat | belum |
| A5 | Uji | Status lain | kira-kira |
| Kode | Bagian | Pekerjaan | Status |
"""


class ChiefOfStaffTests(unittest.TestCase):
    def test_only_rows_with_a_known_status_are_parts(self):
        found = parse(SAMPLE)
        self.assertEqual([part.code for part in found], ["A1", "A2", "A3", "A4"])
        self.assertEqual(parse(None), ())

    def test_the_percent_counts_only_finished_parts_rounded_down(self):
        found = summary(parse(SAMPLE))
        self.assertEqual((found.percent, found.done, found.total), (25, 1, 4))
        self.assertEqual(summary(()).percent, 0)
        def parts(done):
            return ([chief_of_staff.Part(f"A{n}", "U", "P", "selesai") for n in range(done)]
                    + [chief_of_staff.Part(f"B{n}", "U", "P", "belum") for n in range(1000 - done)])
        self.assertEqual(summary(parts(899)).percent, 89)
        self.assertFalse(reached(summary(parts(899))))
        self.assertTrue(reached(summary(parts(900))))

    def test_later_parts_are_shown_but_not_counted(self):
        found = summary(parse(SAMPLE + "| A6 | Uji | Bila dibutuhkan | nanti |\n"))
        self.assertEqual((found.percent, found.done, found.total), (25, 1, 4))
        self.assertEqual([part.code for part in with_status(found, "nanti")], ["A6"])

    def test_the_headline_names_the_work_in_progress(self):
        found = summary(parse(SAMPLE))
        self.assertEqual(headline(found), "AIOS 25% selesai (target 90%) · sekarang: Pekerjaan dua")
        self.assertEqual([part.code for part in with_status(found, "ditunda")], ["A3"])

    def test_a_missing_or_empty_document_gives_no_map(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertIsNone(load(Path(folder) / "tidak-ada.md"))
            empty = Path(folder) / "kosong.md"
            empty.write_text("# Kosong\n", encoding="utf-8")
            self.assertIsNone(load(empty))

    def test_the_real_map_is_readable_and_keeps_the_owners_postponed_work(self):
        found = load()
        self.assertIsNotNone(found)
        # The Owner's postponed work (N3 = A8, WD8 = W3) stays on the map until done; started at 90% (2026-12-22).
        codes = {part.code for part in found.parts if part.status in ("ditunda", "berjalan", "selesai")}
        self.assertTrue({"A8", "W3"} <= codes)
        self.assertEqual(len({part.code for part in found.parts}), len(found.parts))
        self.assertEqual(found.total, len(found.parts) - len(with_status(found, "nanti")))


if __name__ == "__main__":
    unittest.main()
