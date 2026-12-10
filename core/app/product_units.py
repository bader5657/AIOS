"""Satuan barang jadi: lembar (pcs), kodi dan ikat/coli (rencana No 10b-2,
docs/business/satuan_barang.md).

Owner decisions 2026-12-10:
- Finished stock is counted in pieces (lembar). A kodi is always 20 pieces.
- An ikat is the same as a coli; what it holds is not fixed (20, 40, 50,
  100 lembar...). A product may say what its ikat usually holds (`Isi ikat:
  50`), and a line may say it for this time (`16 coli isi 40`).
- Banyaknya is written in lembar, box or kodi (2026-12-10, from the
  nota); lembar and box are one piece each.
- A price goes with the unit it is written with: `40 kodi; 30.000` is
  Rp30.000 a kodi. A product's sale or buy price may be per kodi or per
  ikat (`Harga jual: 30.000 per kodi`).
"""
from decimal import ROUND_HALF_UP, Decimal
import re

from core.app.goods_receipt_form import rupiah

KODI = 20
MAX_PIECES = 10_000_000
MAX_BUNDLE = 100_000
UNITS = {"pcs": "pcs", "lbr": "lembar", "lembar": "lembar", "lb": "lembar", "box": "box", "bx": "box",
         "dus": "box", "doos": "box", "kodi": "kodi", "kd": "kodi",
         "ikat": "ikat", "ikt": "ikat", "coli": "ikat", "colly": "ikat", "koli": "ikat", "colli": "ikat"}
NAMES = {"pcs": "pcs", "lembar": "lembar", "box": "box", "kodi": "kodi", "ikat": "ikat"}
SINGLE = {"pcs", "lembar", "box"}  # one piece each: the unit only names it
_AMOUNT = re.compile(r"(?P<number>[0-9][0-9.,]*)\s*(?P<unit>[a-z]+)?(?:\s+isi\s+(?P<size>[0-9][0-9.]*)"
                     r"(?:\s*(?:pcs|lbr|lembar))?)?", re.IGNORECASE)


class UnitError(ValueError):
    """An amount that cannot be read; the message says what to write."""


def _number(raw):
    """A count: dots group thousands, a comma is a decimal point."""
    text = raw.strip()
    if "," in text:
        if not re.fullmatch(r"(?:[0-9]{1,3}(?:\.[0-9]{3})+|[0-9]+),[0-9]{1,3}", text):
            raise UnitError(raw)
        return Decimal(text.replace(".", "").replace(",", "."))
    if re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{3})+", text):
        return Decimal(text.replace(".", ""))
    if not re.fullmatch(r"[0-9]+", text):
        raise UnitError(raw)
    return Decimal(text)


def unit_size(unit, bundle):
    """Pieces in one `unit`; None for an ikat of a product without its isi."""
    if unit == "kodi":
        return KODI
    if unit == "ikat":
        return bundle
    return 1


def parse_amount(raw, bundle=None, what="produk ini", zero=False):
    """(pieces, unit, size, units) of `800`, `800 lbr`, `40 kodi`, `16 ikat`, `16 coli isi 50`.

    bundle: the product's usual pieces in an ikat, or None. Pieces are whole;
    zero only when `zero` (a count).
    """
    text = " ".join(str(raw).split())
    match = _AMOUNT.fullmatch(text)
    hint = f"jumlah \"{text}\" untuk {what}: tulis mis. 800, 40 kodi, atau 16 ikat isi 50"
    if match is None:
        raise UnitError(hint)
    unit = UNITS.get((match["unit"] or "pcs").casefold())
    if unit is None:
        raise UnitError(hint)
    if match["size"] is not None:
        if unit != "ikat":
            raise UnitError(f"\"isi\" hanya untuk ikat/coli: {text}")
        size = int(_number(match["size"]))
        if not 1 <= size <= MAX_BUNDLE:
            raise UnitError(f"isi ikat \"{match['size']}\" tidak masuk akal")
    else:
        size = unit_size(unit, bundle)
        if size is None:
            raise UnitError(f"isi ikat {what} belum dicatat; tulis mis. \"{match['number']} ikat isi 50\", "
                            "atau isi \"Isi ikat: 50\" di form produk")
    try:
        units = _number(match["number"])
    except UnitError:
        raise UnitError(hint) from None
    pieces = units * size
    if units < 0 or (units == 0 and not zero) or pieces != pieces.to_integral_value() or pieces > MAX_PIECES:
        raise UnitError(f"jumlah \"{text}\" untuk {what}: harus jumlah pcs bulat (lembar), lebih dari 0, paling banyak 10 juta")
    return int(pieces), unit, size, (units.to_integral_value() if units == units.to_integral_value()
                                     else units.normalize())


def count_text(number):
    return f"{number:,}".replace(",", ".")


def units_text(units, unit, size):
    """`40 kodi`, `16 ikat isi 50`, `800 pcs`."""
    shown = f"{units:,f}".replace(",", "_").replace(".", ",").replace("_", ".")
    if "," in shown:
        shown = shown.rstrip("0").rstrip(",")
    if unit == "ikat":
        return f"{shown} ikat isi {size}"
    return f"{shown} {NAMES[unit]}"


def pieces_text(pieces, bundle=None, kodi=False):
    """`800 pcs (40 kodi · 16 ikat)`: kodi (when asked) and ikat of `bundle` when they come out whole."""
    text = f"{count_text(pieces)} pcs"
    extra = []
    if kodi and pieces and pieces % KODI == 0:
        extra.append(f"{count_text(pieces // KODI)} kodi")
    if pieces and bundle and bundle > 1 and pieces % bundle == 0:
        extra.append(f"{count_text(pieces // bundle)} ikat")
    return text + (f" ({' · '.join(extra)})" if extra else "")


def per_piece(price, unit, bundle):
    """A price per piece (Decimal) from a price per `unit`; None when the ikat has no isi."""
    if price is None:
        return None
    size = unit_size(unit or "pcs", bundle)
    if size is None:
        return None
    return Decimal(price) / size


def rounded(value):
    return Decimal(value).quantize(Decimal("1"), rounding=ROUND_HALF_UP)


_PER = re.compile(r"(?P<price>.+?)\s*(?:/|per)\s*(?P<unit>[a-z]+)", re.IGNORECASE)


def split_price_unit(raw):
    """(price text, unit) from `30.000 per kodi`, `75.000/ikat` or `2.500`."""
    text = " ".join(str(raw).split())
    match = _PER.fullmatch(text)
    if match is None:
        return text, "pcs"
    unit = UNITS.get(match["unit"].casefold())
    if unit is None:
        raise UnitError(f"satuan \"{match['unit']}\": tulis per pcs, per kodi atau per ikat")
    return match["price"], unit


def price_text(price, unit):
    return f"{rupiah(price)} per {NAMES[unit or 'pcs']}"
