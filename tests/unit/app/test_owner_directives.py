import tempfile
import unittest
from pathlib import Path

from core.app import owner_directives
from core.app.owner_directives import EVERYONE, LEAD, block, for_agent, load, parse
from core.app.specialist_router import advice_instructions, howto_instructions

SAMPLE = """# Uji

| Kode | Arahan | Untuk |
|---|---|---|
| A1 | Aturan untuk semua. | semua |
| A2 | Aturan penasihat. | penasihat |
| A3 | Aturan dua agent. | cara, penasihat |
| B1 | Bukan arahan. | semua |
| Penasihat | bukan baris arahan | semua |
"""


class OwnerDirectiveTests(unittest.TestCase):
    def test_only_the_rows_of_the_table_are_directives(self):
        found = parse(SAMPLE)
        self.assertEqual([item.code for item in found], ["A1", "A2", "A3"])
        self.assertEqual(found[2].agents, frozenset({"cara", "penasihat"}))
        self.assertEqual(parse(""), ())
        self.assertEqual(parse(None), ())

    def test_each_agent_reads_the_rules_for_everyone_and_its_own(self):
        found = parse(SAMPLE)
        self.assertEqual([item.code for item in for_agent("penasihat", found)], ["A1", "A2", "A3"])
        self.assertEqual([item.code for item in for_agent("cara", found)], ["A1", "A3"])
        self.assertEqual([item.code for item in for_agent("lain", found)], ["A1"])

    def test_the_block_goes_before_the_instructions(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "arahan.md"
            path.write_text(SAMPLE, encoding="utf-8")
            text = block("cara", path)
            self.assertTrue(text.startswith(LEAD))
            self.assertIn("- Aturan untuk semua.\n", text)
            self.assertNotIn("Aturan penasihat.", text)
            self.assertEqual(block("cara", Path(folder) / "tidak-ada.md"), "")  # missing: agents work as before
            self.assertEqual(load(Path(folder) / "tidak-ada.md"), ())

    def test_the_document_holds_the_owners_directives(self):
        found = load()
        self.assertGreaterEqual(len(found), 8)
        self.assertEqual(len({item.code for item in found}), len(found))
        self.assertTrue(all(item.agents <= {EVERYONE, "penasihat", "cara"} for item in found))
        text = " ".join(item.text for item in found)
        self.assertIn("peringatan, bukan penolakan", text)
        self.assertIn("Jangan mengarang", text)
        for word in ("Rp", "@", "08"):  # no amounts, emails or phone numbers in the directives
            self.assertNotIn(word, text)

    def test_the_router_puts_the_directives_first(self):
        advice = advice_instructions("SARAN")
        self.assertTrue(advice.startswith(LEAD))
        self.assertTrue(advice.endswith("SARAN"))
        self.assertIn("Sebut risiko dengan jujur", advice)
        howto = howto_instructions()
        self.assertTrue(howto.startswith(LEAD))
        self.assertIn("Telegram hanya menerima laporan", howto)
        self.assertNotIn("Sebut risiko dengan jujur", howto)

    def test_the_path_is_the_repository_document(self):
        self.assertEqual(owner_directives.PATH.name, "arahan_owner.md")
        self.assertTrue(owner_directives.PATH.is_file())


if __name__ == "__main__":
    unittest.main()
