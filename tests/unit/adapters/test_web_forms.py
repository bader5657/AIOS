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

    def test_update_stok_groups_are_headings_not_tables(self):
        # Owner 2026-12-20: the Bahan / Takaran table under Update stok was empty and unclear.
        text = ("Update stok:\nBarang jadi:\nProduk Uji A: 0 pcs\nBahan:\nKertas Uji 630x550: 1.000 lembar\n"
                "Lem Uji: 5 kg")
        parsed = forms.parse(text)
        self.assertEqual(parsed[1], [("text", "Barang jadi:"), ("field", "Produk Uji A", "0 pcs"), ("text", "Bahan:"),
                                     ("field", "Kertas Uji 630x550", "1.000 lembar"), ("field", "Lem Uji", "5 kg")])
        self.assertEqual(forms.rebuild(parsed, values(parsed, {"f4": "4 kg"})), text.replace("5 kg", "4 kg"))
        # In the product form Bahan stays a table, with a header that says what to write.
        self.assertIn("out N untuk lembaran", forms.header(forms.parse(PRODUCT)[1][-2])[1])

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


class NotFormsTests(unittest.TestCase):
    def test_lists_and_how_tos_are_not_forms(self):
        from core.adapters.web.forms import parse
        memories = ('🧠 Ingatan bot (1):\n1. "Kata Uji" → "Kata Benar" · ejaan · 01-12-2026 · dipakai 0x\n\n'
                    "Menghapus satu (Owner): lupa <kata>")
        how = ("📝 Caranya:\n1. Ketik perintah: catat pelanggan. 2. Bot menampilkan form.\n"
               "3. Isi data: nama dan kota.")
        steps = "Cara mengisi barang masuk:\nSupplier: nama supplier\nBarang: bahan; jumlah"
        check = "Periksa data pelanggan:\nNama: Toko Uji\nKota: Kota Uji"
        for text in (memories, how, steps, check):
            self.assertIsNone(parse(text), text)
        self.assertIsNotNone(parse("Masukkan data pelanggan:\n\nNama:\nAlamat:\nKota:"))
        self.assertIsNotNone(parse("Pesanan:\nPelanggan: Toko Uji\nBarang:\nProduk Uji A; 10"))


class WebMessageNumberTests(unittest.TestCase):
    def test_web_messages_are_always_newer_than_telegram_ones(self):
        from core.adapters.web.bridge import Page, typed
        first, second = Page(), Page()
        one, _ = typed(first, 7, "catat pelanggan", None)
        two, _ = typed(second, 7, "catat pelanggan", None)  # Another page starts again at entry 1.
        three, _ = typed(first, 7, "batal", None)
        numbers = [update.message.message_id for update in (one, two, three)]
        self.assertEqual(numbers, sorted(set(numbers)))
        self.assertGreater(numbers[0], 10 ** 9)  # Telegram's own ids in a chat are far below this.
        self.assertLess(numbers[-1], 2 ** 63)
        self.assertEqual(first.entries[0]["id"], 1)  # The page's buttons keep their small ids.


def test_an_empty_recipe_stays_a_table_in_the_product_form():
    # A bought-ready product has no Bahan lines yet: its Bahan is still the table to fill (Owner 2026-12-20).
    text = "Produk:\nNama: Produk Uji A\nBeli jadi: 25.000 per kodi\nBahan:\nKerja:"
    _, items = forms.parse(text)
    assert [item[:2] for item in items if item[0] == "section"] == [("section", "Bahan"), ("section", "Kerja")]
    filled = {"f0": "Produk Uji A", "f1": "", "s2_0_0": "Bahan Uji", "s2_0_1": "out 2"}
    assert forms.rebuild(forms.parse(text), lambda name: filled.get(name, "")) == (
        "Produk:\nNama: Produk Uji A\nBeli jadi:\nBahan:\nBahan Uji; out 2\nKerja:")
