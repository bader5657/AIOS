import unittest

from core.app.category_habits import Habits, key


class CategoryHabitsTests(unittest.TestCase):
    def test_bank_words_and_numbers_do_not_count(self):
        self.assertEqual(key("TRSF E-BANKING DB 1212/FTSCY/WS95051 25000.00 TOKO UJI"), frozenset({"TOKO", "UJI"}))
        self.assertEqual(key("BIAYA ADM"), frozenset({"BIAYA", "ADM"}))
        self.assertEqual(key("1234 / 5678"), frozenset())
        self.assertEqual(key(None), frozenset())

    def test_usual_means_twice_and_more_than_any_other(self):
        habits = Habits([("OUT", "TOKO UJI 1", "bahan baku"), ("OUT", "trsf toko uji 2", "bahan baku"),
                         ("OUT", "TOKO UJI", "lain usaha"), ("IN", "TOKO UJI", "penjualan"),
                         ("OUT", "SUPPLIER DUA", "bahan baku"), ("OUT", "SUPPLIER DUA", "ongkir")])
        self.assertEqual(habits.usual("OUT", "TRSF E-BANKING TOKO UJI 99"), "bahan baku")
        self.assertIsNone(habits.usual("IN", "TOKO UJI"))  # once only
        self.assertIsNone(habits.usual("OUT", "SUPPLIER DUA"))  # a tie is no habit
        self.assertIsNone(habits.usual("OUT", "12345"))


if __name__ == "__main__":
    unittest.main()
