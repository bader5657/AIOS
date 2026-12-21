"""Digital Asset Generator AS1: a product photo made ready to post (docs/business/aset_digital.md).

Code only, on this server (Pillow); the photo never leaves it. Two sizes are made at once (Owner 2026-12-21:
"untuk YouTube buat YouTube short saja biar bisa dibuat semua sekaligus"): square for the Instagram and
Facebook feed, tall for Story, Reels, TikTok and YouTube Shorts. Colours: white and dark blue (Owner's choice).
Three styles: polos (the photo only, tidied), bingkai (white card with a dark blue edge and the words under the
photo), label (the photo filling the picture with a dark blue band of words at the bottom).
"""
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont, ImageOps

SIZES = (("persegi", (1080, 1080), "Instagram/Facebook feed"),
         ("tegak", (1080, 1920), "Story, Reels, TikTok, YouTube Shorts"))
STYLES = ("polos", "bingkai", "label")
WHITE = (255, 255, 255)
NAVY = (31, 42, 68)
MAX_PIXELS = 40_000_000
MAX_LINE = 60
QUALITY = 90
CLOSE = 1.25  # shapes this close are filled (a little is cut); others are shown whole


def _font(size):
    return ImageFont.load_default(size=size)


def _fit_text(draw, text, width, size):
    """The largest font no bigger than `size` that fits `width`, and the text cut when it never fits."""
    while size > 22:
        font = _font(size)
        if draw.textlength(text, font=font) <= width:
            return font, text
        size -= 4
    font = _font(22)
    while text and draw.textlength(text + "…", font=font) > width:
        text = text[:-1]
    return font, text + "…"


def _write(draw, lines, box, colour):
    """Lines centred in box (left, top, right, bottom); the first line larger."""
    left, top, right, bottom = box
    width, height = right - left, bottom - top
    if not lines:
        return
    first = max(36, min(76, height // (len(lines) + 1)))
    fonts = []
    for number, line in enumerate(lines):
        fonts.append(_fit_text(draw, line, width, first if number == 0 else int(first * 0.72)))
    gap = 14
    total = sum(font.size for font, _ in fonts) + gap * (len(fonts) - 1)
    y = top + max(0, (height - total) // 2)
    for font, text in fonts:
        x = left + (width - draw.textlength(text, font=font)) / 2
        draw.text((x, y), text, font=font, fill=colour)
        y += font.size + gap


def open_photo(data):
    """The photo upright (as the camera held it) in RGB; ValueError when it is not a usable picture."""
    try:
        picture = Image.open(BytesIO(data))
        if picture.width * picture.height > MAX_PIXELS:
            raise ValueError("photo too large")
        picture = ImageOps.exif_transpose(picture)
        if picture.mode in ("RGBA", "LA") or (picture.mode == "P" and "transparency" in picture.info):
            background = Image.new("RGB", picture.size, WHITE)
            background.paste(picture.convert("RGBA"), mask=picture.convert("RGBA").split()[-1])
            picture = background
        picture = picture.convert("RGB")
    except (OSError, Image.DecompressionBombError) as error:
        raise ValueError("not a picture") from error
    # Colours are kept exactly as photographed: the box must look like the real one.
    return picture


def _place(photo, size, bottom=0):
    """The photo filling `size` when its shape is close; else whole, centred on white above `bottom` pixels
    (a wide photo in a tall picture is not cut to a thin strip)."""
    width, height = size
    shape, target = photo.width / photo.height, width / (height - bottom)
    if max(shape, target) / min(shape, target) <= CLOSE:
        return ImageOps.fit(photo, size, Image.LANCZOS)
    canvas = Image.new("RGB", size, WHITE)
    picture = ImageOps.contain(photo, (width, height - bottom), Image.LANCZOS)
    canvas.paste(picture, ((width - picture.width) // 2, (height - bottom - picture.height) // 2))
    return canvas


def render(photo, size, style, lines):
    """One finished picture (PIL image) of `size` from an opened photo; lines: the words, first one larger."""
    if style not in STYLES:
        raise ValueError("unknown style")
    width, height = size
    lines = [str(line)[:MAX_LINE] for line in lines if str(line).strip()]
    if style == "polos" or not lines:
        return _place(photo, size)
    if style == "label":
        band = int(height * (0.24 if width == height else 0.17))
        canvas = _place(photo, size, band)
        draw = ImageDraw.Draw(canvas)
        draw.rectangle((0, height - band, width, height), fill=NAVY)
        _write(draw, lines, (50, height - band + 16, width - 50, height - 16), WHITE)
        return canvas
    edge = 24
    canvas = Image.new("RGB", size, WHITE)
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((0, 0, width - 1, height - 1), outline=NAVY, width=edge)
    words = int(height * (0.22 if width == height else 0.16))
    inner = (edge + 36, edge + 36, width - edge - 36, height - edge - words)
    picture = ImageOps.contain(photo, (inner[2] - inner[0], inner[3] - inner[1]), Image.LANCZOS)
    canvas.paste(picture, (inner[0] + (inner[2] - inner[0] - picture.width) // 2,
                           inner[1] + (inner[3] - inner[1] - picture.height) // 2))
    _write(draw, lines, (edge + 40, height - edge - words, width - edge - 40, height - edge - 12), NAVY)
    return canvas


def jpeg(picture):
    out = BytesIO()
    picture.save(out, "JPEG", quality=QUALITY, optimize=True)
    return out.getvalue()


def make_all(data, style, lines):
    """[(size name, JPEG bytes, use)] for every size, from the photo's bytes."""
    photo = open_photo(data)
    return [(name, jpeg(render(photo, size, style, lines)), use) for name, size, use in SIZES]
