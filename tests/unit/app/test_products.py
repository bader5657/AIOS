from contextlib import contextmanager
from decimal import Decimal
import unittest
from uuid import uuid4

from core.app.customer_registration import Actor
from core.app.goods_receipt import operator_reference
from core.app.products import ONLY_DECIDERS, FormError, Products, command_kind, parse_product

OWNER = Actor(42, 42, "private", False)
ADMIN = Actor(8, 8, "private", False)
KARYAWAN = Actor(7, 7, "private", False)
SHEET = "SH EF 700x565 K125/M125/M125"
FORM = f"Produk:\nNama: Box Nasi\nUkuran: 20x20x8 cm\nHarga jual: 2.500\nBahan:\n{SHEET}; out 2\nLem; 0,01 kg"


def _key(name):
    return " ".join(name.split()).casefold()


class FakeTx:
    def __init__(self, store):
        self.s = store

    def owner(self):
        return self.s["owner"]

    def active_member(self, user_id):
        return self.s["members"].get(user_id)

    def active_materials(self):
        return sorted(((i, n, u, q) for i, (n, u, q, active) in self.s["materials"].items() if active),
                      key=lambda m: (m[1].lower(), m[2]))

    def products(self):
        return sorted(((i, p["name"], p["size"], p["price"]) for i, p in self.s["products"].items() if p["active"]),
                      key=lambda p: p[1].lower())

    def product_lines(self):
        return [(i, n, self.s["materials"][m][0], self.s["materials"][m][1], out, qty)
                for i, p in self.s["products"].items() if p["active"]
                for n, (m, out, qty) in enumerate(p["lines"], 1)]

    def product_by_name(self, name):
        return next(((i, p["name"]) for i, p in self.s["products"].items()
                     if p["active"] and _key(p["name"]) == _key(name)), None)

    def save_product(self, product_id, name, size, price, lines, reference):
        product_id = product_id or uuid4()
        self.s["products"][product_id] = {"name": name, "size": size, "price": price, "lines": list(lines),
                                          "active": True}
        self.s["by"].append(reference)
        return product_id

    def remove_product(self, product_id, reference):
        self.s["products"][product_id]["active"] = False
        self.s["by"].append(reference)


