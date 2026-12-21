import asyncio
import unittest
from types import SimpleNamespace

from core.adapters.telegram.sheet_import import BANK_NOTE, NOT_TABLE, TOO_LARGE, handle_sheet_import
from core.app.business_members import Reply
from tests.unit.adapters.test_telegram_knowledge import File, Message

PRODUCTS = "Nama,Ukuran,out 1\nProduk Uji A,20x20x10,500x400\n".encode()
PO = "Supplier,Tanggal,Ukuran,Gramatur,Jumlah\nSupplier Uji,01-12-2026,565x700,K125/M125/M125,10\n".encode()
BANK = ("Tanggal,Keterangan,Debet,Kredit,Saldo\n01-12-2026,Saldo awal,,,100\n"
        "02-12-2026,Transfer dari Toko Uji,,50,150\n").encode()


class Service:
    def __init__(self, allowed=True):
        self.allowed, self.calls = allowed, []

    def authorized(self, actor):
        return self.allowed

    def prepare_photo(self, actor, rows, source):
        self.calls.append(("produk", rows["products"][0]["name"], source))
        return [Reply(42, "Periksa produk dari Excel")]

    def prepare_read(self, actor, message_id, form, notes):
        self.calls.append(("po", form.splitlines()[1]))
        return [Reply(42, "pratinjau PO")]


class Finance(Service):
    def authorized(self, actor):
        return None if self.allowed else "Hanya Owner."

    def preview(self, actor, data, caption, statement):
        self.calls.append(("bank", caption, statement.credit))
        return [Reply(42, "pratinjau mutasi")]


def run(message, products=None, orders=None, finance=None):
    update = SimpleNamespace(message=message, effective_user=SimpleNamespace(id=42, is_bot=False),
                             effective_chat=SimpleNamespace(id=42, type="private"))
    message.message_id = 7
    return asyncio.run(handle_sheet_import(update, products, orders, finance))


class SheetImportTests(unittest.TestCase):
    def test_each_caption_reaches_its_own_preview(self):
        products, orders, finance = Service(), Service(), Finance()
        message = Message(caption="baca produk", document=File(PRODUCTS, "produk.csv"))
        self.assertTrue(run(message, products, orders, finance))
        self.assertEqual(products.calls, [("produk", "Produk Uji A", "Excel")])
        message = Message(caption="Catat PO", document=File(PO, "po.csv"))
        self.assertTrue(run(message, products, orders, finance))
        self.assertEqual(orders.calls, [("po", "Supplier: Supplier Uji")])
        self.assertIn("tidak ke AI", message.replies[1])
        message = Message(caption="impor bank", document=File(BANK, "mutasi.csv"))
        self.assertTrue(run(message, products, orders, finance))
        self.assertEqual(finance.calls, [("bank", "impor bank", 5000)])
        self.assertEqual(message.replies[1], BANK_NOTE)
        replied = Message(text="baca produk", reply_to=Message(document=File(PRODUCTS, "produk.csv")))
        self.assertTrue(run(replied, products, orders, finance))
        self.assertEqual(len(products.calls), 2)

    def test_other_files_and_people_are_not_taken_or_are_refused(self):
        products = Service()
        self.assertFalse(run(Message(caption="baca produk", document=File(b"%PDF-1", "daftar.pdf")), products))
        self.assertFalse(run(Message(caption="simpan pengetahuan", document=File(PRODUCTS, "data.csv")), products))
        self.assertFalse(run(Message(text="baca produk"), products))
        message = Message(caption="baca produk", document=File(PRODUCTS, "produk.csv"))
        run(message, Service(allowed=False))
        self.assertIn("Hanya Owner dan Admin", message.replies[-1])
        message = Message(caption="impor bank", document=File(BANK, "mutasi.csv"))
        run(message, finance=Finance(allowed=False))
        self.assertEqual(message.replies, ["Hanya Owner."])
        message = Message(caption="baca produk", document=File(PRODUCTS, "produk.csv", size=6 * 1024 * 1024))
        run(message, products)
        self.assertEqual(message.replies, [TOO_LARGE])
        message = Message(caption="baca produk", document=File(b"\x00\x01biner", "produk.csv"))
        run(message, products)
        self.assertEqual(message.replies[-1], NOT_TABLE)
        message = Message(caption="baca produk", document=File(PRODUCTS, "produk.csv"))
        run(message)
        self.assertEqual(message.replies, ["Fitur ini belum aktif."])


if __name__ == "__main__":
    unittest.main()
