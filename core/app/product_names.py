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
# A generated form leaves room in one Telegram message (4096) for the amounts written into it.
FORM_BUDGET = 3000


def _key(text):
    return " ".join(str(text).split()).casefold()


def _unmarked(written):
    text = " ".join(str(written).split())
    while text[:1] in ("-", "•", "*") and text[1:2] in (" ", ""):
        text = text[1:].strip()
    return text


def candidates(written):
    """`- A · B · 20x20 cm` read as `A · B · 20x20 cm`, then `A · B`, then `A`: the whole text first, so a
    registered name that itself holds a "·" is never cut short."""
    text = _unmarked(written)
    found = [text]
    while SEPARATOR in text:
        text = text.rsplit(SEPARATOR, 1)[0].strip()
        found.append(text)
    return [text for text in found if text]


def clean(written):
    """The bare name of `- Produk Uji A · 20x20 cm · 1 bahan`: `Produk Uji A`."""
    return candidates(written)[-1] if candidates(written) else ""


def same(written, name):
    """Whether `written` names the product `name` (copied list marks, size and case ignored)."""
    return any(_key(text) == _key(name) for text in candidates(written))


def find(written, rows, index=1):
    """The row whose name (row[index]) `written` names, else None: the longest reading that is registered."""
    names = {}
    for row in rows:
        names.setdefault(_key(row[index]), row)
    return next((names[_key(text)] for text in candidates(written) if _key(text) in names), None)


def fit(names, budget=FORM_BUDGET):
    """(the names that fit in one form message, how many are left out)."""
    shown, size = [], 0
    for name in names:
        size += len(name) + 2
        if size > budget:
            break
        shown.append(name)
    return shown, len(names) - len(shown)


def left_out(count):
    """The note for the cara when a form could not hold every product."""
    return (f"\nForm memuat sebagian produk; {count} produk lain tidak muat. Tulis sendiri namanya "
            "seperti di daftar produk, di baris baru.") if count else ""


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
