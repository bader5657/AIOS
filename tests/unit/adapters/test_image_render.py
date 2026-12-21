import unittest
from io import BytesIO

from PIL import Image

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


if __name__ == "__main__":
    unittest.main()
