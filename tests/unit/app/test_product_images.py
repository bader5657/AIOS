import tempfile
import unittest
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from core.app import product_images
from core.app.content import ContentMaker
from core.app.customer_registration import Actor
from core.app.goods_export import Document
from core.app.goods_receipt import operator_reference
from core.app.product_images import (BAD_PHOTO, HOW, NO_PHOTO, NOT_READY, ONLY, FileStore, ImageMaker, command_kind,
                                     lines)

OWNER = Actor(42, 42, "private", False)
ADMIN = Actor(7, 7, "private", False)
WORKER = Actor(8, 8, "private", False)
GROUP = Actor(42, -100, "group", False)
PRODUCT = ("p-1", "Produk Uji A", "20x20x10", 2800, "lem", None)
OTHER = ("p-2", "Kotak Uji B", "", 1500, "", None)
JPEG = b"\xff\xd8foto"


class Tx:
    def __init__(self, state, ready=True, stock=5):
        self.state, self.ready, self.stock = state, ready, stock

    def owner(self):
        return (42, True)

    def active_member(self, user_id):
        return {7: ("admin", "Admin Uji"), 8: ("karyawan", "Karyawan Uji")}.get(user_id)

    def images_ready(self):
        return self.ready

    def products(self):
        return [PRODUCT, OTHER]

    def product_stock_ready(self):
        return True

    def product_stock(self):
        return [("p-1", "Produk Uji A", "20x20x10", self.stock, None)]

    def product_images(self, limit=10):
        return sorted(self.state["rows"], key=lambda row: row["number"], reverse=True)[:limit]

    def product_image(self, number):
        return next((row for row in self.state["rows"] if row["number"] == number), None)

    def latest_product_photo(self, product_id):
        found = [row for row in self.state["rows"] if row["product_id"] == product_id]
        return found[-1]["original_path"] if found else None

    def add_product_image(self, product_id, name, style, words, original, square, tall, draft, actor):
        number = len(self.state["rows"]) + 1
        self.state["rows"].append({"number": number, "product_id": product_id, "product_name": name, "style": style,
                                   "words": words, "original_path": original, "square_path": square,
                                   "tall_path": tall, "draft_number": draft, "by": actor,
                                   "created_at": datetime(2026, 12, 21, 9, 0)})
        return number

    def content_ready(self):
        return True

    def content_draft(self, number):
        return self.state["drafts"].get(number)


class Store:
    def __init__(self):
        self.files, self.count = {}, 0

    def save(self, data, folder, suffix):
        self.count += 1
        path = f"{folder}/f{self.count}{suffix}"
        self.files[path] = data
        return path

    def read(self, path):
        if path not in self.files:
            raise OSError(path)
        return self.files[path]


class Render:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def __call__(self, data, style, shown):
        self.calls.append((data, style, list(shown)))
        if self.fail:
            raise ValueError("bad")
        return [("persegi", b"sq", "Instagram/Facebook feed"), ("tegak", b"tl", "Story, Reels, TikTok, YouTube Shorts")]


def maker(state=None, render=None, store=None, **kwargs):
    state = state if state is not None else {"rows": [], "drafts": {}}

    @contextmanager
    def transactions():
        yield Tx(state, **kwargs)

    return ImageMaker(transactions, render or Render(), store or Store()), state


