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

    def catalog_style_ready(self):
        return self.state.get("catalog_ready", True)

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


def maker(state=None, render=None, store=None, writers=(), **kwargs):
    state = state if state is not None else {"rows": [], "drafts": {}}

    @contextmanager
    def transactions():
        yield Tx(state, **kwargs)

    return ImageMaker(transactions, render or Render(), store or Store(), writers=writers), state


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
    def test_a_photo_sent_for_a_draft_makes_its_picture(self):
        state = {"rows": [], "drafts": {3: {"product_id": "p-1", "draft": "teks"}}}
        images, _ = maker(state)
        self.assertEqual(command_kind("gambar D-3", True), ("draft", 3))
        self.assertEqual(command_kind("Gambar d3"), ("draft", 3))
        out = images.handle(OWNER, "gambar D-3", JPEG)
        self.assertEqual(len(out), 3)
        self.assertEqual(state["rows"][0]["draft_number"], 3)
        self.assertIn("tidak ada", images.handle(OWNER, "gambar D-9", JPEG)[0].text)
        self.assertEqual(len(images.handle(OWNER, "gambar D-3")), 3)  # from the photo kept just now

    def test_button_uses_draft_title_and_product(self):
        state = {"rows": [], "drafts": {3: {"product_id": "p-1", "draft": "🎯 Judul:\nKardus kuat siap kirim\n\nlain"}}}
        images, _ = maker(state)
        self.assertIn("gambar D-3", images.press(OWNER, "gb:d:3")[0].text)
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



class Writer:
    def __init__(self, answer=None, fail=False):
        self.answer_, self.fail, self.asked = answer, fail, []

    def answer(self, instructions, request, schema):
        self.asked.append(request)
        if self.fail:
            raise RuntimeError("down")
        return self.answer_


