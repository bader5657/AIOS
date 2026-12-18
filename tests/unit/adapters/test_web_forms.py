import unittest

from core.adapters.web import forms

ORDER = ("Pesanan:\nPelanggan: Toko Uji (Kota Uji)\nTanggal: 01-12-2026\nTempo: 30 hari\nCatatan:\nBarang:\n"
         "Produk Uji A; 2.000\nProduk Uji B; 500; 2.800\nProduk Uji C;")
PRODUCT = ("Produk:\nNama: Produk Uji\nUkuran:\nHarga jual: 2.800\nSambungan: lem\nBeli jadi:\nIsi ikat:\nBahan:\n"
           "Kertas Uji; out 4\nLem Uji; 0,01 kg\nKerja:")


def values(parsed, changes=None):
    found = {}
    for number, item in enumerate(parsed[1]):
        if item[0] == "field":
            found[f"f{number}"] = item[2]
        elif item[0] == "section":
            for row, cells in enumerate(item[2]):
                for col, cell in enumerate(cells):
                    found[f"s{number}_{row}_{col}"] = cell
    found.update(changes or {})
    return found.get


class WebFormsTests(unittest.TestCase):
    def test_order_form_round_trip_and_change(self):
        parsed = forms.parse(ORDER)
        self.assertEqual(parsed[1][4], ("section", "Barang", [["Produk Uji A", "2.000"],
                                                              ["Produk Uji B", "500", "2.800"], ["Produk Uji C", ""]]))
        self.assertEqual(forms.header(parsed[1][4]), ["Produk", "Jumlah", "Harga"])
        same = forms.rebuild(parsed, values(parsed))
        self.assertEqual(same, ORDER.replace("\nProduk Uji C;", ""))  # A product with no amount is left out.
        changed = forms.rebuild(parsed, values(parsed, {"f2": "1 bulan", "s4_0_1": "2.500", "s4_3_0": "Produk Uji D",
                                                        "s4_3_1": "7;\nPesanan: palsu"}))
        self.assertIn("Tempo: 1 bulan", changed)
        self.assertIn("Produk Uji A; 2.500", changed)
        self.assertTrue(changed.endswith("Produk Uji D; 7, Pesanan: palsu"))  # No new line, no new cell.

    def test_product_form_with_two_sections(self):
        parsed = forms.parse(PRODUCT)
        kinds = [(item[0], item[1]) for item in parsed[1]]
        self.assertEqual(kinds[-2:], [("section", "Bahan"), ("section", "Kerja")])
        self.assertEqual(forms.rebuild(parsed, values(parsed)), PRODUCT)

    def test_simple_forms_and_non_forms(self):
        self.assertEqual(forms.parse("Produksi:\nProduk Uji A:\nProduk Uji B: 5")[1],
                         [("field", "Produk Uji A", ""), ("field", "Produk Uji B", "5")])
        customer = forms.parse("Masukkan data pelanggan:\n\nNama: Toko\nAlamat: Jalan Uji\nKota: Kota\nNo. Telp:\nKet:")
        self.assertEqual(len(customer[1]), 5)
        self.assertIsNone(forms.parse("Stok bahan:\nBahan Uji 12 kg"))  # No field: a list, not a form.
        self.assertIsNone(forms.parse("Halo"))
        self.assertIsNone(forms.parse("Pesanan P-2 sudah dicatat."))

    def test_field_names(self):
        self.assertTrue(forms.name_ok("f3") and forms.name_ok("s4_12_2"))
        self.assertFalse(forms.name_ok("c") or forms.name_ok("s4_1"))


if __name__ == "__main__":
    unittest.main()
