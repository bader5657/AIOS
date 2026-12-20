"""Owner directives (Ingatan M4): the Owner's standing rules, read by every agent that asks an AI.

One source: the table in docs/business/arahan_owner.md. The directives shape how an answer is written; they
never change data and grant nothing (who may do what stays in code)."""

import re
from collections import namedtuple
from pathlib import Path

PATH = Path(__file__).resolve().parents[2] / "docs" / "business" / "arahan_owner.md"
ROW = re.compile(r"^\|\s*(A\d+)\s*\|\s*(.+?)\s*\|\s*([a-z][a-z, ]*?)\s*\|\s*$")
EVERYONE = "semua"
LEAD = "ARAHAN OWNER (wajib diikuti):\n"
MAX_TEXT = 300

Directive = namedtuple("Directive", "code text agents")


def parse(text):
    """The directives in the document's table, in order; rows that do not fit are skipped."""
    found = []
    for line in (text or "").splitlines():
        row = ROW.match(line.strip())
        if row:
            agents = frozenset(part.strip() for part in row.group(3).split(",") if part.strip())
            found.append(Directive(row.group(1), row.group(2)[:MAX_TEXT], agents))
    return tuple(found)


def load(path=PATH):
    """The directives, read from the document each time (always as deployed); () when it cannot be read."""
    try:
        return parse(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError) as error:
        print(f"Owner directives unavailable ({type(error).__name__})", flush=True)
        return ()


def for_agent(agent, directives):
    """The directives one agent follows: those for everyone and those for it."""
    return tuple(item for item in directives if EVERYONE in item.agents or agent in item.agents)


def block(agent, path=PATH):
    """The text put before an agent's AI instructions; "" when there is nothing to add."""
    chosen = for_agent(agent, load(path))
    if not chosen:
        return ""
    return LEAD + "".join(f"- {item.text}\n" for item in chosen) + "\n"
