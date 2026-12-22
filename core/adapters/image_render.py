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

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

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


def _fit_text(draw, text, width, size, face=None):
    """The largest font no bigger than `size` that fits `width`, and the text cut when it never fits."""
    face = face or _font
    while size > 22:
        font = face(size)
        if draw.textlength(text, font=font) <= width:
            return font, text
        size -= 4
    font = face(22)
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


def _front_view(mask):
    """For a box photographed straight from the front: the body's bottom-left and bottom-right points (a lid that
    sticks out is skipped) and the box's top, from its mask."""
    width, height = mask.size
    pixels = mask.load()
    bottoms = {}
    tops = []
    for x in range(width):
        found = [y for y in range(0, height, 2) if pixels[x, y] >= 128]
        if found:
            bottoms[x] = max(found)
            tops.append(min(found))
    base = max(bottoms.values())
    body = [x for x, y in bottoms.items() if y >= base - height * 0.04]
    return (min(body), base), (max(body), base), min(tops)


def _measure(canvas, start, end, label, outward, colour, font, trim=(0, 0)):
    """A thin dimension line from start to end, shifted `outward` pixels (a direction), and its label beside it
    on the outer side, both in `colour` with a soft shadow so they read on the blue background. trim shortens the
    line at its start and end (pixels), so two lines meeting at the box's front corner stay apart (Owner
    2026-12-22: "ini gandeng")."""
    (x1, y1), (x2, y2) = start, end
    length = math.hypot(x2 - x1, y2 - y1) or 1
    ux, uy = (x2 - x1) / length, (y2 - y1) / length
    x1, y1 = x1 + ux * trim[0], y1 + uy * trim[0]
    x2, y2 = x2 - ux * trim[1], y2 - uy * trim[1]
    nx, ny = outward
    x1, y1, x2, y2 = x1 + nx, y1 + ny, x2 + nx, y2 + ny
    probe = ImageDraw.Draw(canvas)
    box = probe.textbbox((0, 0), label, font=font)
    text_w, text_h = box[2] - box[0], box[3] - box[1]
    if colour is None:
        colour = _readable(canvas, (min(x1, x2) - text_w, min(y1, y2) - text_h, max(x1, x2) + text_w,
                                    max(y1, y2) + text_h))
    side = math.hypot(nx, ny) or 1
    # Out from the line far enough that the label does not touch it, and always inside the picture.
    vx, vy = nx / side, ny / side
    normal = abs(-uy * vx + ux * vy) or 1
    away = (abs(-uy) * text_w / 2 + abs(ux) * text_h / 2) / normal + 18
    mx, my = (x1 + x2) / 2 + vx * away, (y1 + y2) / 2 + vy * away
    mx = min(max(mx, text_w / 2 + 16), canvas.width - text_w / 2 - 16)
    my = min(max(my, text_h / 2 + 16), canvas.height - text_h / 2 - 16)
    # Drawn four times larger and made smaller: smooth edges.
    scale = 4
    layer = Image.new("RGBA", (canvas.width * scale, canvas.height * scale), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    draw.line([value * scale for value in (x1, y1, x2, y2)], fill=colour, width=4 * scale)
    layer = layer.resize(canvas.size, Image.Resampling.LANCZOS)
    ImageDraw.Draw(layer).text((mx - text_w / 2 - box[0], my - text_h / 2 - box[1]), label, font=font, fill=colour)
    # A soft halo of the other colour keeps the line and the size readable on any part of the background.
    halo_colour = (255, 255, 255) if colour == NAVY else (10, 30, 70)
    shade = Image.new("RGBA", canvas.size, halo_colour + (0,))
    shade.putalpha(layer.getchannel("A").filter(ImageFilter.MaxFilter(5)).point(lambda value: value * 0.6))
    canvas.alpha_composite(shade.filter(ImageFilter.GaussianBlur(3)))
    canvas.alpha_composite(layer)


def _luminance(colour):
    def channel(value):
        value /= 255
        return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
    red, green, blue = colour[:3]
    return 0.2126 * channel(red) + 0.7152 * channel(green) + 0.0722 * channel(blue)


def contrast(first, second):
    """The WCAG contrast ratio of two colours (1 to 21; 3 is the least for large text)."""
    light, dark = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def _readable(canvas, area):
    """WHITE or NAVY, whichever stands out more from the background in area (left, top, right, bottom)."""
    left, top, right, bottom = [int(value) for value in area]
    left, top = max(left, 0), max(top, 0)
    right, bottom = min(max(right, left + 1), canvas.width), min(max(bottom, top + 1), canvas.height)
    patch = canvas.crop((left, top, right, bottom)).convert("RGB").resize((1, 1), Image.Resampling.BOX)
    background = patch.getpixel((0, 0))
    return WHITE if contrast(WHITE, background) >= contrast(NAVY, background) else NAVY


def catalog_check(cutout_data):
    """AS5 self check (Owner 2026-12-22: "mengoreksi gambar sendiri layak atau tidak"): short Indonesian warnings
    about the cut-out product photo, [] when it is fit to post."""
    try:
        cutout = Image.open(BytesIO(cutout_data))
        cutout.load()
    except (OSError, Image.DecompressionBombError):
        return ["Foto tidak terbaca."]
    warnings = []
    alpha = cutout.getchannel("A") if "A" in cutout.getbands() else Image.new("L", cutout.size, 255)
    box = alpha.point(lambda value: 255 if value >= 128 else 0).getbbox()
    if box is None:
        return ["Produk tidak ditemukan di foto."]
    width, height = box[2] - box[0], box[3] - box[1]
    if max(width, height) < 500:
        warnings.append("Foto produk kecil, hasilnya bisa buram. Kirim foto yang lebih dekat atau lebih besar.")
    solid = alpha.crop(box).point(lambda value: 255 if value >= 128 else 0)
    filled = sum(solid.histogram()[255:]) / float(width * height)
    if filled < 0.55:
        warnings.append("Potongan produk kurang rapi. Foto ulang dengan latar polos, seluruh kardus terlihat.")
    picture = cutout.convert("RGB").resize((64, 64))
    light = sum(_luminance(picture.getpixel((x, y))) for x in range(64) for y in range(64)) / (64 * 64)
    if light < 0.08:
        warnings.append("Foto terlalu gelap. Foto ulang di tempat yang lebih terang.")
    elif light > 0.85:
        warnings.append("Foto terlalu terang. Hindari cahaya langsung yang menyilaukan.")
    return warnings


def _sizes(first_line):
    """("29 cm", "15,5 cm", "9,5 cm") from "P 29 x L 15,5 x T 9,5 cm"; None for any other line."""
    found = re.fullmatch(r"P ([0-9,]+) x L ([0-9,]+) x T ([0-9,]+) cm", first_line or "")
    return tuple(f"{number} cm" for number in found.groups()) if found else None


DEEP = (24, 70, 140)  # the darker blue of the background's lower corner
LIGHT = (150, 197, 238)  # the lighter blue of the background


def _backdrop(size):
    """Light blue with a soft white glow where the product stands, and a darker blue band running diagonally
    across the lower left corner."""
    width, height = size
    small = Image.new("RGB", (72, int(72 * height / width)))
    centre_x, centre_y = 40, small.height * 0.5
    reach = math.hypot(72, small.height)
    pixels = []
    for y in range(small.height):
        for x in range(72):
            glow = max(0.0, 1 - math.hypot(x - centre_x, y - centre_y) / (reach * 0.42)) ** 1.5
            colour = [light + (255 - light) * glow * 0.85 for light in LIGHT]
            pixels.append(tuple(int(value) for value in colour))
    small.putdata(pixels)
    picture = small.resize(size, Image.Resampling.BICUBIC).convert("RGBA")
    # The diagonal band, drawn larger and made smaller for a smooth edge, darker toward the corner.
    scale = 4
    band = Image.new("L", (width * scale // 4, height * scale // 4), 0)
    ImageDraw.Draw(band).polygon([(0, band.height * 0.4), (band.width * 0.62, band.height), (0, band.height)],
                                 fill=255)
    band = band.resize(size, Image.Resampling.LANCZOS)
    deep = Image.new("RGBA", size, DEEP + (0,))
    deep.putalpha(band.point(lambda value: int(value * 0.92)))
    return Image.alpha_composite(picture, deep).convert("RGB")


def _ribbon(canvas, text):
    """A white ribbon in the top left corner with the text in dark blue."""
    width = canvas.width
    draw = ImageDraw.Draw(canvas)
    font, text = _fit_text(draw, text.upper(), int(width * 0.6), max(34, width // 22), _bold)
    box = draw.textbbox((0, 0), text, font=font)
    high = box[3] - box[1] + int(width * 0.06)
    long = box[2] - box[0] + int(width * 0.1)
    scale = 4
    shape = Image.new("RGBA", ((long + high) * scale, high * scale), (0, 0, 0, 0))
    ImageDraw.Draw(shape).polygon([(0, 0), ((long + high * 0.55) * scale, 0), (long * scale, high * scale),
                                   (0, high * scale)], fill=WHITE + (245,))
    shape = shape.resize((long + high, high), Image.Resampling.LANCZOS)
    shade = Image.new("RGBA", shape.size, (10, 30, 70, 0))
    shade.putalpha(shape.getchannel("A").point(lambda value: value * 0.35))
    top = int(width * 0.04)
    canvas.alpha_composite(shade.filter(ImageFilter.GaussianBlur(6)), (4, top + 6))
    canvas.alpha_composite(shape, (0, top))
    ImageDraw.Draw(canvas).text((int(width * 0.05) - box[0], top + (high - (box[3] - box[1])) // 2 - box[1]), text,
                                font=font, fill=NAVY)


def _badges(canvas, notes, bottom):
    """Round blue badges with a white ring in the bottom right corner, one per note, the text in white."""
    width = canvas.width
    radius = int(width * (0.075 if canvas.width == canvas.height else 0.09))
    scale = 4
    right = width - int(width * 0.05)
    font_size = max(24, width // 42)
    for index, note in enumerate(reversed(notes)):
        centre_x = right - radius - index * (radius * 2 + int(width * 0.025))
        centre_y = bottom - radius
        badge = Image.new("RGBA", (radius * 2 * scale, radius * 2 * scale), (0, 0, 0, 0))
        ImageDraw.Draw(badge).ellipse((0, 0, radius * 2 * scale - 1, radius * 2 * scale - 1), fill=WHITE + (255,))
        ring = int(radius * 0.09) * scale
        ImageDraw.Draw(badge).ellipse((ring, ring, radius * 2 * scale - ring, radius * 2 * scale - ring), fill=BLUE)
        badge = badge.resize((radius * 2, radius * 2), Image.Resampling.LANCZOS)
        shade = Image.new("RGBA", badge.size, (10, 30, 70, 0))
        shade.putalpha(badge.getchannel("A").point(lambda value: value * 0.4))
        canvas.alpha_composite(shade.filter(ImageFilter.GaussianBlur(5)), (centre_x - radius + 3, centre_y - radius + 5))
        canvas.alpha_composite(badge, (centre_x - radius, centre_y - radius))
        draw = ImageDraw.Draw(canvas)
        words = note.upper().split()
        rows, row = [], ""
        font = _bold(font_size)
        for word in words:
            trial = f"{row} {word}".strip()
            if row and draw.textlength(trial, font=font) > radius * 1.45:
                rows.append(row)
                row = word
            else:
                row = trial
        rows.append(row)
        rows = rows[:4]
        step = font_size + 4
        y = centre_y - step * len(rows) / 2
        for text in rows:
            text = text if draw.textlength(text, font=font) <= radius * 1.6 else text[:12]
            draw.text((centre_x - draw.textlength(text, font=font) / 2, y), text, font=font, fill=WHITE)
            y += step


def studio_light(cutout):
    """AS5 product photo correction (skill .claude/skills/foto-produk): the cut-out product (RGBA) brought to an
    even exposure and full tonal range, a soft key light from the top left with the far side a little darker,
    and crisp edges; the colours stay true (no tint)."""
    product = cutout.convert("RGBA")
    alpha = product.getchannel("A")
    picture = product.convert("RGB")
    solid = alpha.point(lambda value: 255 if value >= 128 else 0)
    # Full tonal range, measured on the product only (not its transparent surroundings).
    stretched = ImageOps.autocontrast(picture, cutoff=1, mask=solid if solid.getbbox() else None, preserve_tone=True)
    picture = Image.blend(picture, stretched, 0.5)  # half way: the colours stay as they are
    # Even exposure: the product's average brightness toward a well lit middle.
    grey = picture.convert("L")
    stat = sum(value * count for value, count in enumerate(grey.histogram(mask=solid))) / max(
        1, sum(grey.histogram(mask=solid)))
    if stat:
        picture = ImageEnhance.Brightness(picture).enhance(min(1.2, max(0.85, 140 / stat)))
    # Key light from the top left: brighter there, a little darker toward the bottom right.
    width, height = picture.size
    small = Image.new("L", (32, 32))
    small.putdata([int(128 + 40 * (1 - (x + y) / 62) ) for y in range(32) for x in range(32)])
    light = small.resize(picture.size, Image.Resampling.BICUBIC)
    lit = ImageChops.multiply(picture, Image.merge("RGB", (light, light, light)))
    lit = ImageEnhance.Brightness(lit).enhance(255 / 128 * 0.92)
    picture = Image.blend(picture, lit, 0.4)
    picture = ImageEnhance.Contrast(picture).enhance(1.06)
    picture = picture.filter(ImageFilter.UnsharpMask(radius=2, percent=70, threshold=3))
    picture = picture.convert("RGBA")
    picture.putalpha(alpha)
    return picture


def catalog_scene(cutout, size, lines):
    """AS5 social media (Owner 2026-12-22: "lebih menarik dan elegant terutama pencahayaan, dan kombinasikan
    dengan warna biru", then "mirip ini tapi ganti kombinasi biru" with a marketplace-style example): the product
    alone (cutout: RGBA) on a light blue background with a soft white glow and a darker blue diagonal band, a
    soft shadow under it, its length, width and height as thin white lines along its edges, the first note on a
    white ribbon in the top left corner and the other notes as round blue badges in the bottom right corner. No
    name, no price."""
    width, height = size
    lines = [str(line)[:MAX_LINE] for line in lines if str(line).strip()]
    sizes = _sizes(lines[0]) if lines else None
    notes = lines[1:] if sizes else lines
    canvas = _backdrop((width, height)).convert("RGBA")
    product = studio_light(cutout)
    square = width == height
    room = (int(width * (0.58 if square else 0.7)), int(height * (0.42 if square else 0.3)))
    product = ImageOps.contain(product, room, Image.Resampling.LANCZOS)
    left = (width - product.width) // 2 - (int(width * 0.04) if sizes else 0)
    top = int(height * (0.5 if square else 0.46)) - product.height // 2
    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse((left + product.width * 0.04, top + product.height * 0.88,
                                    left + product.width * 1.0, top + product.height * 1.06),
                                   fill=(10, 25, 60, 120))
    canvas = Image.alpha_composite(canvas, shadow.filter(ImageFilter.GaussianBlur(26)))
    mask = product.getchannel("A")
    (lx, ly), (fx, fy), (rx, ry), (tx, ty) = [(x + left, y + top) for x, y in _corners(mask)]
    (bx1, base), (bx2, _), roof = _front_view(mask)
    # From the front the whole bottom lies level; at an angle only the front corner is lowest.
    angled = bx2 - bx1 < product.width * 0.6 and min(fx - lx, rx - fx) > product.width * 0.18
    if not angled:
        # A faint reflection on the floor, fading out: the product stands on a glossy surface.
        reflection = ImageOps.flip(product.crop((0, base - product.height // 4, product.width, base + 1)))
        fade = Image.linear_gradient("L").resize(reflection.size).point(lambda value: max(0, 60 - value * 0.4))
        reflection.putalpha(ImageChops.multiply(fade, reflection.getchannel("A")))
        canvas.alpha_composite(reflection, (left, top + base + 1))
    canvas.paste(product, (left, top), product)
    if sizes:
        font = _bold(max(30, width // 28))
        gap = 34
        if angled:
            # an angle: two bottom edges meet at the front corner
            apart = max(22, width // 40)
            _measure(canvas, (lx, ly), (fx, fy), sizes[0], (0, gap), None, font, trim=(0, apart))
            _measure(canvas, (fx, fy), (rx, ry), sizes[1], (0, gap), None, font, trim=(apart, 0))
            _measure(canvas, (tx, ty), (rx, ry), sizes[2], (gap, 0), None, font)
        else:  # straight from the front: the length under it, the height beside it, the width as a slant
            bx1, bx2, base, roof = bx1 + left, bx2 + left, base + top, roof + top
            _measure(canvas, (bx1, base), (bx2, base), sizes[0], (0, gap), None, font)
            _measure(canvas, (rx, roof), (rx, base), sizes[2], (gap, 0), None, font)
            depth = min(product.height * 0.3, width * 0.07)
            start = (bx2 + gap, base + gap)
            _measure(canvas, start, (start[0] + depth, start[1] - depth), sizes[1], (gap, gap), None, font)
    if notes:
        _ribbon(canvas, notes[0])
        if notes[1:]:
            # Higher in the tall picture: Story and Reels put their buttons along the bottom.
            _badges(canvas, notes[1:3], height - int(width * 0.05) if square else int(height * 0.84))
    return canvas.convert("RGB")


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


def open_cutout(data):
    """The product photo as an RGBA picture: a cut-out PNG keeps its transparency, any other photo is used
    whole (when the background remover is not installed). ValueError for a bad file."""
    try:
        Image.MAX_IMAGE_PIXELS = MAX_PIXELS
        picture = Image.open(BytesIO(data))
        if picture.width * picture.height > MAX_PIXELS:  # refused before its pixels are read
            raise ValueError("too large")
        picture = ImageOps.exif_transpose(picture)
        picture.load()
    except (OSError, Image.DecompressionBombError) as error:
        raise ValueError("not a picture") from error
    picture = picture.convert("RGBA")
    box = picture.getchannel("A").getbbox()
    if box is None:
        raise ValueError("empty")
    return picture.crop(box)


def catalog_web(cutout_data, name, size_text, price_text):
    """Katalog AS5 for the website, automatically for every product (Owner 2026-12-22: "otomatis terkoneksi
    dengan produk saya dengan contoh tadi"): the blue picture with the size lines (1080 square) and under it a
    white band with the name, the size and the price; JPEG 1080x1350."""
    cutout = open_cutout(cutout_data)
    size_text = str(size_text or "")
    scene = catalog_scene(cutout, (1080, 1080), [size_text] if _sizes(size_text) else [])
    picture = Image.new("RGB", (1080, 1350), WHITE)
    picture.paste(scene, (0, 0))
    draw = ImageDraw.Draw(picture)
    font, name = _fit_text(draw, str(name or "")[:MAX_LINE * 2], 1000, 54, _bold)
    draw.text(((1080 - draw.textlength(name, font=font)) / 2, 1102), name, font=font, fill=NAVY)
    small, size_text = _fit_text(draw, size_text, 1000, 38)
    draw.text(((1080 - draw.textlength(size_text, font=small)) / 2, 1176), size_text, font=small, fill=NAVY)
    if price_text:
        price_font = _bold(44)
        box = draw.textbbox((0, 0), price_text, font=price_font)
        pill_w, pill_h = box[2] - box[0] + 80, box[3] - box[1] + 34
        left = (1080 - pill_w) // 2
        draw.rounded_rectangle((left, 1236, left + pill_w, 1236 + pill_h), radius=pill_h // 2, fill=BLUE)
        draw.text((left + 40 - box[0], 1236 + 17 - box[1]), price_text, font=price_font, fill=WHITE)
    draw.rectangle((0, 1340, 1080, 1350), fill=NAVY)
    return jpeg(picture)


def catalog_social(cutout_data, size_text, notes=()):
    """[(size name, JPEG bytes, use)] of the blue social media picture for a product: its sizes and the notes,
    never a name or a price."""
    cutout = open_cutout(cutout_data)
    lines = ([str(size_text)] if size_text else []) + [str(note) for note in notes]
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
