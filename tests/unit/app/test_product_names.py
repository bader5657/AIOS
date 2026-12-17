import unittest
from core.app import product_names as n

class ProductNamesTests(unittest.TestCase):
    NAMES = ["Produk Uji Batik", "Produk Uji Batik Putih", "Produk Uji Polos", "Produk Lain"]

    def test_clean_ignores_list_marks_size_and_material_count(self):
        for written in ("- Produk Uji A · 29x16x11 cm", "Produk Uji A · 1 bahan", "  produk  uji a ",
                        "- produk uji a · 29x16x11 cm · 1 bahan", "• Produk Uji A"):
            with self.subTest(written=written):
                self.assertTrue(n.same(written, "Produk Uji A"))
        self.assertFalse(n.same("Produk Uji AB", "Produk Uji A"))
        self.assertEqual(n.find("- PRODUK UJI POLOS · 10x10", [(1, "Produk Uji Polos")]), (1, "Produk Uji Polos"))
        self.assertIsNone(n.find("Polos", [(1, "Produk Uji Polos")]))

    def test_similar_names(self):
        self.assertEqual(n.similar("Batik", self.NAMES)[:2], ["Produk Uji Batik", "Produk Uji Batik Putih"])
        self.assertIn("Produk Uji Polos", n.similar("Produk Uji Polso", self.NAMES))
        self.assertLessEqual(len(n.similar("Produk", self.NAMES)), 3)
        self.assertEqual(n.similar("zzz", self.NAMES), [])
        self.assertEqual(n.not_found("Batik", self.NAMES),
                         "produk \"Batik\" tidak ada. Yang mirip: Produk Uji Batik, Produk Uji Batik Putih")
        self.assertEqual(n.not_found("zzz", self.NAMES), "produk \"zzz\" tidak ada; ketik produk untuk melihat daftar")

    def test_kind(self):
        self.assertTrue(n.is_purchase(1000, 0))
        self.assertFalse(n.is_purchase(1000, 2))
        self.assertFalse(n.is_purchase(None, 0))


if __name__ == "__main__":
    unittest.main()