class ProductsTests(unittest.TestCase):
    def setUp(self):
        self.store = {"owner": (42, True), "by": [], "products": {},
                      "members": {7: ("karyawan", "Budi"), 8: ("admin", "Ani")},
                      "materials": {"m1": (SHEET, "sheet", Decimal(400), True),
                                    "m2": ("Lem", "kg", Decimal("12.5"), True),
                                    "m3": ("Lem", "pcs", Decimal(3), True),
                                    "m4": ("Tali Rafia", "roll", Decimal(2), True),
                                    "m5": ("Lama", "kg", Decimal(1), False)}}

        @contextmanager
        def transactions():
            yield FakeTx(self.store)

        self.app = Products(transactions)

    def text(self, actor, command):
        return [reply.text for reply in self.app.handle(actor, command)]

    def test_commands(self):
        self.assertEqual(command_kind(" Produk "), "list")
        self.assertEqual(command_kind("produk box nasi"), "show")
        self.assertEqual(command_kind("Hapus  produk Box Nasi"), "remove")
        self.assertEqual(command_kind("\nProduk baru:\nNama: A"), "form")
        self.assertEqual(command_kind(FORM), "form")
        for text in ("stok", "produksi", "Sisa bahan:\nLem: 1", None, "Supplier: A\nBarang:\nproduk; 1 pcs"):
            self.assertIsNone(command_kind(text), text)
        self.assertIsNone(self.app.handle(OWNER, "stok"))

    def test_parse_reads_outs_quantities_and_sheet_names_either_way(self):
        materials = FakeTx(self.store).active_materials()
        product = parse_product(FORM.replace(SHEET, "sh ef 565x700 k125/m125/m125") + "\nTali Rafia; 0,002", materials)
        self.assertEqual((product["name"], product["size"], product["price"]), ("Box Nasi", "20x20x8 cm", Decimal(2500)))
        self.assertEqual([(m[0], out, qty) for m, out, qty in product["lines"]],
                         [("m1", 2, None), ("m2", None, Decimal("0.01")), ("m4", None, Decimal("0.002"))])
        bare = parse_product("Produk:\nNama: Tas\nUkuran: -\nHarga jual:\nBahan: Lem; 2 pcs", materials)
        self.assertEqual((bare["size"], bare["price"], bare["lines"][0][0][0]), (None, None, "m3"))

    def test_unreadable_forms_say_what_to_fix(self):
        materials = FakeTx(self.store).active_materials()
        cases = {
            "Produk:\nUkuran: 1\nBahan:\nLem; 1 kg": "Nama produk wajib diisi",
            "Produk:\nNama: A\nBahan:": "Bahan wajib diisi",
            "Produk:\nNama: A\nWarna: merah\nBahan:\nLem; 1 kg": "tidak dikenal",
            "Produk:\nNama: A\nBahan:\nLem 1 kg": "tulis \"nama bahan; out 2\"",
            "Produk:\nNama: A\nBahan:\nLem; 1": "beberapa satuan",
            "Produk:\nNama: A\nBahan:\nKardus; 1 pcs": "tidak ada di stok",
            "Produk:\nNama: A\nBahan:\nLama; 1 kg": "tidak ada di stok",
            "Produk:\nNama: A\nBahan:\nLem; out 2": "bukan lembaran",
            "Produk:\nNama: A\nBahan:\nTali Rafia; out 2": "bukan lembaran",
            f"Produk:\nNama: A\nBahan:\n{SHEET}; out 0": "out ditulis angka bulat",
            f"Produk:\nNama: A\nBahan:\n{SHEET}; out 1,5": "out ditulis angka bulat",
            "Produk:\nNama: A\nBahan:\nLem; banyak kg": "tidak terbaca",
            "Produk:\nNama: A\nBahan:\nLem; 1 meter": "satuan \"meter\"",
            "Produk:\nNama: A\nHarga jual: murah\nBahan:\nLem; 1 kg": "harga jual",
            "Produk:\nNama: A\nBahan:\nLem; 1 kg\nLem; 2 kg": "ditulis dua kali",
            "Produk:\nNama: " + "x" * 81 + "\nBahan:\nLem; 1 kg": "paling banyak 80",
            "Produk:\nNama: A\nUkuran: " + "x" * 41 + "\nBahan:\nLem; 1 kg": "paling banyak 40",
            "Produk:\nNama: A\nBahan:\n" + "Lem; 1 kg\n" * 21: "paling banyak 20",
        }
        for text, hint in cases.items():
            with self.subTest(text=text[:40]), self.assertRaisesRegex(FormError, hint):
                parse_product(text, materials)

    def test_owner_adds_shows_changes_and_removes(self):
        (listing,) = self.text(OWNER, "produk")
        self.assertTrue(listing.startswith("Belum ada produk.\n\nTambah atau ubah produk"))
        (saved,) = self.text(OWNER, FORM)
        self.assertEqual(saved, "✅ Produk tersimpan.\n📦 Box Nasi\nUkuran: 20x20x8 cm\nHarga jual: Rp2.500\nBahan:\n"
                                f"- {SHEET}: out 2 (0,5 lembar per pcs)\n- Lem: 0,01 kg per pcs\n"
                                "Ketik produk untuk melihat semua produk.")
        self.assertEqual(self.store["by"], [operator_reference(42)])
        (listing,) = self.text(OWNER, "produk")
        self.assertTrue(listing.startswith("Produk (1):\n- Box Nasi · 20x20x8 cm · Rp2.500 · 2 bahan\n"))
        (changed,) = self.text(OWNER, f"Produk:\nNama: box  nasi\nBahan:\n{SHEET}; out 3")
        self.assertIn("✅ Produk diperbarui.\n📦 box nasi\nHarga jual: -\nBahan:\n"
                      f"- {SHEET}: out 3 (0,3333 lembar per pcs)", changed)
        self.assertEqual(len(self.store["products"]), 1)
        self.assertIn("out 3", self.text(OWNER, "produk BOX NASI")[0])
        self.assertEqual(self.text(OWNER, "hapus produk box nasi"),
                         ["Produk box nasi dihapus. Ketik produk untuk melihat daftar."])
        self.assertIn("tidak ada", self.text(OWNER, "produk box nasi")[0])
        self.assertIn("tidak ada", self.text(OWNER, "hapus produk box nasi")[0])
        self.assertTrue(self.text(OWNER, "produk")[0].startswith("Belum ada produk."))

    def test_admin_changes_and_the_owner_is_told(self):
        replies = self.app.handle(ADMIN, FORM)
        self.assertEqual([r.chat_id for r in replies], [8, 42])
        self.assertTrue(replies[1].text.startswith("ℹ️ Ani (Admin) menambah produk:\n📦 Box Nasi\n"))
        replies = self.app.handle(ADMIN, "hapus produk Box Nasi")
        self.assertEqual(replies[1].text, "ℹ️ Ani (Admin) menghapus produk Box Nasi.")
        self.assertEqual(self.store["by"], [operator_reference(8)] * 2)

    def test_karyawan_sees_without_the_sale_price_and_cannot_change(self):
        self.app.handle(OWNER, FORM)
        (listing,) = self.text(KARYAWAN, "produk")
        self.assertEqual(listing, "Produk (1):\n- Box Nasi · 20x20x8 cm · 2 bahan\n"
                                  "Ketik produk <nama> untuk melihat bahannya.")
        self.assertNotIn("Harga jual", self.text(KARYAWAN, "produk box nasi")[0])
        for command in (FORM, "hapus produk Box Nasi"):
            self.assertEqual(self.text(KARYAWAN, command), [ONLY_DECIDERS])
        self.assertTrue(all(p["active"] for p in self.store["products"].values()))

    def test_a_bad_form_saves_nothing_and_shows_an_example(self):
        (reply,) = self.text(OWNER, "Produk:\nNama: A\nBahan:\nKardus; 1 pcs")
        self.assertTrue(reply.startswith("Form produk tidak bisa dibaca: bahan \"Kardus\" tidak ada di stok"))
        self.assertIn("Contoh:\nProduk:\nNama: Box Nasi 20x20", reply)
        self.assertEqual(self.store["products"], {})

    def test_access(self):
        for actor in (Actor(43, 43, "private", False), Actor(42, -100, "group", False),
                      Actor(42, 42, "private", True)):
            self.assertEqual(self.text(actor, "produk"), ["Akses ditolak."])
        self.store["owner"] = (42, False)
        self.assertEqual(self.text(OWNER, FORM), ["Akses ditolak."])
        self.assertEqual(self.store["products"], {})

    def test_long_list_fits_one_message(self):
        for number in range(100):
            self.app.handle(OWNER, FORM.replace("Box Nasi", f"Produk {number:03d} " + "x" * 60))
        (listing,) = self.text(OWNER, "produk")
        self.assertLessEqual(len(listing), 4096)
        self.assertIn("produk lain\nKetik produk <nama>", listing)


if __name__ == "__main__":
    unittest.main()
