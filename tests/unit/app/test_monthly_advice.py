import asyncio
import unittest
from contextlib import contextmanager
from datetime import date, datetime

from core.adapters.telegram.monthly_advice import pieces, send_due
from core.app import monthly_advice
from core.app.customer_registration import Actor
from core.app.monthly_advice import LEAD, NO_AI, NONE_YET, ONLY_OWNER, MonthlyAdvice, WIB
from tests.unit.app.test_finance_advice import MoneyTx

OWNER = Actor(42, 42, "private", False)
ADMIN = Actor(7, 7, "private", False)


class AdviceTx(MoneyTx):
    def __init__(self, store):
        self.store = store

    def advice_ready(self):
        return True

    def advice_reports(self, limit=12):
        return sorted(self.store.values(), key=lambda row: row["month"], reverse=True)[:limit]

    def add_advice_report(self, month, report, with_ai, actor_reference):
        if month in self.store:
            return False
        self.store[month] = {"month": month, "report": report, "with_ai": with_ai, "created_at": None,
                             "sent_at": None, "by": actor_reference}
        return True

    def mark_advice_sent(self, month):
        self.store[month]["sent_at"] = "terkirim"


class Local:
    def __init__(self, *answers):
        self.answers, self.instructions = list(answers), []

    def answer_local(self, instructions, sentence, schema):
        self.instructions.append(instructions)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def advice(model, when, store=None):
    store = {} if store is None else store

    @contextmanager
    def transactions():
        yield AdviceTx(store)

    return MonthlyAdvice(transactions, model, now=lambda: when), store


FIRST = datetime(2026, 12, 1, 9, 0, tzinfo=WIB)
NOVEMBER = date(2026, 11, 1)


class MonthlyTests(unittest.TestCase):
    def test_nothing_is_due_before_half_past_eight_on_the_first(self):
        service, _ = advice(Local(), datetime(2026, 12, 1, 8, 0, tzinfo=WIB))
        self.assertIsNone(service.due_month())
        self.assertIsNone(service.prepare())
        service, _ = advice(Local(), datetime(2026, 12, 20, 7, 0, tzinfo=WIB))
        self.assertEqual(service.due_month(), NOVEMBER)  # a later day: still last month's

    def test_the_report_is_made_once_with_the_local_ais_advice_and_the_numbers(self):
        model = Local({"saran": ["Simpan uang untuk angsuran tanggal 20.", "Tagih Toko Uji.", "  "]})
        service, store = advice(model, FIRST)
        self.assertEqual(service.prepare(), NOVEMBER)
        self.assertIsNone(service.prepare())  # once per month
        report = store[NOVEMBER]["report"]
        self.assertTrue(report.startswith("📈 Saran bulanan: November 2026\n" + LEAD))
        self.assertIn("1. Simpan uang untuk angsuran tanggal 20.\n2. Tagih Toko Uji.\n\n📊 Angka dari catatan:",
                      report)
        self.assertIn("- November 2026: penjualan masuk Rp12.000.000", report)
        self.assertNotIn("(berjalan)", report)
        self.assertIn("hanya SARAN", model.instructions[0])
        self.assertIn("November 2026 yang baru selesai", model.instructions[0])
        self.assertTrue(store[NOVEMBER]["with_ai"])
        self.assertEqual(store[NOVEMBER]["by"], monthly_advice.AUTOMATIC)

    def test_when_the_local_ai_fails_it_is_tried_again_then_the_numbers_alone(self):
        model = Local(RuntimeError("down"), {"saran": []}, ValueError("bad"))
        service, store = advice(model, FIRST)
        self.assertIsNone(service.prepare())
        self.assertIsNone(service.prepare())
        self.assertEqual(service.prepare(), NOVEMBER)
        self.assertIn(NO_AI, store[NOVEMBER]["report"])
        self.assertFalse(store[NOVEMBER]["with_ai"])

    def test_without_a_local_ai_the_report_holds_the_numbers(self):
        service, store = advice(None, FIRST)
        self.assertEqual(service.prepare(), NOVEMBER)
        self.assertIn("📊 Angka dari catatan:", store[NOVEMBER]["report"])

    def test_unsent_reports_go_to_the_owner_once(self):
        service, store = advice(Local({"saran": ["Satu saran."]}), FIRST)

        class Bot:
            sent = []

            async def send_message(self, chat_id, text, **options):
                self.sent.append((chat_id, text))

        bot = Bot()
        asyncio.run(send_due(bot, service))
        asyncio.run(send_due(bot, service))
        self.assertEqual(len(bot.sent), 1)
        self.assertEqual(bot.sent[0][0], 42)
        self.assertEqual(store[NOVEMBER]["sent_at"], "terkirim")

    def test_the_owner_sees_and_makes_it_an_admin_does_not(self):
        service, store = advice(Local({"saran": ["Satu saran."]}), datetime(2026, 12, 20, 10, 0, tzinfo=WIB))
        self.assertEqual(service.handle(ADMIN, "saran bulanan")[0].text, ONLY_OWNER)
        self.assertEqual(service.handle(OWNER, "saran bulanan")[0].text, NONE_YET)
        made = service.handle(OWNER, "buat saran bulanan")[0].text
        self.assertIn("1. Satu saran.", made)
        self.assertEqual(store[NOVEMBER]["sent_at"], "terkirim")  # seen here: not sent again
        self.assertTrue(service.handle(OWNER, "buat saran bulanan")[0].text.startswith(
            "Saran bulanan November 2026 sudah ada:"))
        store[date(2026, 10, 1)] = dict(store[NOVEMBER], month=date(2026, 10, 1), report="lama")
        shown = service.handle(OWNER, "Saran bulanan")[0].text
        self.assertTrue(shown.startswith("📈 Saran bulanan: November 2026"))
        self.assertTrue(shown.endswith("Saran bulan lain yang tersimpan: Oktober 2026."))
        self.assertEqual(service.handle(OWNER, "saran usaha"), [])

    def test_long_reports_are_cut_for_telegram(self):
        text = "\n".join(f"baris {n} " + "x" * 100 for n in range(80))
        parts = pieces(text)
        self.assertTrue(all(len(part) <= 3900 for part in parts))
        self.assertEqual("\n".join(parts), text)


if __name__ == "__main__":
    unittest.main()
