import tempfile
import unittest
from io import BytesIO
from pathlib import Path

import numpy
from PIL import Image, ImageDraw

from core.adapters import background_removal
from core.adapters.background_removal import BackgroundRemover


def photo():
    picture = Image.new("RGB", (800, 600), (120, 160, 90))
    ImageDraw.Draw(picture).rectangle((300, 200, 500, 400), fill=(180, 130, 70))
    out = BytesIO()
    picture.save(out, "JPEG")
    return out.getvalue()


class Input:
    name = "input_image"


class Session:
    """Marks the middle square of the 1024 input as the product."""

    def __init__(self):
        self.shapes = []

    def get_inputs(self):
        return [Input()]

    def run(self, outputs, feed):
        data = feed["input_image"]
        self.shapes.append(data.shape)
        found = numpy.zeros((1, 1, 1024, 1024), dtype=numpy.float32)
        found[0, 0, 341:683, 384:640] = 1.0  # the square at (300..500, 200..400) of 800x600
        return [found]


class BackgroundRemoverTests(unittest.TestCase):
    def test_cut_out_on_white_and_trimmed(self):
        session = Session()
        out = Image.open(BytesIO(BackgroundRemover(session, numpy)(photo())))
        self.assertEqual(session.shapes, [(1, 3, 1024, 1024)])
        self.assertLess(out.width, 400)
        self.assertEqual(out.getpixel((1, 1)), (255, 255, 255))
        middle = out.getpixel((out.width // 2, out.height // 2))
        self.assertTrue(all(abs(a - b) < 20 for a, b in zip(middle, (180, 130, 70))), middle)

    def test_cutout_is_the_product_on_transparent(self):
        # AS5: the elegant catalog picture puts the product alone on its own studio background.
        out = Image.open(BytesIO(BackgroundRemover(Session(), numpy).cutout(photo())))
        self.assertEqual(out.mode, "RGBA")
        self.assertTrue(190 <= out.width <= 210 and 190 <= out.height <= 210, out.size)
        middle = out.getpixel((out.width // 2, out.height // 2))
        self.assertEqual(middle[3], 255)
        with self.assertRaises(ValueError):
            BackgroundRemover(Session(), numpy).cutout(b"bukan foto")

    def test_bad_photo(self):
        with self.assertRaises(ValueError):
            BackgroundRemover(Session(), numpy)(b"bukan foto")

    def test_not_configured_without_the_model_or_with_a_wrong_one(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertIsNone(background_removal.configured(Path(folder) / "tidak-ada.onnx"))
            wrong = Path(folder) / "model.onnx"
            wrong.write_bytes(b"bukan model")
            self.assertIsNone(background_removal.configured(wrong))


if __name__ == "__main__":
    unittest.main()
