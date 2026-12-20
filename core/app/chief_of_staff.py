"""Chief of Staff (rencana CS1): the map of AIOS parts and how far it is towards the Owner's 90% mark.

One source: the table in docs/business/peta_aios.md, read each time like the Owner directives. No database, no
money, no AI: the Owner decides the rows through a PR; this only counts and groups them."""

import re
from collections import namedtuple
from pathlib import Path

PATH = Path(__file__).resolve().parents[2] / "docs" / "business" / "peta_aios.md"
STATUSES = ("selesai", "berjalan", "berikutnya", "menunggu", "ditunda", "belum", "nanti")
LATER = "nanti"  # only when needed, or after v1 is 100% (Owner 2026-12-20): shown, not counted
ROW = re.compile(r"^\|\s*([A-Z]\d+)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|\s*(" + "|".join(STATUSES) + r")\s*\|\s*$")
TARGET = 90
MAX_TEXT = 200

Part = namedtuple("Part", "code area work status")
Map = namedtuple("Map", "parts percent done total")


def parse(text):
    """The parts in the document's table, in order; rows that do not fit are skipped."""
    found = []
    for line in (text or "").splitlines():
        row = ROW.match(line.strip())
        if row:
            found.append(Part(row.group(1), row.group(2)[:MAX_TEXT], row.group(3)[:MAX_TEXT], row.group(4)))
    return tuple(found)


def summary(parts):
    """The map with its percent done (rounded down, so 89.9 is not reported as 90); `nanti` parts do not count."""
    done = sum(1 for part in parts if part.status == "selesai")
    total = sum(1 for part in parts if part.status != LATER)
    return Map(tuple(parts), done * 100 // total if total else 0, done, total)


def load(path=PATH):
    """The map, read from the document each time (always as deployed); None when it cannot be read or is empty."""
    try:
        parts = parse(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError) as error:
        print(f"AIOS map unavailable ({type(error).__name__})", flush=True)
        return None
    return summary(parts) if parts else None


def with_status(found, status):
    return tuple(part for part in found.parts if part.status == status)


def reached(found):
    """Whether the Owner's mark is reached: then the postponed work may start."""
    return found.percent >= TARGET


def headline(found):
    """One line for the Ringkasan."""
    following = with_status(found, "berjalan") + with_status(found, "berikutnya")
    line = f"AIOS {found.percent}% selesai (target {TARGET}%)"
    return line + (f" · sekarang: {following[0].work}" if following else "")
