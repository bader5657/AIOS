import unittest
from io import BytesIO

from PIL import Image, ImageDraw

from core.adapters import image_render


def photo(size=(800, 600), colour=(200, 120, 40), kind="JPEG"):
    out = BytesIO()
    Image.new("RGB", size, colour).save(out, kind)
    return out.getvalue()


class ImageRenderTests(unittest.TestCase):
    def test_two_sizes_for_every_style(self):
        for style in image_render.STYLES:
            made = image_render.make_all(photo(), style, ["Kardus ukuran 20x20x10", "Ready stock", "Promo"])
            self.assertEqual([name for name, _, _ in made], ["persegi", "tegak"])
            sizes = [Image.open(BytesIO(data)).size for _, data, _ in made]
            self.assertEqual(sizes, [(1080, 1080), (1080, 1920)])
            for _, data, _ in made:
                self.assertEqual(Image.open(BytesIO(data)).format, "JPEG")

    def test_label_has_dark_blue_band_and_colours_kept(self):
        picture = Image.open(BytesIO(image_render.make_all(photo((1000, 1000)), "label", ["Kardus"])[0][1]))
        band = picture.getpixel((5, 1075))
        middle = picture.getpixel((540, 300))
        self.assertTrue(all(abs(a - b) < 20 for a, b in zip(band, image_render.NAVY)), band)
        self.assertTrue(all(abs(a - b) < 20 for a, b in zip(middle, (200, 120, 40))), middle)

    def test_wide_photo_shown_whole_on_white_when_tall(self):
        picture = Image.open(BytesIO(image_render.make_all(photo((1600, 400)), "polos", [])[1][1]))
        self.assertTrue(all(value > 240 for value in picture.getpixel((540, 40))))
        self.assertTrue(all(abs(a - b) < 20 for a, b in zip(picture.getpixel((540, 960)), (200, 120, 40))))

    def test_png_and_bad_data(self):
        self.assertEqual(len(image_render.make_all(photo(kind="PNG"), "bingkai", ["Kardus"])), 2)
        with self.assertRaises(ValueError):
            image_render.make_all(b"bukan foto", "label", ["Kardus"])

    def test_long_words_do_not_fail(self):
        made = image_render.make_all(photo(), "bingkai", ["Kardus ukuran 20x20x10", "kata " * 40])
        self.assertEqual(len(made), 2)



