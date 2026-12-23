"""CR5: the business's own way of speaking (greeting, slogan, fixed hashtags, words to avoid), set once by the Owner
on the 🧭 Arahan Owner page and read by every content writer (KT1 drafts, CR1 campaigns).

One small file under /opt/aios/data (no migration); read each time, so a change reaches the next draft at once.
It shapes wording only: the code that cuts prices, phones, accounts and product names from drafts still runs."""

import json
import re
from pathlib import Path

PATH = Path("/opt/aios/data/settings/gaya_bahasa.json")
FIELDS = (("sapaan", "Sapaan untuk pembeli", "mis. Kak", 30),
          ("slogan", "Slogan usaha", "boleh kosong", 120),
          ("ciri", "Ciri gaya tulisan", "mis. ramah, singkat, tanpa kata kasar", 200),
          ("tagar", "Tagar tetap", "mis. #kardusmurah #kemasanaman", 160),
          ("hindari", "Kata yang tidak dipakai", "mis. termurah, gratis ongkir", 200))
LIMITS = {key: limit for key, _, _, limit in FIELDS}
# Never in the style: a long number (phone, account), a link, a price.
FORBIDDEN = re.compile(r"\d[\d .-]{5,}\d|https?://|www\.|\brp\.?\s*\d|\d+\s*(rb|ribu|jt|juta)\b", re.IGNORECASE)
REFUSED = ("Tidak disimpan: {label} memuat nomor panjang, tautan, atau harga. Gaya bahasa tidak boleh memuat "
           "nomor telepon, rekening, tautan, atau harga.")
LEAD = "GAYA BAHASA USAHA (dari Owner, ikuti):\n"


def _clean(text, limit):
    return " ".join(str(text or "").split())[:limit]


def _tags(text, limit):
    words = [word if word.startswith("#") else "#" + word for word in re.split(r"[\s,]+", str(text or "")) if word]
    return " ".join(dict.fromkeys(word for word in words if re.fullmatch(r"#\w+", word)))[:limit]


def load(path=None):
    """The saved style ({} when none or unreadable)."""
    try:
        found = json.loads(Path(path or PATH).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError):
        return {}
    if not isinstance(found, dict):
        return {}
    return {key: _clean(found.get(key), LIMITS[key]) for key in LIMITS if _clean(found.get(key), LIMITS[key])}


def check(values):
    """(style, refusal): the cleaned style, or None with the reason it cannot be saved."""
    style = {}
    for key, label, _, limit in FIELDS:
        text = _tags(values.get(key), limit) if key == "tagar" else _clean(values.get(key), limit)
        if FORBIDDEN.search(text):
            return None, REFUSED.format(label=label.lower())
        if text:
            style[key] = text
    return style, None


def save(values, path=None):
    """Saves the style; returns None, or the reason it was refused. Empty fields clear it."""
    style, refusal = check(values)
    if refusal:
        return refusal
    target = Path(path or PATH)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(style, ensure_ascii=False, indent=1), encoding="utf-8")
    temporary.replace(target)
    return None


def block(path=None):
    """The text put before a content writer's AI instructions; "" when the Owner set nothing."""
    style = load(path)
    lines = []
    if style.get("sapaan"):
        lines.append(f"- Sapa pembeli dengan \"{style['sapaan']}\".")
    if style.get("slogan"):
        lines.append(f"- Bila cocok, tutup dengan slogan usaha: \"{style['slogan']}\".")
    if style.get("ciri"):
        lines.append(f"- Ciri tulisan: {style['ciri']}.")
    if style.get("tagar"):
        lines.append(f"- Selalu sertakan tagar ini: {style['tagar']}.")
    if style.get("hindari"):
        lines.append(f"- Jangan memakai kata: {style['hindari']}.")
    return LEAD + "\n".join(lines) + "\n\n" if lines else ""


def with_tags(tags, path=None):
    """The draft's hashtags with the Owner's fixed ones first (no repeats), so they are there even when the AI
    forgot them."""
    fixed = load(path).get("tagar", "").split()
    found = [tag for tag in str(tags or "").split() if tag]
    return " ".join(dict.fromkeys(fixed + found))
