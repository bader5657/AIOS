from contextlib import contextmanager
from datetime import date
from decimal import Decimal
import unittest
from uuid import uuid4

from core.app.customer_registration import Actor
from core.app.goods_receipt import operator_reference
from core.app.products import (HOW, ONLY_DECIDERS, ONLY_OWNER, TEMPLATE, FormError, Products, command_kind,
                               parse_product)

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

    def costs_ready(self):
        return self.s["costs_ready"]

    def units_ready(self):
        return self.s.get("units_ready", True)

    def product_units(self):
        return {i: (p.get("sale_unit"), p.get("buy_unit"), p.get("bundle"))
                for i, p in self.s["products"].items() if p["active"]}

    def products(self):
        return sorted(((i, p["name"], p["size"], p["price"], p["joining"], p["buy"])
                       for i, p in self.s["products"].items() if p["active"]), key=lambda p: p[1].lower())

    def product_lines(self):
        return [(i, n, self.s["materials"][m][0], self.s["materials"][m][1], out, qty)
                for i, p in self.s["products"].items() if p["active"]
                for n, (m, out, qty) in enumerate(p["lines"], 1)]

    def product_work(self):
        return [(i, n, self.s["rates"][r][0], r, pieces)
                for i, p in self.s["products"].items() if p["active"]
                for n, (r, pieces) in enumerate(p["work"], 1)]

    def product_by_name(self, name):
        return next(((i, p["name"]) for i, p in self.s["products"].items()
                     if p["active"] and _key(p["name"]) == _key(name)), None)

    def save_product(self, product_id, name, size, price, lines, reference, joining=None, buy_price=None, work=(),
                     sale_unit=None, buy_unit=None, bundle=None):
        product_id = product_id or uuid4()
        self.s["products"][product_id] = {"name": name, "size": size, "price": price, "lines": list(lines),
                                          "active": True, "joining": joining, "buy": buy_price, "work": list(work),
                                          "sale_unit": sale_unit, "buy_unit": buy_unit, "bundle": bundle}
        self.s["by"].append(reference)
        return product_id

    def remove_product(self, product_id, reference):
        self.s["products"][product_id]["active"] = False
        self.s["by"].append(reference)

    def cost_rates(self):
        return sorted(((i, *rate) for i, rate in self.s["rates"].items()), key=lambda r: r[1].lower())

    def set_cost_rate(self, rate_id, name, amount, per_month, days, reference):
        self.s["rates"][rate_id or uuid4()] = (name, amount, per_month, days)

    def remove_cost_rate(self, rate_id):
        del self.s["rates"][rate_id]

    def orders_ready(self):
        return True

    def last_prices(self):
        return self.s["receipt_prices"]

    def order_prices(self):
        return self.s["order_prices"]


