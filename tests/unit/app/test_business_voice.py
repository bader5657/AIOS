"""CR5: the business's way of speaking, set by the Owner and read by the content writers."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core.app import business_voice, content


class BusinessVoiceTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.TemporaryDirectory()
        self.addCleanup(self.root.cleanup)
        self.path = Path(self.root.name) / "settings" / "gaya.json"

    def test_nothing_set_adds_nothing(self):
        self.assertEqual(business_voice.load(self.path), {})
        self.assertEqual(business_voice.block(self.path), "")
        self.assertEqual(business_voice.fixed_tags(self.path), [])

    def test_saved_style_reaches_the_instructions(self):
        self.assertIsNone(business_voice.save({"sapaan": " Kak ", "slogan": "Kemasan Uji Kuat",
                                               "tagar": "kardusuji, #KemasanUji kardusuji", "hindari": "termurah"},
                                              self.path))
        self.assertEqual(business_voice.load(self.path)["tagar"], "#kardusuji #KemasanUji")
        text = business_voice.block(self.path)
        for part in ('"Kak"', "Kemasan Uji Kuat", "#kardusuji #KemasanUji", "termurah"):
            self.assertIn(part, text)
        self.assertEqual(business_voice.fixed_tags(self.path), ["#kardusuji", "#KemasanUji"])
        self.assertIsNone(business_voice.save({}, self.path))  # all empty clears it
        self.assertEqual(business_voice.block(self.path), "")

    def test_no_numbers_links_or_prices(self):
        for field, text in (("slogan", "WA 0812-0000-0000"), ("ciri", "lihat https://contoh.uji"),
                            ("slogan", "mulai Rp 2.800"), ("hindari", "50rb"),
                            ("slogan", "ikuti instagram.com/tokouji"), ("ciri", "kunjungi tokouji.id")):
            self.assertIn("Tidak disimpan", business_voice.save({field: text}, self.path))
        self.assertFalse(self.path.exists())
        self.assertIsNone(business_voice.save({"slogan": "Kotak 20x20 siap kirim"}, self.path))

    def test_a_draft_always_has_the_fixed_tags(self):
        business_voice.save({"tagar": "#kardusuji"}, self.path)
        with mock.patch.object(business_voice, "PATH", self.path):
            body = content.draft_text("Instagram", {"pendek": "Kardus kuat siap kirim.", "tagar": ["#kardus"]})
            self.assertIn("#kardusuji #kardus", body)
            business_voice.save({"tagar": "#ProdukUjiA #kardusuji"}, self.path)
            body = content.draft_text("Instagram", {"pendek": "Kardus kuat.", "tagar": ["#kardus"]}, ("Produk Uji A",))
        self.assertNotIn("ProdukUjiA", body)  # a fixed tag with a product name is cut like the AI's own
        self.assertIn("#kardusuji #kardus", body)


if __name__ == "__main__":
    unittest.main()
