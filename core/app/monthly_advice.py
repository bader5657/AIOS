"""Saran bulanan (rencana K5b, docs/business/keuangan.md "K5").

Owner 2026-12-20: "sekalian buat juga melaporkan saran setiap bulan, ingat hanya saran". From the first day
of a month, 08:30 WIB, the bot makes the advice for the month just ended, once:
- the numbers are computed by AIOS code (finance_advice.facts, the same as the Penasihat keuangan);
- only the local AI on this server reads them and writes 3 to 5 short suggestions;
- the report says it is only advice; nothing is changed;
- it is kept (migration 0038), sent to the Owner on Telegram, and shown again on the web (📈 Saran bulanan).
When the local AI cannot answer, it is tried again; after MAX_TRIES the report holds the numbers only.

Commands, Owner only: `saran bulanan` (the newest report and the months kept) and `buat saran bulanan` (make
the report of last month now, when it is not there yet).
"""
from datetime import datetime, time, timedelta, timezone
import threading

from core.app import finance_advice, insight
from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import _access, operator_reference
from core.app.specialist_router import advice_instructions, hide_private

WIB = timezone(timedelta(hours=7))
START = time(8, 30)  # WIB, after the morning recap
MAX_TRIES = 3
MAX_ITEMS = 5
MAX_ITEM = 400
MAX_REPORT = 8000
AUTOMATIC = "aios:saran-bulanan"
SHOW = ("saran bulanan", "saran bulan lalu", "laporan saran")
MAKE = ("buat saran bulanan",)
ONLY_OWNER = "Hanya Owner yang bisa melihat saran bulanan."
NOT_READY = "Saran bulanan belum dipasang di server (migrasi 0038)."
NONE_YET = ("Belum ada saran bulanan. Dibuat otomatis tiap tanggal 1 pukul 08.30 untuk bulan sebelumnya, lalu "
            "dikirim ke Owner. Ketik buat saran bulanan untuk membuatnya sekarang.")
LEAD = ("Hanya saran dari AI di server ini, dirangkai dari catatan AIOS. Tidak ada data yang diubah; keputusan "
        "tetap di tangan Owner.")
NO_AI = ("Saran AI belum bisa dibuat bulan ini, jadi isinya angka saja. Untuk diskusi, tanya Penasihat lewat "
         "💬 Ketik, mis. \"bagaimana keuangan bulan lalu?\"")
FACTS_LEAD = "📊 Angka dari catatan:"
SCHEMA = {"type": "object", "properties": {"saran": {"type": "array", "items": {"type": "string"}}},
          "required": ["saran"]}
INSTRUCTIONS = (
    "Kamu penasihat keuangan untuk pemilik usaha kecil (pabrik dan toko kardus) di Indonesia. Di bawah ini DATA "
    "keuangan dan pola pembelian usaha ini sampai bulan {month} yang baru selesai, dihitung oleh program dari "
    "catatan. Tulis 3 sampai 5 saran untuk bulan depan, masing-masing 1 atau 2 kalimat, bahasa Indonesia sederhana, praktis, dan "
    "jujur bila ada risiko (mis. laba turun, biaya naik, saldo tidak cukup untuk angsuran, piutang lewat jatuh "
    "tempo, catatan belum dikategorikan). Ini hanya SARAN: jangan menulis seolah keputusan sudah diambil dan "
    "jangan menjanjikan hasil. Pakai hanya DATA di bawah; jangan mengarang angka, nama, atau data lain. Hanya "
    "urusan usaha. Jawab hanya JSON: {{\"saran\": [\"...\", \"...\"]}}\n\nDATA:\n")


def _key(text):
    return " ".join(str(text or "").split()).casefold().rstrip("?.!")


def command_kind(text):
    key = _key(text)
    if key in MAKE:
        return "make"
    if key in SHOW:
        return "show"
    return None


