"""Laporan pemakaian bahan (rencana F2, docs/business/pemakaian_bahan.md).

Owner approved F2 on 2026-12-10, "jangan terlalu berkembang dulu": one
command, one month, nothing stored.

- `pemakaian` is this month (WIB), `pemakaian 11-2026` another month.
  Owner and Admins only, like the other reports.
- Usage is what the sisa bahan counts (No 5) recorded: a material counted
  less than the system had. It lands on the day of the count, so a month
  holds what was counted in it. A count with more than the system had is
  listed apart ("lebih, mohon dicek"), not taken off the usage.

Read only. Uses the goods-receipt transactions (same role); one transaction
per request.
"""
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
import re

from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import _access
from core.app.goods_receipt_form import quantity_text
from core.app.purchase_report import MONTHS, WIB, _next_month, _pack

COMMAND = re.compile(r"pemakaian(?: bahan)?(?: (0?[1-9]|1[0-2])[-/]([0-9]{4}))?", re.IGNORECASE)
DECIDERS = {"owner", "admin"}
ONLY_DECIDERS = "Laporan pemakaian hanya untuk Owner dan Admin."
INVALID = "Tulis: pemakaian (bulan ini) atau pemakaian 11-2026 (bulan lain)."


def command_month(text, today):
    """(first day, first day of next month), 'invalid', or None for other text."""
    if type(text) is not str:
        return None
    plain = " ".join(text.split())
    if not plain.casefold().startswith("pemakaian"):
        return None
    match = COMMAND.fullmatch(plain)
    if match is None:
        return "invalid"
    month, year = (int(match.group(1)), int(match.group(2))) if match.group(1) else (today.month, today.year)
    if not 2000 <= year <= 2100:
        return "invalid"
    start = date(year, month, 1)
    return start, _next_month(start)


class MaterialUsage:
    def __init__(self, transactions, today=None):
        self._transactions = transactions
        self._today = today or (lambda: datetime.now(WIB).date())

    def handle(self, actor, text):
        """Replies for `pemakaian`; None for any other text."""
        month = command_month(text, self._today())
        if month is None:
            return None
        if not _private(actor):
            chat = getattr(actor, "chat_id", None)
            return [Reply(chat, DENIED)] if type(chat) is int else []
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None:
                return [Reply(actor.chat_id, DENIED)]
            if access[0] not in DECIDERS:
                return [Reply(actor.chat_id, ONLY_DECIDERS)]
            if month == "invalid":
                return [Reply(actor.chat_id, INVALID)]
            start, end = month
            rows = tx.usage_lines(start, end)
        return _pack(actor.chat_id, report(start, rows, self._today()))


def report(start, rows, today):
    """The report as text lines; rows: (count id, material, unit, quantity delta). Pure; no I/O."""
    title = f"📉 Pemakaian bahan {MONTHS[start.month - 1]} {start.year}"
    if start.year == today.year and start.month == today.month:
        title += f" (sampai {today:%d-%m-%Y})"
    if not rows:
        return [title, "Belum ada laporan sisa bahan bulan ini. Pemakaian tercatat dari laporan sisa bahan "
                       "(ketik: sisa bahan)."]
    used, more, counts = defaultdict(Decimal), defaultdict(Decimal), set()
    for count_id, name, unit, delta in rows:
        counts.add(count_id)
        if delta is None:  # a count that changed nothing
            continue
        (used if delta < 0 else more)[(name, unit)] += abs(Decimal(delta))
    body = [title, f"Dari {len(counts)} laporan sisa bahan."]
    if used:
        body.append("")
        body += [f"- {name}: {quantity_text(qty, unit)}"
                 for (name, unit), qty in sorted(used.items(), key=lambda p: (-p[1], p[0][0].casefold()))]
    else:
        body.append("Tidak ada bahan yang berkurang.")
    if more:
        body.append("\n⚠️ Lebih dari stok sistem (mohon dicek, tidak dihitung pemakaian):")
        body += [f"- {name}: {quantity_text(qty, unit)}"
                 for (name, unit), qty in sorted(more.items(), key=lambda p: p[0][0].casefold())]
    return body