class CatalogTests(unittest.TestCase):
    """AS5 (Owner 2026-12-22): the social media catalog shows the size and supporting lines, no name, no price."""

    def with_photo(self, writers=()):
        images, state = maker(writers=writers)
        images.handle(OWNER, "gambar Produk Uji A", JPEG)
        images._render.calls.clear()
        return images, state

    def test_no_catalog_for_a_sheet_and_the_general_photo(self):
        # Owner 2026-12-22: a sheet has no catalog for now; a product without a photo uses the general photo.
        from unittest import mock
        sheet = ("p-3", "Sheet Uji EF 100x120", "100x120", 9000, "", None)
        images, state = maker()
        with mock.patch.object(Tx, "products", lambda self: [PRODUCT, OTHER, sheet]):
            out = images.handle(OWNER, "katalog Sheet Uji EF 100x120 keterangan: Kokoh")
        self.assertEqual(out[0].text, product_images.SHEET_SKIPPED)
        self.assertTrue(product_images.is_sheet("lembaran karton uji"))
        self.assertFalse(product_images.is_sheet("Produk Uji A"))
        images._store.files["umum.jpg"] = JPEG
        with mock.patch.object(product_images, "default_photo", lambda: "umum.jpg"):
            out = images.handle(OWNER, "katalog Produk Uji A keterangan: Kokoh")
        self.assertIn("G-1", out[0].text)
        self.assertEqual(state["rows"][0]["original_path"], "umum.jpg")
        with mock.patch.object(product_images, "default_photo", lambda: None):
            self.assertEqual(images.handle(OWNER, "katalog Kotak Uji B keterangan: Kokoh")[0].text,
                             product_images.NO_PHOTO)

    def test_the_general_photo_never_becomes_a_products_own(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as root:
            general = Path(root) / "katalog-umum" / "a.jpg"
            self.assertIsNone(product_images.own_photo(str(general), Path(root) / "katalog-umum"))
            self.assertEqual(product_images.own_photo(f"{root}/b.jpg", Path(root) / "katalog-umum"), f"{root}/b.jpg")
            self.assertIsNone(product_images.own_photo(None))

    def test_the_general_photo_files(self):
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            self.assertIsNone(product_images.default_photo(root))

            class Disk:
                def save(self, data, folder, suffix):
                    folder.mkdir(parents=True, exist_ok=True)
                    path = folder / f"{len(list(folder.iterdir()))}{suffix}"
                    path.write_bytes(data)
                    return str(path)

            product_images.save_default_photo(b"\x89PNGsatu", Disk(), root)
            first = product_images.default_photo(root)
            self.assertTrue(first.endswith(".png"))
            import os
            os.utime(first, (1, 1))
            product_images.save_default_photo(JPEG, Disk(), root)
            self.assertTrue(product_images.default_photo(root).endswith(".jpg"))  # the newest one

    def test_commands_and_size(self):
        self.assertEqual(command_kind("katalog Produk Uji A"), ("propose", "Produk Uji A"))
        self.assertEqual(command_kind("katalog Produk Uji A keterangan: kokoh; siap kirim"),
                         ("catalog", "Produk Uji A", ["kokoh", "siap kirim"]))
        self.assertEqual(command_kind("Katalog Produk Uji A keterangan: kokoh", photo=True)[0], "catalog")
        self.assertIsNone(command_kind("katalog Produk Uji A", photo=True))
        self.assertEqual(product_images.dimensions("29x15,5x9,5"), "P 29 x L 15,5 x T 9,5 cm")
        self.assertEqual(product_images.dimensions("29 x 15.5 x 9.5 cm"), "P 29 x L 15,5 x T 9,5 cm")
        self.assertEqual(product_images.dimensions("20x30"), "P 20 x L 30 cm")
        self.assertEqual(product_images.dimensions("A4 besar"), "A4 besar")
        self.assertEqual(product_images.catalog_lines(
            ["Kokoh", "Harga Rp 2.000", "Produk Uji A bagus", "kokoh", "Siap kirim", "Bisa pesan", "Lebih"],
            ("produk uji a",)), ["Kokoh", "Siap kirim", "Bisa pesan"])

    def test_the_ai_proposes_then_the_button_makes_the_picture(self):
        writer = Writer({"keterangan": ["Kardus kokoh", "Harga Rp 2.000", "Siap kirim"]})
        images, state = self.with_photo((("Claude", writer),))
        reply = images.handle(OWNER, "katalog produk uji a")[0]
        self.assertIn("- Kardus kokoh\n- Siap kirim", reply.text)
        self.assertNotIn("Rp", reply.text)
        self.assertIn("katalog Produk Uji A keterangan: Kardus kokoh; Siap kirim", reply.text)
        self.assertIn("P 20 x L 20 x T 10 cm", writer.asked[0])
        self.assertNotIn("Produk Uji A", writer.asked[0])
        self.assertNotIn("2800", writer.asked[0])
        label, data = reply.buttons[0]
        self.assertEqual(label, product_images.CATALOG_BUTTON)
        out = images.press(OWNER, data)
        self.assertEqual(images._render.calls[-1][1:], ("katalog", ["P 20 x L 20 x T 10 cm", "Kardus kokoh",
                                                                    "Siap kirim"]))
        self.assertIn("G-2", out[0].text)
        self.assertEqual(state["rows"][-1]["style"], "katalog")
        self.assertEqual(images.press(OWNER, "kk:99")[0].text, product_images.CATALOG_GONE)

    def test_the_owner_writes_the_lines(self):
        images, state = self.with_photo()
        images.handle(OWNER, "katalog Produk Uji A keterangan: Kokoh dan rapi; Siap kirim")
        self.assertEqual(images._render.calls[-1][2], ["P 20 x L 20 x T 10 cm", "Kokoh dan rapi", "Siap kirim"])
        images.handle(OWNER, "gambar Produk Uji A katalog tulisan: Kokoh")
        self.assertEqual(images._render.calls[-1][1:], ("katalog", ["P 20 x L 20 x T 10 cm", "Kokoh"]))

    def test_the_elegant_picture_when_the_product_can_be_cut_out(self):
        class Remover:
            def __call__(self, data):
                return data

            def cutout(self, data):
                if data == b"rusak":
                    raise ValueError("no product")
                return b"png:" + data

        made = []
        images, state = maker()
        images._remove = Remover()
        images._catalog_check = lambda cut: ["Foto produk kecil."]
        images._catalog_render = lambda cut, shown: made.append((cut, shown)) or [
            ("persegi", b"es", "Instagram/Facebook feed"), ("tegak", b"et", "Story, Reels, TikTok, YouTube Shorts")]
        out = images.handle(OWNER, "katalog Produk Uji A keterangan: Kokoh", JPEG)
        self.assertEqual(made, [(b"png:" + JPEG, ["P 20 x L 20 x T 10 cm", "Kokoh"])])
        self.assertEqual(out[1].data, b"es")
        self.assertEqual(images._render.calls, [])
        self.assertIn("⚠️ Foto produk kecil.", out[0].text)
        images.handle(OWNER, "katalog Produk Uji A keterangan: Kokoh", b"rusak")
        self.assertEqual(images._render.calls[-1][1], "katalog")  # the plain picture instead

    def test_without_ai_photo_or_migration(self):
        images, _ = self.with_photo()
        self.assertEqual(images.handle(OWNER, "katalog Produk Uji A")[0].text, product_images.CATALOG_NO_AI)
        failing, _ = self.with_photo((("AI lokal", Writer(fail=True)),))
        self.assertEqual(failing.handle(OWNER, "katalog Produk Uji A")[0].text, product_images.CATALOG_FAILED)
        empty, _ = maker(writers=(("Claude", Writer({"keterangan": ["x"]})),))
        self.assertEqual(empty.handle(OWNER, "katalog Produk Uji A")[0].text, NO_PHOTO)
        old, state = maker(state={"rows": [], "drafts": {}, "catalog_ready": False})
        self.assertEqual(old.handle(OWNER, "katalog Produk Uji A")[0].text, product_images.CATALOG_NOT_READY)
        self.assertEqual(old.handle(WORKER, "katalog Produk Uji A")[0].text, ONLY)


if __name__ == "__main__":
    unittest.main()
