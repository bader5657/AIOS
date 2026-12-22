"""Digital Asset Generator AS1: a product photo made ready to post (docs/business/aset_digital.md).

Code only, on this server (Pillow); the photo never leaves it. Two sizes are made at once (Owner 2026-12-21:
"untuk YouTube buat YouTube short saja biar bisa dibuat semua sekaligus"): square for the Instagram and
Facebook feed, tall for Story, Reels, TikTok and YouTube Shorts. Colours: white and dark blue (Owner's choice).
Three styles: polos (the photo only, tidied), bingkai (white card with a dark blue edge and the words under the
photo), label (the photo filling the picture with a dark blue band of words at the bottom).

Katalog AS5 (Owner 2026-12-22): style katalog for social media (the photo on white, under it the size as
P × L × T in dark blue and up to three lines that support the photo; no name, no price), and for the website a
card per product (photo, name, size, price) and a PDF of all the cards to download.
"""
from io import BytesIO

import math
import re

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

SIZES = (("persegi", (1080, 1080), "Instagram/Facebook feed"),
         ("tegak", (1080, 1920), "Story, Reels, TikTok, YouTube Shorts"))
STYLES = ("polos", "bingkai", "label", "katalog")
WHITE = (255, 255, 255)
NAVY = (31, 42, 68)
MAX_PIXELS = 40_000_000
MAX_LINE = 60
QUALITY = 90
CLOSE = 1.25  # shapes this close are filled (a little is cut); others are shown whole


BOLD = ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf")
SKY = (214, 228, 246)  # the soft blue around the studio light
BLUE = (37, 99, 175)


def _font(size):
    return ImageFont.load_default(size=size)


def _bold(size):
    for path in BOLD:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return _font(size)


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
    if style == "katalog":
        return _catalog(photo, size, lines)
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