class CatalogRenderTests(unittest.TestCase):
    """AS5: the social media catalog picture, the website card and the PDF."""

    def test_catalog_style_puts_the_size_under_the_photo_on_white(self):
        square = Image.open(BytesIO(image_render.make_all(
            photo((800, 800)), "katalog", ["P 29 x L 15,5 x T 9,5 cm", "Kardus kokoh"])[0][1]))
        self.assertTrue(all(value > 240 for value in square.getpixel((5, 5))))
        self.assertTrue(all(abs(a - b) < 25 for a, b in zip(square.getpixel((540, 350)), (200, 120, 40))))
        self.assertTrue(all(abs(a - b) < 25 for a, b in zip(square.getpixel((540, 1080 - 324 + 3)),
                                                            image_render.NAVY)))

    def test_card_and_pdf(self):
        card = image_render.catalog_card(photo(), "Produk Uji A", "P 29 x L 15,5 x T 9,5 cm", "Rp 2.800")
        picture = Image.open(BytesIO(card))
        self.assertEqual((picture.format, picture.size), ("JPEG", (1080, 1350)))
        self.assertTrue(all(abs(a - b) < 25 for a, b in zip(picture.getpixel((5, 1340)), image_render.NAVY)))
        pdf = image_render.catalog_pdf([card] * 5, "Katalog produk")
        self.assertTrue(pdf.startswith(b"%PDF"))
        import re
        self.assertEqual(len(re.findall(rb"/Type\s*/Page\b", pdf)), 2)  # five cards, four to a page
        with self.assertRaises(ValueError):
            image_render.catalog_card(b"bukan foto", "x", "", "")


    def test_elegant_catalog_from_a_cutout(self):
        # Owner 2026-12-22: studio light with soft blue, sizes along the box, notes on a dark blue band.
        cutout = Image.new("RGBA", (600, 400), (0, 0, 0, 0))
        ImageDraw.Draw(cutout).polygon([(0, 60), (420, 0), (600, 120), (580, 330), (300, 400), (10, 300)],
                                       fill=(170, 120, 70, 255))
        out = BytesIO()
        cutout.save(out, "PNG")
        made = image_render.make_catalog(out.getvalue(), ["P 32 x L 19 x T 11 cm", "Kardus kokoh", "Siap kirim"])
        self.assertEqual([name for name, _, _ in made], ["persegi", "tegak"])
        square = Image.open(BytesIO(made[0][1]))
        self.assertEqual(square.size, (1080, 1080))
        corner = square.getpixel((1075, 3))
        self.assertTrue(corner[2] > corner[0] + 40, corner)  # light blue
        self.assertTrue(all(abs(a - b) < 30 for a, b in zip(square.getpixel((5, 1075)), image_render.DEEP)))
        self.assertTrue(min(square.getpixel((10, 80))) > 230)  # the white ribbon with the first note
        self.assertEqual(image_render._sizes("P 32 x L 19 x T 11 cm"), ("32 cm", "19 cm", "11 cm"))
        self.assertIsNone(image_render._sizes("A4 besar"))
        plain = image_render.make_catalog(out.getvalue(), ["A4 besar"])  # no sizes to draw, no notes
        self.assertEqual(Image.open(BytesIO(plain[1][1])).size, (1080, 1920))
        with self.assertRaises(ValueError):
            image_render.make_catalog(photo(), ["P 1 x L 2 x T 3 cm"])  # a JPEG has no cutout

    def test_self_check_of_the_cut_out_photo(self):
        def png(picture):
            out = BytesIO()
            picture.save(out, "PNG")
            return out.getvalue()

        good = Image.new("RGBA", (900, 600), (190, 150, 100, 255))
        self.assertEqual(image_render.catalog_check(png(good)), [])
        small = Image.new("RGBA", (300, 200), (190, 150, 100, 255))
        self.assertIn("kecil", image_render.catalog_check(png(small))[0])
        ragged = Image.new("RGBA", (900, 600), (190, 150, 100, 0))
        draw = ImageDraw.Draw(ragged)
        draw.rectangle((0, 0, 899, 40), fill=(190, 150, 100, 255))
        draw.rectangle((0, 560, 899, 599), fill=(190, 150, 100, 255))
        self.assertTrue(any("kurang rapi" in warning for warning in image_render.catalog_check(png(ragged))))
        dark = Image.new("RGBA", (900, 600), (15, 12, 10, 255))
        self.assertTrue(any("gelap" in warning for warning in image_render.catalog_check(png(dark))))
        self.assertEqual(image_render.catalog_check(b"rusak"), ["Foto tidak terbaca."])

    def test_size_labels_pick_the_readable_colour(self):
        light = Image.new("RGBA", (200, 200), (190, 220, 245, 255))
        dark = Image.new("RGBA", (200, 200), image_render.DEEP + (255,))
        self.assertEqual(image_render._readable(light, (0, 0, 200, 200)), image_render.NAVY)
        self.assertEqual(image_render._readable(dark, (0, 0, 200, 200)), image_render.WHITE)
        self.assertGreater(image_render.contrast(image_render.NAVY, (190, 220, 245)), 3)

    def test_studio_light_evens_a_dark_photo_and_keeps_the_cutout(self):
        dark = Image.new("RGBA", (400, 300), (0, 0, 0, 0))
        ImageDraw.Draw(dark).rectangle((50, 50, 350, 250), fill=(70, 50, 30, 255))
        lit = image_render.studio_light(dark)
        self.assertEqual(lit.size, dark.size)
        self.assertEqual(lit.getpixel((5, 5))[3], 0)  # still cut out
        before, after = dark.getpixel((200, 150)), lit.getpixel((200, 150))
        self.assertGreater(sum(after[:3]), sum(before[:3]))  # brighter
        self.assertGreater(after[0], after[2])  # still brown, no tint
        top_left, bottom_right = lit.getpixel((60, 60)), lit.getpixel((340, 240))
        self.assertGreater(sum(top_left[:3]), sum(bottom_right[:3]))  # the key light from the top left

    def test_website_and_social_pictures_for_every_product(self):
        out = BytesIO()
        Image.new("RGB", (500, 300), (190, 150, 100)).save(out, "JPEG")  # a photo without a cutout: used whole
        card = Image.open(BytesIO(image_render.catalog_web(out.getvalue(), "Produk Uji A", "P 32 x L 19 x T 11 cm",
                                                           "Rp 2.800")))
        self.assertEqual(card.size, (1080, 1350))
        self.assertTrue(all(abs(a - b) < 6 for a, b in zip(card.getpixel((540, 1345)), image_render.NAVY)))
        plain = image_render.catalog_web(out.getvalue(), "Kotak Uji B", "", "")  # no size, no price
        self.assertEqual(Image.open(BytesIO(plain)).size, (1080, 1350))
        made = image_render.catalog_social(out.getvalue(), "P 32 x L 19 x T 11 cm")
        self.assertEqual([(name, Image.open(BytesIO(data)).size) for name, data, _ in made],
                         [("persegi", (1080, 1080)), ("tegak", (1080, 1920))])
        with self.assertRaises(ValueError):
            image_render.catalog_web(b"bukan foto", "x", "", "")
        huge = BytesIO()
        Image.new("L", (8000, 6000)).save(huge, "PNG")  # 48 megapixels: over the limit, refused before loading
        with self.assertRaises(ValueError):
            image_render.open_cutout(huge.getvalue())

    def test_front_view_skips_the_lid_that_sticks_out(self):
        # A box photographed straight from the front: the lid is wider than the body.
        mask = Image.new("L", (600, 300), 0)
        draw = ImageDraw.Draw(mask)
        draw.rectangle((0, 0, 599, 80), fill=255)  # the lid
        draw.rectangle((30, 80, 569, 299), fill=255)  # the body
        (left, base), (right, _), roof = image_render._front_view(mask)
        self.assertEqual((left, right, roof), (30, 569, 0))
        self.assertGreaterEqual(base, 296)
        cutout = Image.new("RGBA", mask.size, (170, 120, 70, 0))
        cutout.putalpha(mask)
        out = BytesIO()
        cutout.save(out, "PNG")
        made = image_render.make_catalog(out.getvalue(), ["P 32 x L 19 x T 11 cm", "Kokoh"])
        self.assertEqual(Image.open(BytesIO(made[0][1])).size, (1080, 1080))


if __name__ == "__main__":
    unittest.main()
