"""Rekomendasi tindakan (rencana Q2) with test data only: no real names or amounts."""
from contextlib import contextmanager
import unittest

from core.app.customer_registration import Actor
from core.app.photo_recommendation import (
    CANCELLED, NOTA, PO, STALE, SURAT_JALAN, Recommender, item_lines, match_customer, match_product,
    material_matches, party_name, with_item, with_party,
)
from core.app.supplier_match import core_name

OWNER = Actor(7, 7, "private", False)
KARYAWAN = Actor(8, 8, "private", False)
STRANGER = Actor(9, 9, "private", False)
SUPPLIERS = [(1, "PT. Contoh Kemas Uji"), (2, "CV Sumber Uji")]
CUSTOMERS = [(1, "Toko Uji Satu", "Kota A"), (2, "Toko Dobel", "Kota A"), (3, "Toko Dobel", "Kota B"),
             (4, "CV Sumber Uji", "Kota C")]
PRODUCTS = [(1, "Inner Uji Merah", None, None), (2, "Inner Uji Biru", None, None)]
STOCK = [("SH EF 700x565 K125/M125/M125", 10, "sheet"), ("Lem Uji", 5, "kg")]


def goods_form(supplier="PT. Contoh Kemas Uji", items=("SH EF 700x565 K125/M125/M125; 100 lembar;",)):
    return ("Masukkan barang masuk:\n\nSupplier: " + supplier + "\nNo. Surat Jalan: SJ-UJI-1\n"
            "Tanggal: 01-12-2026\nBarang:\n" + "\n".join(items))


def nota_form(customer="Toko Uji Satu", items=("Inner Uji Merah; 2 kodi",)):
    return "Pesanan:\nPelanggan: " + customer + "\nBarang:\n" + "\n".join(items)


def po_form(supplier="PT. Contoh Kemas Uji"):
    return ("PO pembelian:\nSupplier: " + supplier + "\nTanggal: 01-12-2026\nNo. PO: \nDP diminta: \n"
            "Barang:\nEF 700x565 K125/M125/M125; 100")


class FakeTx:
    def __init__(self, sales=True):
        self.sales = sales
        self.writes = []
        self.open = False

    def owner(self):
        return (7, True)

    def active_member(self, user_id):
        return ("karyawan", "Uji") if user_id == 8 else None

    def sales_ready(self):
        return self.sales

    def suppliers(self):
        return SUPPLIERS

    def find_supplier(self, name):
        assert self.open, "the supplier list is read inside the transaction"
        return next((s for s in SUPPLIERS if core_name(s[1]) == core_name(name)), None)

    def customers(self):
        return CUSTOMERS

    def products(self):
        return PRODUCTS

    def stock(self):
        return STOCK

    def __getattr__(self, name):  # any write would show up here
        def write(*args):
            self.writes.append(name)
        return write


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def recommender(tx=None, clock=None):
    tx = tx or FakeTx()

    @contextmanager
    def transactions():
        tx.open = True
        try:
            yield tx
        finally:
            tx.open = False

    return Recommender(transactions, clock or Clock()), tx


def buttons(step):
    return [button for row in step.replies[-1].buttons for button in row]


class FormHelperTests(unittest.TestCase):
    def test_party_and_items_are_read_and_replaced(self):
        form = goods_form("PT Contoh", ("Sheet A; 1 lembar;", "Lem; 2 kg"))
        self.assertEqual(party_name(form, SURAT_JALAN), "PT Contoh")
        self.assertIn("Supplier: CV Sumber Uji", with_party(form, SURAT_JALAN, "CV Sumber Uji"))
        lines = item_lines(form)
        self.assertEqual([name for _, name in lines], ["Sheet A", "Lem"])
        changed = with_item(form, lines[1][0], "Lem Uji")
        self.assertIn("Lem Uji; 2 kg", changed)
        self.assertIn("Sheet A; 1 lembar;", changed)

    def test_customer_with_two_towns_is_not_exact(self):
        found = match_customer("Toko Dobel", CUSTOMERS)
        self.assertIsNone(found.exact)
        self.assertEqual(found.similar, ("Toko Dobel (Kota A)", "Toko Dobel (Kota B)"))
        self.assertEqual(match_customer("Toko Dobel (Kota B)", CUSTOMERS).exact, "Toko Dobel (Kota B)")

    def test_a_typo_of_a_shared_name_offers_every_town(self):
        found = match_customer("Toko Dobell", CUSTOMERS)
        self.assertIsNone(found.exact)
        self.assertEqual(found.similar[:2], ("Toko Dobel (Kota A)", "Toko Dobel (Kota B)"))

    def test_product_similar_names(self):
        self.assertEqual(match_product("inner uji merah", PRODUCTS).exact, "Inner Uji Merah")
        self.assertIn("Inner Uji Merah", match_product("Iner Uji Merah", PRODUCTS).similar)

    def test_sheet_written_another_way_matches_the_stock_name(self):
        found = material_matches(goods_form(items=("Sheet E Flute 565x700 K125/M125/M125; 5 lembar;",)), STOCK)
        self.assertEqual(found[0][2].exact, "SH EF 700x565 K125/M125/M125")

    def test_same_size_other_grammage_is_offered_as_similar(self):
        found = material_matches(goods_form(items=("SH EF 700x565 K150/M125/M125; 5 lembar;",)), STOCK)
        self.assertIsNone(found[0][2].exact)
        self.assertEqual(found[0][2].similar, ("SH EF 700x565 K125/M125/M125",))