class ProductsTests(unittest.TestCase):
    def setUp(self):
        self.store = {"owner": (42, True), "by": [], "products": {}, "rates": {}, "costs_ready": True,
                      "receipt_prices": [], "order_prices": [],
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
        listing, form = self.text(OWNER, "produk")
        self.assertTrue(listing.startswith("Belum ada produk.\n\nTambah atau ubah produk"))
        self.assertNotIn("Nama:", listing)
        self.assertEqual(form, TEMPLATE)
        (saved,) = self.text(OWNER, FORM)
        self.assertTrue(saved.startswith("✅ Produk tersimpan.\n📦 Box Nasi\nUkuran: 20x20x8 cm\nHarga jual: Rp2.500\n"
                                         f"Bahan:\n- {SHEET}: out 2 (0,5 lembar per pcs)\n- Lem: 0,01 kg per pcs\n\n"
                                         "HPP per pcs (perkiraan):\n"), saved)
        self.assertTrue(saved.endswith("\nKetik produk untuk melihat semua produk."))
        self.assertNotIn("Laba:", saved)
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
        self.assertNotIn("HPP", replies[0].text + replies[1].text)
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

    def test_add_command_sends_the_cara_then_the_form_alone(self):
        self.assertEqual(command_kind("tambah produk"), "how")
        self.assertIsNone(command_kind(" Ubah  Produk "))  # a picker since M1b-2 (record_edits)
        for actor in (OWNER, ADMIN):
            self.assertEqual(self.text(actor, "tambah produk"), [HOW, TEMPLATE])
        self.assertNotIn("Nama:", HOW)
        self.assertTrue(TEMPLATE.startswith("Produk:\nNama:"))
        self.assertEqual(self.text(KARYAWAN, "tambah produk"), [ONLY_DECIDERS])
        self.app.handle(OWNER, FORM)
        (listing,) = self.text(OWNER, "produk")
        self.assertIn("Tambah atau ubah produk: ketik tambah produk.", listing)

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

    def test_owner_sets_costs_and_reads_the_hpp(self):
        self.assertTrue(self.text(OWNER, "biaya")[0].startswith("Belum ada biaya."))
        self.assertEqual(self.text(OWNER, "biaya Pond: 135.000 per hari"),
                         ["Biaya tersimpan: Pond: Rp135.000 per hari. Ketik biaya untuk melihat semua."])
        self.assertIn("listrik: Rp1.000.000 per bulan (20 hari kerja)",
                      self.text(OWNER, "biaya listrik: 1.000.000 per bulan")[0])
        self.assertIn("(26 hari kerja)", self.text(OWNER, "Biaya Listrik: 1.000.000 per bulan 26 hari")[0])
        self.assertEqual(len(self.store["rates"]), 2)
        self.store["receipt_prices"] = [("lem", "kg", Decimal(30000), date(2026, 11, 2), "Toko A"),
                                        (SHEET, "sheet", Decimal(4000), date(2026, 11, 1), "Toko B")]
        self.store["order_prices"] = [("SH EF 700 X 565 K125/M125/M125", "PT C", Decimal(5000), date(2026, 12, 1))]
        form = FORM + "\nSambungan: lem\nBeli jadi: 9.000\nKerja:\nPond; 2.000 per hari"
        (saved,) = self.text(OWNER, form)
        self.assertIn("Sambungan: lem\nHarga jual: Rp2.500\nBeli jadi: Rp9.000 per pcs\n", saved)
        self.assertIn("Kerja:\n- Pond: 2.000 pcs per hari\n", saved)
        self.assertIn(f"- {SHEET}: 0,5 lembar × Rp5.000 (PO 01-12-2026) = Rp2.500\n"
                      "- Lem: 0,01 kg × Rp30.000 (surat jalan 02-11-2026) = Rp300\n"
                      "- Pond: Rp135.000 ÷ 2.000 pcs = Rp68\n"
                      "- Listrik: Rp1.000.000 ÷ 26 hari ÷ 2.000 pcs = Rp19\n"
                      "Total HPP: Rp2.887\n"
                      "Beli jadi Rp9.000: bikin sendiri lebih murah Rp6.113 per pcs.\n"
                      "Rugi: Rp387 per pcs (15% dari harga jual).", saved)
        (listing,) = self.text(OWNER, "hpp")
        self.assertIn("- Box Nasi: HPP Rp2.887 · beli jadi Rp9.000 · jual Rp2.500 · rugi Rp387", listing)
        self.assertIn("Total HPP: Rp2.887", self.text(OWNER, "produk box nasi")[0])
        self.assertNotIn("HPP", self.text(ADMIN, "produk box nasi")[0])
        self.assertIn("masih dipakai di produk: Box Nasi", self.text(OWNER, "biaya Pond: 0")[0])
        self.assertIn("tetap per hari", self.text(OWNER, "biaya Pond: 100.000 per bulan")[0])
        self.assertIn("dihapus", self.text(OWNER, "biaya listrik: 0")[0])
        self.assertEqual(len(self.store["rates"]), 1)

    def test_bought_ready_made_needs_no_materials(self):
        (saved,) = self.text(OWNER, "Produk:\nNama: Kardus Pizza\nHarga jual: 3.000\nBeli jadi: 2.000\nSambungan: langsung")
        self.assertIn("HPP per pcs: Rp2.000 (beli jadi).\nLaba: Rp1.000 per pcs (33% dari harga jual).", saved)
        self.assertIn("- Kardus Pizza: HPP Rp2.000 (beli jadi) · jual Rp3.000 · laba Rp1.000", self.text(OWNER, "hpp")[0])
        self.assertIn("Kardus Pizza · langsung · Rp3.000 · beli jadi", self.text(OWNER, "produk")[0])

    def test_missing_prices_hide_the_profit(self):
        self.app.handle(OWNER, FORM)
        (listing,) = self.text(OWNER, "hpp")
        self.assertIn("- Box Nasi: HPP sementara Rp0 ⚠️ harga bahan belum lengkap", listing)
        self.assertNotIn("laba", listing)
        (shown,) = self.text(OWNER, "produk box nasi")
        self.assertIn("Total HPP sementara: Rp0\n⚠️ Harga belum ada untuk:", shown)
        self.assertNotIn("Laba:", shown)

    def test_atur_biaya_sends_the_cara_then_the_form_alone(self):
        from core.app import product_costs as costs
        # Two messages: the cara, then the empty form alone (easy to copy).
        self.assertEqual(costs.HOW, "Atur biaya per hari untuk produk. Kirim form di bawah.")
        self.assertEqual(costs.TEMPLATE, "Biaya:\nPond: 135.000 per hari")
        for command in ("atur biaya", "Biaya:"):
            self.assertEqual(self.text(OWNER, command), [costs.HOW, costs.TEMPLATE])
        self.assertEqual(self.text(OWNER, "biaya"), ["Belum ada biaya.\n\n" + costs.HOW, costs.TEMPLATE])
        for actor in (ADMIN, KARYAWAN):
            self.assertEqual(self.text(actor, "atur biaya"), [ONLY_OWNER])
        self.assertEqual(self.store["rates"], {})

    def test_the_cost_form_sets_each_line(self):
        from core.app import product_costs as costs
        self.assertEqual(command_kind(costs.TEMPLATE), "cost_form")
        (reply,) = self.text(OWNER, costs.TEMPLATE + "\nListrik: 1.000.000 per bulan")
        self.assertEqual(reply, "Biaya tersimpan: Pond: Rp135.000 per hari. Ketik biaya untuk melihat semua.\n"
                                "Biaya tersimpan: Listrik: Rp1.000.000 per bulan (20 hari kerja). "
                                "Ketik biaya untuk melihat semua.")
        (listing,) = self.text(OWNER, "biaya")
        self.assertIn("Atur biaya: ketik atur biaya.", listing)
        (reply,) = self.text(OWNER, "Biaya:\nPond: banyak")
        self.assertTrue(reply.startswith("Perintah biaya tidak bisa dibaca"))
        self.assertEqual(len(self.store["rates"]), 2)

    def test_only_the_owner_handles_costs(self):
        for actor in (ADMIN, KARYAWAN):
            for command in ("biaya", "hpp", "biaya Pond: 1.000 per hari"):
                self.assertEqual(self.text(actor, command), [ONLY_OWNER])
        self.assertEqual(self.store["rates"], {})

    def test_costs_before_the_migration(self):
        self.store["costs_ready"] = False
        self.assertIn("migrasi 0023", self.text(OWNER, "biaya Pond: 1.000 per hari")[0])
        self.assertIn("migrasi 0023", self.text(OWNER, "hpp")[0])

    def test_bad_cost_and_work_lines(self):
        for command in ("biaya Pond: 135.000", "biaya Pond: banyak per hari", "biaya : 1 per hari",
                        "biaya Pond: 1.000 per hari 5 hari", "biaya Listrik: 1.000 per bulan 40 hari"):
            with self.subTest(command=command):
                self.assertTrue(self.text(OWNER, command)[0].startswith("Perintah biaya tidak bisa dibaca"))
        self.app.handle(OWNER, "biaya Pond: 135.000 per hari")
        self.app.handle(OWNER, "biaya Listrik: 1.000.000 per bulan")
        cases = {"Kerja:\nLem; 2.000": "belum ada di biaya", "Kerja:\nListrik; 2.000": "biaya per bulan",
                 "Kerja:\nPond 2.000": "nama pekerjaan; 2.000 per hari", "Kerja:\nPond; 1,5": "pcs bulat",
                 "Sambungan: paku": "sambungan"}
        for extra, hint in cases.items():
            with self.subTest(extra=extra):
                self.assertIn(hint, self.text(OWNER, FORM + "\n" + extra)[0])
        self.assertEqual(self.store["products"], {})

    def test_long_list_fits_one_message(self):
        for number in range(100):
            self.app.handle(OWNER, FORM.replace("Box Nasi", f"Produk {number:03d} " + "x" * 60))
        (listing,) = self.text(OWNER, "produk")
        self.assertLessEqual(len(listing), 4096)
        self.assertIn("produk lain\nKetik produk <nama>", listing)


    def test_prices_per_kodi_or_ikat(self):
        form = ("Produk:\nNama: Inner EF Pelangi\nHarga jual: 30.000 per kodi\nBeli jadi: 60.000/ikat\n"
                "Isi ikat: 50 lbr")
        (saved,) = self.text(OWNER, form)
        self.assertIn("Isi ikat: 50 pcs\nHarga jual: Rp30.000 per kodi (Rp1.500 per pcs)\n"
                      "Beli jadi: Rp60.000 per ikat (Rp1.200 per pcs)", saved)
        self.assertIn("HPP per pcs: Rp1.200 (beli jadi).\nLaba: Rp300 per pcs", saved)
        self.assertIn("- Inner EF Pelangi: HPP Rp1.200 (beli jadi) · jual Rp1.500 · laba Rp300",
                      self.text(OWNER, "hpp")[0])
        self.assertIn("Inner EF Pelangi · Rp30.000/kodi · beli jadi", self.text(OWNER, "produk")[0])
        product = next(iter(self.store["products"].values()))
        self.assertEqual((product["sale_unit"], product["buy_unit"], product["bundle"]), ("kodi", "ikat", 50))
        self.assertIn("tulis juga isinya", self.text(OWNER, "Produk:\nNama: X\nBeli jadi: 60.000 per ikat")[0])
        self.assertIn("per pcs, per kodi atau per ikat", self.text(OWNER, "Produk:\nNama: X\nBeli jadi: 6 per kg")[0])
        self.assertIn("isi ikat \"banyak\"", self.text(OWNER, form.replace("50 lbr", "banyak"))[0])
        (box,) = self.text(OWNER, "Produk:\nNama: Box Sepatu\nHarga jual: 2.600 per box\nBeli jadi: 2.000")
        self.assertIn("Harga jual: Rp2.600 per box", box)
        self.store["units_ready"] = False
        self.assertIn("migrasi 0026", self.text(OWNER, form)[0])


if __name__ == "__main__":
    unittest.main()