class CommandTests(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual(command_kind("gambar"), ("list",))
        self.assertEqual(command_kind("gambar", photo=True), ("how",))
        self.assertEqual(command_kind("gambar G-3"), ("send", 3))
        self.assertEqual(command_kind("gambar Produk Uji A"), ("make", "Produk Uji A", "label", "", False))
        self.assertEqual(command_kind("gambar Produk Uji A bingkai tulisan: promo akhir tahun", photo=True),
                         ("make", "Produk Uji A", "bingkai", "promo akhir tahun", False))
        self.assertEqual(command_kind("gambar Produk Uji A label latar putih tulisan: promo", photo=True),
                         ("make", "Produk Uji A", "label", "promo", True))
        self.assertEqual(command_kind("gambar Produk Uji A latar putih"), ("make", "Produk Uji A", "label", "", True))
        self.assertIsNone(command_kind("stok"))
        self.assertIsNone(command_kind(""))

    def test_lines_never_hold_name_or_price(self):
        self.assertEqual(lines("20x20x10", True, "", ("Produk Uji A",)), ["Kardus ukuran 20x20x10", "Ready stock"])
        self.assertEqual(lines("", False, "Produk Uji A murah", ("Produk Uji A",)), ["Kardus"])
        found = lines("20x20x10", False, "promo akhir tahun", ("Produk Uji A",))
        self.assertEqual(found, ["Kardus ukuran 20x20x10", "promo akhir tahun"])


class MakeTests(unittest.TestCase):
    def test_photo_makes_two_documents_and_keeps_original_first(self):
        images, state = maker()
        render = images._render
        out = images.handle(OWNER, "gambar produk uji a tulisan: promo", JPEG)
        self.assertIn("G-1", out[0].text)
        self.assertNotIn("Produk Uji A", out[0].text)
        self.assertEqual([type(item) for item in out[1:]], [Document, Document])
        self.assertEqual([item.filename for item in out[1:]], ["gambar-G1-persegi.jpg", "gambar-G1-tegak.jpg"])
        row = state["rows"][0]
        self.assertTrue(row["original_path"].endswith("f1.jpg"))
        self.assertIn("aset", row["square_path"])
        self.assertEqual(row["by"], operator_reference(42))
        self.assertEqual(render.calls[0], (JPEG, "label", ["Kardus ukuran 20x20x10", "Ready stock", "promo"]))

    def test_without_photo_reuses_latest(self):
        images, state = maker()
        images.handle(OWNER, "gambar Produk Uji A", JPEG)
        out = images.handle(ADMIN, "gambar Produk Uji A polos")
        self.assertEqual(len(out), 3)
        self.assertEqual(state["rows"][1]["original_path"], state["rows"][0]["original_path"])
        self.assertEqual(state["rows"][1]["style"], "polos")

    def test_no_photo_yet_and_unknown_product(self):
        images, _ = maker()
        self.assertEqual(images.handle(OWNER, "gambar Produk Uji A")[0].text, NO_PHOTO)
        self.assertIn("Produk Uji A?", images.handle(OWNER, "gambar Produk Uji", JPEG)[0].text)

    def test_bad_photo_saves_nothing(self):
        store = Store()
        images, state = maker(render=Render(fail=True), store=store)
        self.assertEqual(images.handle(OWNER, "gambar Produk Uji A", JPEG)[0].text, BAD_PHOTO)
        self.assertEqual((store.files, state["rows"]), ({}, []))

    def test_refusals(self):
        images, _ = maker()
        self.assertEqual(images.handle(WORKER, "gambar")[0].text, ONLY)
        self.assertNotEqual(images.handle(GROUP, "gambar")[0].text, ONLY)
        self.assertEqual(images.handle(Actor(99, 99, "private", False), "gambar Produk Uji A", JPEG)[0].text,
                         product_images.DENIED)
        not_ready, _ = maker(ready=False)
        self.assertEqual(not_ready.handle(OWNER, "gambar")[0].text, NOT_READY)
        self.assertEqual(images.handle(OWNER, "halo"), [])

    def test_list_send_and_how(self):
        images, state = maker()
        self.assertIn("Belum ada gambar", images.handle(OWNER, "gambar")[0].text)
        images.handle(OWNER, "gambar Produk Uji A", JPEG)
        self.assertIn("G-1", images.handle(OWNER, "gambar")[0].text)
        again = images.handle(OWNER, "gambar G-1")
        self.assertEqual([item.data for item in again[1:]], [b"sq", b"tl"])
        self.assertIn("tidak ada", images.handle(OWNER, "gambar G-9")[0].text)
        self.assertEqual(images.handle(OWNER, "gambar", JPEG)[0].text, HOW)
        self.assertNotIn("Inner", HOW)


class WhiteBackgroundTests(unittest.TestCase):
    def test_white_uses_the_remover_and_keeps_the_original(self):
        removed = []

        def remove(data):
            removed.append(data)
            return b"putih"

        images, state = maker()
        images._remove = remove
        out = images.handle(OWNER, "gambar Produk Uji A latar putih", JPEG)
        self.assertEqual(removed, [JPEG])
        self.assertEqual(images._render.calls[0][0], b"putih")
        self.assertIn("Latar dibuat putih.", out[0].text)
        self.assertEqual(images._store.files[state["rows"][0]["original_path"]], JPEG)

    def test_without_remover_the_photo_is_kept_and_said(self):
        images, _ = maker()
        out = images.handle(OWNER, "gambar Produk Uji A latar putih", JPEG)
        self.assertEqual(images._render.calls[0][0], JPEG)
        self.assertIn(product_images.NO_REMOVER, out[0].text)
        plain = images.handle(OWNER, "gambar Produk Uji A", JPEG)
        self.assertNotIn("Latar", plain[0].text)

    def test_remover_error_is_a_bad_photo(self):
        def remove(data):
            raise ValueError("bad")

        images, state = maker()
        images._remove = remove
        self.assertEqual(images.handle(OWNER, "gambar Produk Uji A latar putih", JPEG)[0].text, BAD_PHOTO)
        self.assertEqual(state["rows"], [])


class PressTests(unittest.TestCase):
    def test_button_uses_draft_title_and_product(self):
        state = {"rows": [], "drafts": {3: {"product_id": "p-1", "draft": "🎯 Judul:\nKardus kuat siap kirim\n\nlain"}}}
        images, _ = maker(state)
        self.assertEqual(images.press(OWNER, "gb:d:3")[0].text, NO_PHOTO)
        images.handle(OWNER, "gambar Produk Uji A", JPEG)
        out = images.press(OWNER, "gb:d:3")
        self.assertEqual(len(out), 3)
        self.assertEqual(state["rows"][1]["draft_number"], 3)
        self.assertEqual(images._render.calls[-1][2][-1], "Kardus kuat siap kirim")
        self.assertIn("tidak ada", images.press(OWNER, "gb:d:9")[0].text)
        self.assertEqual(images.press(OWNER, "kt:p:3"), [])


class FileStoreTests(unittest.TestCase):
    def test_reads_only_documents(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "x.jpg"
            path.write_bytes(b"x")
            with self.assertRaises(ValueError):
                FileStore().read(str(path))


if __name__ == "__main__":
    unittest.main()