class RecommenderTests(unittest.TestCase):
    def test_known_supplier_on_a_surat_jalan_is_ready_for_barang_masuk(self):
        service, tx = recommender()
        step = service.start(OWNER, SURAT_JALAN, goods_form(), {"image": b"x"})
        self.assertIsNotNone(step.ready)
        self.assertEqual(step.ready.kind, SURAT_JALAN)
        self.assertIn("catat barang masuk", step.ready.header)
        self.assertIn("cocok dengan daftar supplier", step.ready.header)
        self.assertIn("Belum ada yang tersimpan", step.ready.header)
        self.assertEqual(tx.writes, [])

    def test_known_customer_and_products_on_a_nota_is_ready_for_pesanan(self):
        service, _ = recommender()
        step = service.start(OWNER, NOTA, nota_form("toko uji satu", ("inner uji biru; 1 kodi",)))
        self.assertEqual(step.ready.kind, NOTA)
        self.assertIn("Pelanggan: Toko Uji Satu (Kota A)", step.ready.form)
        self.assertIn("Inner Uji Biru; 1 kodi", step.ready.form)
        self.assertIn("pesanan", step.ready.header)

    def test_known_supplier_on_a_po_is_ready_for_catat_po(self):
        service, _ = recommender()
        step = service.start(OWNER, PO, po_form("Contoh Kemas Uji"))
        self.assertEqual(step.ready.kind, PO)
        self.assertIn("PO", step.ready.header)

    def test_unknown_supplier_asks_with_similar_names_then_continues(self):
        service, tx = recommender()
        step = service.start(OWNER, SURAT_JALAN, goods_form("PT Contoh Kemas"))
        self.assertIsNone(step.ready)
        self.assertIn("tidak ada di daftar supplier", step.replies[0].text)
        labels = [label for label, _ in buttons(step)]
        self.assertEqual(labels, ["= PT. Contoh Kemas Uji", "➕ Supplier baru", "❌ Batal"])
        step = service.press(OWNER, buttons(step)[0][1])
        self.assertIn("Supplier: PT. Contoh Kemas Uji", step.ready.form)
        self.assertEqual(tx.writes, [])

    def test_new_supplier_can_be_kept(self):
        service, _ = recommender()
        step = service.start(OWNER, SURAT_JALAN, goods_form("UD Baru Sekali"))
        self.assertEqual([label for label, _ in buttons(step)], ["➕ Supplier baru", "❌ Batal"])
        step = service.press(OWNER, buttons(step)[0][1])
        self.assertIn("supplier baru", step.ready.header)
        self.assertIn("Supplier: UD Baru Sekali", step.ready.form)

    def test_unknown_customer_cannot_be_kept(self):
        service, _ = recommender()
        step = service.start(OWNER, NOTA, nota_form("Toko Tidak Ada Sama Sekali"))
        self.assertEqual([label for label, _ in buttons(step)], ["❌ Batal"])
        self.assertIn("catat pelanggan", step.replies[0].text)

    def test_unknown_product_asks_with_similar_names(self):
        service, _ = recommender()
        step = service.start(OWNER, NOTA, nota_form(items=("Iner Uji Merah; 2 kodi",)))
        self.assertIn("Produk \"Iner Uji Merah\" tidak ada", step.replies[0].text)
        first = buttons(step)[0]
        self.assertEqual(first[0], "= Inner Uji Merah")
        step = service.press(OWNER, first[1])
        self.assertIn("Inner Uji Merah; 2 kodi", step.ready.form)

    def test_similar_material_asks_and_can_stay_new(self):
        service, _ = recommender()
        step = service.start(OWNER, SURAT_JALAN, goods_form(items=("SH EF 700x565 K150/M125/M125; 5 lembar;",)))
        labels = [label for label, _ in buttons(step)]
        self.assertEqual(labels, ["= SH EF 700x565 K125/M125/M125", "➕ Bahan baru", "❌ Batal"])
        step = service.press(OWNER, buttons(step)[1][1])
        self.assertIn("Bahan baru", step.ready.header)

    def test_material_without_any_similar_is_a_note_not_a_question(self):
        service, _ = recommender()
        step = service.start(OWNER, SURAT_JALAN, goods_form(items=("Tali Uji; 3 kg",)))
        self.assertIn("Bahan baru (belum ada di stok): \"Tali Uji\"", step.ready.header)

    def test_name_on_both_lists_asks_first(self):
        service, _ = recommender()
        step = service.start(OWNER, SURAT_JALAN, goods_form("CV Sumber Uji"))
        self.assertIsNone(step.ready)
        self.assertIn("daftar supplier dan juga di daftar pelanggan", step.replies[0].text)
        labels = [label for label, _ in buttons(step)]
        self.assertEqual(labels, ["📦 Barang masuk", "🧾 Pesanan", "❌ Batal"])
        kept = service.start(OWNER, SURAT_JALAN, goods_form("CV Sumber Uji"))
        self.assertIn("Barang masuk", buttons(kept)[0][0])
        self.assertIsNotNone(service.press(OWNER, buttons(kept)[0][1]).ready)

    def test_other_list_choice_reads_the_photo_again(self):
        service, _ = recommender()
        step = service.start(OWNER, NOTA, nota_form("CV Sumber Uji (Kota C)"), {"image": b"x"})
        self.assertIn("daftar pelanggan dan juga di daftar supplier", step.replies[0].text)
        again = service.press(OWNER, buttons(step)[1][1])
        self.assertEqual(again.reread, SURAT_JALAN)
        self.assertEqual(again.extra, {"image": b"x"})

    def test_forced_kind_skips_the_both_lists_question(self):
        service, _ = recommender()
        step = service.start(OWNER, SURAT_JALAN, goods_form("CV Sumber Uji"), forced=True)
        self.assertIsNotNone(step.ready)

    def test_supplier_name_on_a_nota_asks_which(self):
        service, _ = recommender()
        step = service.start(OWNER, NOTA, nota_form("PT. Contoh Kemas Uji"))
        self.assertIn("tidak ada di daftar pelanggan, tetapi ada di daftar supplier", step.replies[0].text)

    def test_batal_cancels_and_a_button_works_once(self):
        service, _ = recommender()
        step = service.start(OWNER, SURAT_JALAN, goods_form("PT Contoh Kemas"))
        cancel = buttons(step)[-1][1]
        self.assertEqual(service.press(OWNER, cancel).replies[0].text, CANCELLED)
        self.assertEqual(service.press(OWNER, cancel).replies[0].text, STALE)

    def test_only_the_person_who_sent_the_photo_can_press(self):
        service, _ = recommender()
        step = service.start(OWNER, SURAT_JALAN, goods_form("PT Contoh Kemas"))
        self.assertEqual(service.press(KARYAWAN, buttons(step)[0][1]).replies[0].text, STALE)

    def test_a_new_photo_ends_the_older_question(self):
        service, _ = recommender()
        old = service.start(OWNER, SURAT_JALAN, goods_form("PT Contoh Kemas"))
        self.assertIsNotNone(service.start(OWNER, SURAT_JALAN, goods_form()).ready)
        self.assertEqual(service.press(OWNER, buttons(old)[0][1]).replies[0].text, STALE)

    def test_a_question_expires_after_15_minutes(self):
        clock = Clock()
        service, _ = recommender(clock=clock)
        step = service.start(OWNER, SURAT_JALAN, goods_form("PT Contoh Kemas"))
        clock.now += 15 * 60
        self.assertEqual(service.press(OWNER, buttons(step)[0][1]).replies[0].text, STALE)

    def test_other_data_is_not_ours(self):
        service, _ = recommender()
        self.assertIsNone(service.press(OWNER, "bm:" + "a" * 48))

    def test_access(self):
        service, _ = recommender()
        self.assertTrue(service.authorized(OWNER))
        self.assertTrue(service.authorized(KARYAWAN))
        self.assertFalse(service.authorized(STRANGER))
        self.assertFalse(service.authorized(Actor(7, -100, "group", False)))
        self.assertIn("Akses ditolak", service.start(STRANGER, SURAT_JALAN, goods_form()).replies[0].text)

    def test_bank_papers_get_no_recommendation(self):
        service, _ = recommender()
        step = service.not_a_paper(OWNER, "bukti_transfer")
        self.assertIn("bukti transfer", step.replies[0].text)
        self.assertIsNone(step.ready)


if __name__ == "__main__":
    unittest.main()
