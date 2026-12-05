"""Supplier names: telling likely-same spellings apart (rencana no 4).

Pure helpers shared by goods receipt and the supplier list. Nothing here
merges anything: similar names are only offered as buttons for the Owner or
an Admin to choose (Owner decision 2026-12-05).
"""
from difflib import SequenceMatcher
import json
import re

# Company-form words that do not tell two suppliers apart.
_FORMS = {"pt", "cv", "ud", "pd", "tb", "fa", "toko", "tbk", "persero"}
_WORD = re.compile(r"[0-9a-z]+")
SIMILAR_LIMIT = 2
SIMILAR_RATIO = 0.8


def core_name(name):
    """'PT. Maju-Jaya ' -> 'majujaya': lower case, no punctuation or company form."""
    words = _WORD.findall(str(name).casefold())
    kept = [word for word in words if word not in _FORMS]
    return "".join(kept or words)


def similar(name, suppliers, limit=SIMILAR_LIMIT):
    """Up to `limit` (supplier_id, name) from `suppliers` that look like `name`."""
    wanted = core_name(name)
    if not wanted:
        return []
    scored = []
    for supplier_id, other in suppliers:
        candidate = core_name(other)
        if not candidate:
            continue
        if candidate == wanted:
            score = 2.0
        else:
            score = SequenceMatcher(None, wanted, candidate).ratio()
            contained = min(len(candidate), len(wanted)) >= 4 and (candidate in wanted or wanted in candidate)
            if not contained and score < SIMILAR_RATIO:
                continue
            if contained:
                # The longer the shared part, the likelier the same supplier.
                score = max(score, min(len(candidate), len(wanted)) / max(len(candidate), len(wanted)))
        scored.append((-score, str(other).casefold(), supplier_id, other))
    scored.sort()
    return [(supplier_id, other) for _, _, supplier_id, other in scored[:limit]]


def question_buttons(name_id, candidates):
    """Buttons for a spelling that is not on the list yet."""
    buttons = [("➕ Supplier baru", f"sp:baru:{name_id}")]
    for supplier_id, other in candidates:
        label = other if len(other) <= 24 else other[:23] + "…"
        buttons.append(("= " + label, f"sp:sama:{name_id}:{supplier_id}"))
    return tuple(buttons)


def question_text(name, by=None):
    """Asked of the Owner / Admin; `by` names the Karyawan who wrote it."""
    text = "Supplier " + json.dumps(name, ensure_ascii=False) + " belum ada di daftar supplier."
    if by is not None:
        text += f"\nDitulis oleh {by}; barang masuknya sudah tersimpan."
    return text + "\nPilih: tambahkan sebagai supplier baru, atau sama dengan supplier yang sudah ada."
