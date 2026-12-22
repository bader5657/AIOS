"""Digital Asset Generator AS4: hapus latar belakang foto produk (docs/business/aset_digital.md).

Owner 2026-12-21: AS4 "Sekarang sekalian". A small AI (ISNet, the `isnet-general-use` model, about 170 MB) runs
on this server's processor: the photo never leaves the server. The model file is checked against its SHA-256
before use. The product is cut out, put on white and trimmed to its edges, then image_render makes the pictures.

Needs `onnxruntime` and `numpy` in the app's venv and the model file; without them `configured()` gives None and
pictures are made with the photo's own background.
"""
import hashlib
import os
import threading
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps

MODEL = Path(os.environ.get("AIOS_BACKGROUND_MODEL", "/opt/aios/data/models/isnet-general-use.onnx"))
MODEL_SHA256 = "60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a"
SIDE = 1024
MARGIN = 0.06
MAX_PIXELS = 40_000_000
WHITE = (255, 255, 255)
CUT = 0.5  # the mask's level counted as the product when finding its edges


def _sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


class BackgroundRemover:
    """remove(photo bytes) -> PNG bytes of the product on white, trimmed. Raises ValueError for a bad photo."""

    def __init__(self, session, numpy):
        self._session, self._np = session, numpy
        self._input = session.get_inputs()[0].name
        self._lock = threading.Lock()

    def mask(self, picture):
        np = self._np
        small = picture.convert("RGB").resize((SIDE, SIDE), Image.Resampling.LANCZOS)
        data = np.asarray(small, dtype=np.float32)
        data = data / max(float(data.max()), 1e-6) - 0.5
        with self._lock:
            out = self._session.run(None, {self._input: data.transpose(2, 0, 1)[np.newaxis].astype(np.float32)})[0]
        found = out[0, 0]
        low, high = float(found.min()), float(found.max())
        found = (found - low) / max(high - low, 1e-6)
        mask = Image.fromarray((found * 255).clip(0, 255).astype(np.uint8), "L")
        return mask.resize(picture.size, Image.Resampling.LANCZOS)

    def cutout(self, data):
        """AS5: PNG bytes of the product alone on a transparent background, trimmed to it; ValueError for a bad
        photo or when no product is found."""
        try:
            Image.MAX_IMAGE_PIXELS = MAX_PIXELS
            picture = ImageOps.exif_transpose(Image.open(BytesIO(data))).convert("RGB")
        except Exception as error:  # Pillow raises many kinds for a bad file
            raise ValueError("bad photo") from error
        mask = self.mask(picture)
        box = mask.point(lambda value: 255 if value >= CUT * 255 else 0).getbbox()
        if box is None:
            raise ValueError("no product found")
        product = picture.convert("RGBA")
        product.putalpha(mask)
        out = BytesIO()
        product.crop(box).save(out, "PNG")
        return out.getvalue()

    def __call__(self, data):
        try:
            Image.MAX_IMAGE_PIXELS = MAX_PIXELS
            picture = ImageOps.exif_transpose(Image.open(BytesIO(data))).convert("RGB")
        except Exception as error:  # Pillow raises many kinds for a bad file
            raise ValueError("bad photo") from error
        mask = self.mask(picture)
        white = Image.new("RGB", picture.size, WHITE)
        white.paste(picture, (0, 0), mask)
        box = mask.point(lambda value: 255 if value >= CUT * 255 else 0).getbbox()
        if box is None:  # nothing found: keep the photo as it was
            return data
        width, height = box[2] - box[0], box[3] - box[1]
        pad = int(max(width, height) * MARGIN)
        box = (max(box[0] - pad, 0), max(box[1] - pad, 0), min(box[2] + pad, picture.width),
               min(box[3] + pad, picture.height))
        out = BytesIO()
        white.crop(box).save(out, "PNG")
        return out.getvalue()


def configured(model=MODEL):
    """A BackgroundRemover, or None (with the reason printed) when the package or the model is missing."""
    try:
        import numpy
        import onnxruntime
    except ImportError:
        print("Background removal: DISABLED (onnxruntime/numpy not installed)", flush=True)
        return None
    if not model.is_file():
        print("Background removal: DISABLED (model file missing)", flush=True)
        return None
    if _sha256(model) != MODEL_SHA256:
        print("Background removal: DISABLED (model file does not match its SHA-256)", flush=True)
        return None
    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = 2  # leave the rest of the processor to AIOS and the local AI
    session = onnxruntime.InferenceSession(str(model), options, providers=["CPUExecutionProvider"])
    print("Background removal: enabled", flush=True)
    return BackgroundRemover(session, numpy)


_SHARED = []
_SHARED_LOCK = threading.Lock()


def shared():
    """The one BackgroundRemover of this process (the model is loaded once for the bot and the web), or None."""
    with _SHARED_LOCK:
        if not _SHARED:
            _SHARED.append(configured())
        return _SHARED[0]
