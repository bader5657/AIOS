"""One source of product names: the product list (Owner 2026-12-17).

Forms are built from the registered products, and a name read back from a
form is matched against the same list:
- a leading "- " (copied from a list) is ignored;
- anything after " · " (the size, "1 bahan", "beli jadi") is ignored;
- case and spacing do not matter.
When a name is not found, the two or three closest registered names are
offered.
"""
import difflib

SEPARATOR = "·"
SUGGESTIONS = 3


def _key(text):
    return " ".join(str(text).split()).casefold()


def clean(written):
    """The bare name of `- Produk Uji A · 20x20 cm · 1 bahan`: `Produk Uji A`."""
    text = " ".join(str(written).split())
    while text[:1] in ("-", "•", "*") and text[1:2] in (" ", ""):
        text = text[1:].strip()
    return text.split(SEPARATOR, 1)[0].strip()


def same(written, name):
    """Whether `written` names the product `name` (copied list marks, size and case ignored)."""
    return _key(clean(written)) == _key(name)


def find(written, rows, index=1):
    """The row whose name (row[index]) `written` names, else None."""
    key = _key(clean(written))
    return next((row for row in rows if _key(row[index]) == key), None)


def similar(written, names, limit=SUGGESTIONS):
    """Up to `limit` registered names closest to `written`: names holding every written word first,
    then the closest spelling."""
    key = _key(clean(written))
    if not key:
        return []
    unique = list(dict.fromkeys(names))
    words = key.split()
    holding = [name for name in unique if all(word in _key(name).split() for word in words)]
    holding += [name for name in unique if name not in holding and key in _key(name)]
    holding.sort(key=lambda name: (len(name), _key(name)))
    keyed = {_key(name): name for name in unique}
    close = [keyed[k] for k in difflib.get_close_matches(key, list(keyed), n=limit, cutoff=0.5)]
    found = list(dict.fromkeys(holding + close))
    return found[:limit]


def not_found(written, names, what="produk", hint="ketik produk untuk melihat daftar"):
    """`produk "Batik" tidak ada. Yang mirip: Inner EF Batik, Inner EF Batik White`."""
    shown = clean(written)
    close = similar(written, names)
    if close:
        return f"{what} \"{shown}\" tidak ada. Yang mirip: " + ", ".join(close)
    return f"{what} \"{shown}\" tidak ada; {hint}"


def is_purchase(buy_price, material_count):
    """A product bought ready-made: a buy price and no materials (as `produk` shows it: "beli jadi")."""
    return buy_price is not None and not material_count