def _catalog(photo, size, lines):
    """AS5 social media: the photo whole on white, a thin dark blue line, the size large, the notes under it."""
    width, height = size
    words = int(height * (0.30 if width == height else 0.24))
    canvas = Image.new("RGB", size, WHITE)
    margin = 48
    picture = ImageOps.contain(photo, (width - 2 * margin, height - words - 2 * margin), Image.LANCZOS)
    canvas.paste(picture, ((width - picture.width) // 2, margin + (height - words - 2 * margin - picture.height) // 2))
    draw = ImageDraw.Draw(canvas)
    top = height - words
    draw.rectangle((margin * 2, top, width - margin * 2, top + 6), fill=NAVY)
    _write(draw, lines[:4], (margin, top + 24, width - margin, height - margin // 2), NAVY)
    return canvas


def _studio(size):
    """A white studio light in the middle fading to soft blue at the edges."""
    width, height = size
    small = Image.new("RGB", (64, int(64 * height / width)))
    centre_x, centre_y = 32, small.height * 0.42
    reach = math.hypot(32, max(centre_y, small.height - centre_y))
    small.putdata([tuple(int(255 + (sky - 255) * min(1.0, (math.hypot(x - centre_x, y - centre_y) / reach) ** 1.6))
                         for sky in SKY) for y in range(small.height) for x in range(64)])
    return small.resize(size, Image.Resampling.BICUBIC)


def _corners(mask):
    """The product's bottom-left, front (lowest) and bottom-right points and its right edge's top, from its mask
    (the box's bottom edges and its height, as a photo of a box at an angle shows them)."""
    width, height = mask.size
    pixels = mask.load()
    columns = []
    for x in range(width):
        found = [y for y in range(0, height, 2) if pixels[x, y] >= 128]
        columns.append((min(found), max(found)) if found else None)
    filled = [x for x, column in enumerate(columns) if column]
    left, right = filled[0], filled[-1]
    edge = max(2, (right - left) // 40)
    bottom = lambda xs: max((columns[x][1] for x in xs if columns[x]), default=height - 1)
    top = lambda xs: min((columns[x][0] for x in xs if columns[x]), default=0)
    front = max(filled, key=lambda x: (columns[x][1], -abs(x - (left + right) / 2)))
    return ((left, bottom(range(left, left + edge))), (front, columns[front][1]),
            (right, bottom(range(right - edge, right + 1))), (right, top(range(right - edge, right + 1))))


def _measure(canvas, start, end, label, outward, colour, font, trim=(0, 0)):
    """A dimension line with end ticks from start to end, shifted `outward` pixels (a direction), and its label
    along it on the outer side. trim shortens it at its start and end (pixels), so two lines meeting at the box's
    front corner stay apart (Owner 2026-12-22: "ini gandeng")."""
    (x1, y1), (x2, y2) = start, end
    length = math.hypot(x2 - x1, y2 - y1) or 1
    ux, uy = (x2 - x1) / length, (y2 - y1) / length
    x1, y1 = x1 + ux * trim[0], y1 + uy * trim[0]
    x2, y2 = x2 - ux * trim[1], y2 - uy * trim[1]
    nx, ny = outward
    x1, y1, x2, y2 = x1 + nx, y1 + ny, x2 + nx, y2 + ny
    # Drawn four times larger and made smaller: smooth edges.
    scale = 4
    layer = Image.new("RGBA", (canvas.width * scale, canvas.height * scale), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    s = lambda *values: [value * scale for value in values]
    draw.line(s(x1, y1, x2, y2), fill=colour, width=5 * scale)
    tx, ty = -(y2 - y1) / length * 13, (x2 - x1) / length * 13
    for x, y in ((x1, y1), (x2, y2)):
        draw.line(s(x - tx, y - ty, x + tx, y + ty), fill=colour, width=5 * scale)
        draw.ellipse(s(x - 6, y - 6, x + 6, y + 6), fill=colour)
    layer = layer.resize(canvas.size, Image.Resampling.LANCZOS)
    canvas.alpha_composite(layer)
    # The size on a white pill with a thin blue edge, upright: easy to read on any photo.
    probe = ImageDraw.Draw(canvas)
    box = probe.textbbox((0, 0), label, font=font)
    pad_x, pad_y = int(font.size * 0.55), int(font.size * 0.28)
    pill_w, pill_h = box[2] - box[0] + 2 * pad_x, box[3] - box[1] + 2 * pad_y
    side = math.hypot(nx, ny) or 1
    # Out from the line far enough that no corner of the pill touches it, and always inside the picture.
    ux, uy = (x2 - x1) / length, (y2 - y1) / length
    vx, vy = nx / side, ny / side
    normal = abs(-uy * vx + ux * vy) or 1
    reach = (abs(-uy) * pill_w / 2 + abs(ux) * pill_h / 2)
    away = reach / normal + 16
    mx, my = (x1 + x2) / 2 + vx * away, (y1 + y2) / 2 + vy * away
    mx = min(max(mx, pill_w / 2 + 12), canvas.width - pill_w / 2 - 12)
    my = min(max(my, pill_h / 2 + 12), canvas.height - pill_h / 2 - 12)
    pill = Image.new("RGBA", (pill_w * scale, pill_h * scale), (0, 0, 0, 0))
    ImageDraw.Draw(pill).rounded_rectangle((0, 0, pill_w * scale - 1, pill_h * scale - 1), radius=pill_h * scale // 2,
                                           fill=(255, 255, 255, 240), outline=BLUE, width=3 * scale)
    pill = pill.resize((pill_w, pill_h), Image.Resampling.LANCZOS)
    ImageDraw.Draw(pill).text((pad_x - box[0], pad_y - box[1]), label, font=font, fill=colour)
    canvas.alpha_composite(pill, (int(mx - pill_w / 2), int(my - pill_h / 2)))


def _sizes(first_line):
    """("29 cm", "15,5 cm", "9,5 cm") from "P 29 x L 15,5 x T 9,5 cm"; None for any other line."""
    found = re.fullmatch(r"P ([0-9,]+) x L ([0-9,]+) x T ([0-9,]+) cm", first_line or "")
    return tuple(f"{number} cm" for number in found.groups()) if found else None


def catalog_scene(cutout, size, lines):
    """AS5 social media, the elegant way (Owner 2026-12-22: "lebih menarik dan elegant terutama pencahayaan,
    dan kombinasikan dengan warna biru"): the product alone (cutout: RGBA) under a studio light fading to soft
    blue, brightened a little, a soft shadow under it, its length, width and height drawn along its edges in dark
    blue as in the Owner's example, and the supporting lines on a dark blue band."""
    width, height = size
    lines = [str(line)[:MAX_LINE] for line in lines if str(line).strip()]
    sizes = _sizes(lines[0]) if lines else None
    notes = lines[1:] if sizes else lines
    band = int(height * (0.2 if width == height else 0.16)) if notes else 0
    canvas = _studio((width, height - band)).convert("RGBA")
    product = cutout.convert("RGBA")
    alpha = product.getchannel("A")
    product = ImageEnhance.Sharpness(ImageEnhance.Contrast(ImageEnhance.Brightness(
        product.convert("RGB")).enhance(1.07)).enhance(1.08)).enhance(1.25).convert("RGBA")
    product.putalpha(alpha)
    room = (int(width * (0.6 if width == height else 0.7)), int((height - band) * (0.5 if width == height else 0.38)))
    product = ImageOps.contain(product, room, Image.Resampling.LANCZOS)
    left = (width - product.width) // 2 - (int(width * 0.06) if sizes else 0)
    top = int((height - band) * 0.47) - product.height // 2
    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse((left + product.width * 0.06, top + product.height * 0.9,
                                    left + product.width * 0.98, top + product.height * 1.06),
                                   fill=(20, 30, 50, 110))
    canvas = Image.alpha_composite(canvas, shadow.filter(ImageFilter.GaussianBlur(28)))
    canvas.paste(product, (left, top), product)
    if sizes:
        mask = product.getchannel("A")
        (lx, ly), (fx, fy), (rx, ry), (tx, ty) = [(x + left, y + top) for x, y in _corners(mask)]
        font = _bold(max(30, width // 30))
        gap = 30
        if min(fx - lx, rx - fx) > product.width * 0.18:  # an angle: two bottom edges meet at the front corner
            apart = max(22, width // 40)
            _measure(canvas, (lx, ly), (fx, fy), sizes[0], (0, gap), NAVY, font, trim=(0, apart))
            _measure(canvas, (fx, fy), (rx, ry), sizes[1], (0, gap), NAVY, font, trim=(apart, 0))
        else:  # straight from the front: the length under it, the width as a short slant at its corner
            _measure(canvas, (lx, max(ly, fy)), (rx, max(ry, fy)), sizes[0], (0, gap), NAVY, font)
            depth = product.height * 0.22
            _measure(canvas, (rx + gap, ry), (rx + gap + depth, ry - depth), sizes[1], (gap * 0.7, gap * 0.7),
                     NAVY, font)
        _measure(canvas, (tx, ty), (rx, ry), sizes[2], (gap * 1.2, 0), NAVY, font)
    canvas = canvas.convert("RGB")
    if band:
        picture = Image.new("RGB", (width, height), WHITE)
        picture.paste(canvas, (0, 0))
        draw = ImageDraw.Draw(picture)
        # A white band under the light: the first note on a dark blue pill, the others in dark blue under it.
        top = height - band
        font = _bold(max(30, width // 28))
        first = notes[0]
        font, first = _fit_text(draw, first, width - 200, font.size) if draw.textlength(first, font=font) > width - 200 \
            else (font, first)
        box = draw.textbbox((0, 0), first, font=font)
        pill_w, pill_h = box[2] - box[0] + 80, box[3] - box[1] + 36
        left_ = (width - pill_w) // 2
        pill_top = top + int(band * 0.14)
        draw.rounded_rectangle((left_, pill_top, left_ + pill_w, pill_top + pill_h), radius=pill_h // 2, fill=NAVY)
        draw.text((left_ + 40 - box[0], pill_top + 18 - box[1]), first, font=font, fill=WHITE)
        rest = " · ".join(notes[1:3])
        if rest:
            small, rest = _fit_text(draw, rest, width - 120, max(26, width // 36))
            y = pill_top + pill_h + int(band * 0.1)
            draw.text(((width - draw.textlength(rest, font=small)) / 2, y), rest, font=small, fill=NAVY)
        draw.rectangle((0, height - 10, width, height), fill=BLUE)
        return picture
    return canvas


def make_catalog(cutout_data, lines):
    """[(size name, JPEG bytes, use)] of the elegant catalog picture from the product's cutout (PNG, RGBA)."""
    try:
        cutout = Image.open(BytesIO(cutout_data))
        cutout.load()
    except (OSError, Image.DecompressionBombError) as error:
        raise ValueError("not a picture") from error
    if "A" not in cutout.getbands() or cutout.getchannel("A").getbbox() is None:
        raise ValueError("no cutout")
    return [(name, jpeg(catalog_scene(cutout, size, lines)), use) for name, size, use in SIZES]


def catalog_card(photo_data, name, size_text, price_text):
    """AS5 website: one product card (JPEG bytes, 1080 × 1350): photo, name, size, price."""
    photo = open_photo(photo_data)
    width, height = 1080, 1350
    words = 330
    canvas = Image.new("RGB", (width, height), WHITE)
    margin = 40
    picture = ImageOps.contain(photo, (width - 2 * margin, height - words - 2 * margin), Image.LANCZOS)
    canvas.paste(picture, ((width - picture.width) // 2, margin + (height - words - 2 * margin - picture.height) // 2))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((0, height - words, width, height), fill=NAVY)
    _write(draw, [line for line in (name, size_text, price_text) if line],
           (margin, height - words + 24, width - margin, height - 24), WHITE)
    return jpeg(canvas)


def catalog_pdf(cards, title):
    """AS5 website: the cards (JPEG bytes) on A4 pages, four to a page, with a title; PDF bytes."""
    page_size, margin, gap, head = (1240, 1754), 60, 30, 110  # A4 at 150 dpi
    cell = ((page_size[0] - 2 * margin - gap) // 2, (page_size[1] - 2 * margin - head - gap) // 2)
    pages = []
    for start in range(0, max(len(cards), 1), 4):
        page = Image.new("RGB", page_size, WHITE)
        draw = ImageDraw.Draw(page)
        font, text = _fit_text(draw, title, page_size[0] - 2 * margin, 56)
        draw.text((margin, margin), text, font=font, fill=NAVY)
        for index, data in enumerate(cards[start:start + 4]):
            card = ImageOps.contain(open_photo(data), cell, Image.LANCZOS)
            left = margin + (index % 2) * (cell[0] + gap) + (cell[0] - card.width) // 2
            top = margin + head + (index // 2) * (cell[1] + gap) + (cell[1] - card.height) // 2
            page.paste(card, (left, top))
        pages.append(page)
    out = BytesIO()
    pages[0].save(out, "PDF", resolution=150, save_all=True, append_images=pages[1:])
    return out.getvalue()


def jpeg(picture):
    out = BytesIO()
    picture.save(out, "JPEG", quality=QUALITY, optimize=True)
    return out.getvalue()


def make_all(data, style, lines):
    """[(size name, JPEG bytes, use)] for every size, from the photo's bytes."""
    photo = open_photo(data)
    return [(name, jpeg(render(photo, size, style, lines)), use) for name, size, use in SIZES]