class MonthlyAdvice:
    def __init__(self, transactions, model=None, now=None):
        self._transactions = transactions
        self._model = model
        self._now = now or (lambda: datetime.now(WIB))
        self._lock = threading.Lock()
        self._tries = {}

    # ---- The monthly job ----

    def due_month(self):
        """The first day of the month whose report is due now, or None before 08:30 WIB on the first day."""
        now = self._now()
        if now.day == 1 and now.time() < START:
            return None
        return finance_advice.month_start(now.date(), 1)

    def prepare(self):
        """Make the report that is due, once; returns its month when one was added, else None."""
        month = self.due_month()
        if month is None:
            return None
        with self._lock:
            with self._transactions() as tx:
                if not tx.finance_ready() or not tx.advice_ready():
                    return None
                if any(row["month"] == month for row in tx.advice_reports(1)):
                    return None
            report, with_ai = self._report(month)
            if report is None:
                return None  # the local AI did not answer: tried again at the next round
            with self._transactions() as tx:
                return month if tx.add_advice_report(month, report, with_ai, AUTOMATIC) else None

    def unsent(self):
        """(owner chat, [(month, report)]) of the saved reports not sent yet, oldest first."""
        with self._transactions() as tx:
            if not tx.finance_ready() or not tx.advice_ready():
                return None, []
            owner = tx.owner()
            rows = [row for row in tx.advice_reports(3) if row["sent_at"] is None]
        if owner is None or owner[1] is not True:
            return None, []
        return owner[0], [(row["month"], row["report"]) for row in reversed(rows)]

    def mark_sent(self, month):
        with self._transactions() as tx:
            tx.mark_advice_sent(month)

    def _report(self, month):
        """(text, with_ai) of the report of `month`; (None, False) to try again later."""
        with self._transactions() as tx:
            facts = finance_advice.facts(tx, self._now().date(), month)
            if facts:
                # L1-e (Owner 2026-12-22): the patterns of 🔎 Analisa usaha, for the local AI only.
                try:
                    facts = facts + insight.facts(tx, self._now().date())
                except Exception:
                    pass  # the advice keeps the money facts
        name = finance_advice.month_name(month)
        advice = self._advice(name, facts)
        tries = self._tries.get(month, 0) + 1
        if advice is None and tries < MAX_TRIES and self._asks():
            self._tries[month] = tries
            return None, False
        self._tries.pop(month, None)
        lines = [f"📈 Saran bulanan: {name}", LEAD if advice else NO_AI, ""]
        if advice:
            lines += [f"{number}. {item}" for number, item in enumerate(advice, 1)] + [""]
        lines += [FACTS_LEAD] + [hide_private(line) for line in facts]
        text = "\n".join(lines)
        return (text if len(text) <= MAX_REPORT else text[:MAX_REPORT - 1] + "…"), advice is not None

    def _asks(self):
        return self._model is not None and hasattr(self._model, "answer_local")

    def _advice(self, name, facts):
        """The local AI's suggestions, cleaned; None when it gave none."""
        if not facts or not self._asks():
            return None
        try:
            answer = self._model.answer_local(advice_instructions(INSTRUCTIONS.format(month=name) + "\n".join(facts)),
                                              f"Buat saran bulanan untuk {name}.", SCHEMA)
        except Exception as error:
            print(f"Monthly advice: local AI failed ({type(error).__name__})", flush=True)
            return None
        if isinstance(answer, str):
            import json
            try:
                answer = json.loads(answer)
            except ValueError:
                return None
        items = answer.get("saran") if isinstance(answer, dict) else None
        if not isinstance(items, list):
            return None
        kept = []
        for item in items:
            if type(item) is str and item.strip():
                text = hide_private(" ".join(item.split()))
                kept.append(text if len(text) <= MAX_ITEM else text[:MAX_ITEM - 1] + "…")
        return kept[:MAX_ITEMS] or None

    # ---- Commands ----

    def handle(self, actor, text):
        kind = command_kind(text)
        if kind is None:
            return []
        if not _private(actor):
            return [Reply(actor.chat_id, DENIED)]
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None:
                return [Reply(actor.chat_id, DENIED)]
            if access[0] != "owner":
                return [Reply(actor.chat_id, ONLY_OWNER)]
            if not tx.finance_ready() or not tx.advice_ready():
                return [Reply(actor.chat_id, NOT_READY)]
            found = tx.advice_reports(12)
        if kind == "make":
            return [Reply(actor.chat_id, self._make(actor, found))]
        if not found:
            return [Reply(actor.chat_id, NONE_YET)]
        return [Reply(actor.chat_id, found[0]["report"] + self._others(found))]

    def _make(self, actor, found):
        month = finance_advice.month_start(self._now().date(), 1)
        name = finance_advice.month_name(month)
        for row in found:
            if row["month"] == month:
                return f"Saran bulanan {name} sudah ada:\n\n" + row["report"]
        with self._lock:
            self._tries[month] = MAX_TRIES  # asked by the Owner: no waiting for another round
            report, with_ai = self._report(month)
            with self._transactions() as tx:
                if not tx.add_advice_report(month, report, with_ai, operator_reference(actor.user_id)):
                    return f"Saran bulanan {name} baru saja dibuat. Ketik saran bulanan untuk melihatnya."
                tx.mark_advice_sent(month)  # shown here: not sent again on Telegram
        return report

    @staticmethod
    def _others(found):
        older = [finance_advice.month_name(row["month"]) for row in found[1:]]
        return ("\n\nSaran bulan lain yang tersimpan: " + ", ".join(older) + ".") if older else ""
