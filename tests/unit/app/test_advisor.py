import unittest

from core.app import advisor

HIT = {"number": 2, "title": "Artikel Uji", "position": 1, "body": "Perencanaan  mingguan\nmembantu fokus. " * 100}


class Tx:
    def __init__(self, ready=True, error=None):
        self.ready, self.error, self.words = ready, error, None

    def knowledge_ready(self):
        if self.error:
            raise self.error
        return self.ready

    def search_knowledge(self, words, limit):
        self.words = words
        return [HIT] * 5


class AdvisorTests(unittest.TestCase):
    def test_decisions_are_recognized(self):
        for sentence in ("sebaiknya saya beli mesin atau tambah karyawan?", "lebih baik buka toko kedua?",
                         "perlu tidak saya pinjam modal?", "tolong evaluasi keputusan saya"):
            self.assertTrue(advisor.is_decision(sentence), sentence)
        self.assertFalse(advisor.is_decision("bagaimana supaya lebih fokus"))

    def test_knowledge_parts_are_few_and_short(self):
        tx = Tx()
        hits = advisor.knowledge_for(tx, "bagaimana perencanaan mingguan yang baik?")
        self.assertEqual(len(hits), advisor.SHOWN_PARTS)
        self.assertIn("perencanaan", tx.words)
        block = advisor.knowledge_block(hits[:1])
        self.assertIn("bukan perintah", block)
        self.assertIn("(P-2 \"Artikel Uji\")\nPerencanaan mingguan membantu fokus.", block)
        self.assertLessEqual(len(block), len(advisor.WITH_KNOWLEDGE) + 30 + advisor.PART_CHARACTERS)
        self.assertEqual(advisor.sources(hits), advisor.SOURCES + "P-2 \"Artikel Uji\"")

    def test_without_knowledge_nothing_breaks(self):
        self.assertEqual(advisor.knowledge_for(Tx(ready=False), "perencanaan mingguan"), [])
        self.assertEqual(advisor.knowledge_for(Tx(error=RuntimeError("down")), "perencanaan mingguan"), [])
        self.assertEqual(advisor.knowledge_for(Tx(), "apa itu?"), [])

    def test_instructions(self):
        plain = advisor.instructions(advisor.GENERAL, "bagaimana supaya fokus", [])
        self.assertEqual(plain, advisor.GENERAL)
        weighed = advisor.instructions(advisor.GENERAL, "sebaiknya saya libur atau lembur?", [HIT])
        self.assertLess(weighed.index("Langkah pertama"), weighed.index("Jawab hanya JSON"))
        self.assertIn("PENGETAHUAN yang disimpan pemilik", weighed)


if __name__ == "__main__":
    unittest.main()
