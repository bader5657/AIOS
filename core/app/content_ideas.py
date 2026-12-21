"""Pembuat Konten KT2: ide konten mingguan (docs/business/pembuat_konten.md).

Every Monday the morning recap adds up to five posting ideas for the week, chosen by code from the
products: the best sellers of the last 30 days (sell again), the products with the most stock ready
(push them), and the products never turned into a draft. A product drafted in the last 7 days, or with
a draft marked used (KT3) in the last 14 days, is left out so posts do not repeat. Only ideas: the draft is made in 📣 Konten (KT1). No AI, no numbers in the
message. Standard library only: the recap script imports it.
"""
MAX_IDEAS = 5
CHANNELS = ("instagram", "tiktok", "facebook", "youtube")
SOLD = "paling laris 30 hari terakhir: ajak pembeli pesan lagi"
STOCK = "stoknya banyak dan siap kirim: perlu didorong"
NEVER = "belum pernah dibuat konten"
READY = "siap kirim: kenalkan lagi"


def ideas(products, limit=MAX_IDEAS):
    """[(name, reason, channel)] from dicts of name, stock, sold, drafted_week and used_recently (bools),
    drafts (count). Pure."""
    fresh = [row for row in products if not row.get("drafted_week") and not row.get("used_recently")]
    chosen, names = [], set()

    def take(rows, reason, most):
        for row in rows[:most]:
            if len(chosen) < limit and row["name"] not in names:
                names.add(row["name"])
                chosen.append((row["name"], reason))

    take(sorted((row for row in fresh if (row.get("sold") or 0) > 0), key=lambda row: -row["sold"]), SOLD, 2)
    take(sorted((row for row in fresh if (row.get("stock") or 0) > 0 and row["name"] not in names),
                key=lambda row: -row["stock"]), STOCK, 2)
    take([row for row in fresh if not row.get("drafts") and row["name"] not in names], NEVER, limit)
    take([row for row in fresh if (row.get("stock") or 0) > 0 and row["name"] not in names], READY, limit)
    return [(name, reason, CHANNELS[number % len(CHANNELS)]) for number, (name, reason) in enumerate(chosen)]


def weekly_text(found):
    """The Monday message; None when there is no idea. Pure."""
    if not found:
        return None
    lines = ["📣 Ide konten minggu ini (hanya ide; drafnya dibuat di 🏷️ Produk → 📣 Konten):"]
    for number, (name, reason, channel) in enumerate(found, 1):
        lines.append(f"{number}. {name}: {reason}. Ketik: buat konten {name} untuk {channel}")
    return "\n".join(lines)
