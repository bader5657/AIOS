import unittest
from contextlib import contextmanager
from datetime import date, datetime

from core.app import campaigns, content
from core.app.campaigns import (FAILED, NO_AI, NO_PRODUCTS, NOT_READY, ONLY, CampaignMaker, command_kind, moments,
                                weeks)
from core.app.customer_registration import Actor
from core.app.goods_receipt import operator_reference

OWNER = Actor(42, 42, "private", False)
ADMIN = Actor(7, 7, "private", False)
WORKER = Actor(8, 8, "private", False)
GROUP = Actor(42, -100, "group", False)
TODAY = date(2026, 12, 21)  # a Monday
ROWS = [{"product_id": "p-1", "name": "Produk Uji A", "size": "20x20x10", "stock": 50, "sold": 30, "drafts": 1},
        {"product_id": "p-2", "name": "Kotak Uji B", "size": "30x30x30", "stock": 0, "sold": 0, "drafts": 0},
        {"product_id": "p-3", "name": "Produk Uji C", "size": "", "stock": 5, "sold": 0, "drafts": 2}]


class Tx:
    def __init__(self, state, ready=True, rows=ROWS):
        self.state, self.ready, self.rows = state, ready, rows

    def owner(self):
        return (42, True)

    def active_member(self, user_id):
        return {7: ("admin", "Admin Uji"), 8: ("karyawan", "Karyawan Uji")}.get(user_id)

    def campaign_ready(self):
        return self.ready

    def campaign_products(self, day):
        self.state["day"] = day
        return self.rows

    def add_campaign_plan(self, scope, start, end, note, summary, written_by, items, actor):
        number = len(self.state["plans"]) + 1
        self.state["plans"].append({"number": number, "scope": scope, "period_start": start, "period_end": end,
                                    "note": note, "summary": summary, "written_by": written_by, "by": actor,
                                    "created_at": datetime(2026, 12, 21, 9, 0),
                                    "items": [{**item, "plan_number": number, "done_at": None} for item in items]})
        return number

    def campaign_plans(self, limit=10):
        return sorted(self.state["plans"], key=lambda plan: -plan["number"])[:limit]

    def campaign_items(self, limit=200):
        return [item for plan in self.campaign_plans() for item in plan["items"]][:limit]

    def campaign_plan(self, number):
        return next((plan for plan in self.state["plans"] if plan["number"] == number), None)

    def campaign_item(self, number, position):
        plan = self.campaign_plan(number)
        return next((item for item in plan["items"] if item["position"] == position), None) if plan else None

    def mark_campaign_item(self, number, position, actor):
        item = self.campaign_item(number, position)
        if item["done_at"]:
            return False
        item["done_at"], item["done_by"] = datetime(2026, 12, 21, 10, 0), actor
        return True


class Model:
    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def answer(self, instructions, sentence, schema):
        self.asked.append((instructions, sentence))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def item(week, product="P1", channel="instagram", theme="Kardus kuat untuk kiriman akhir tahun", **more):
    return {"minggu": week, "produk": product, "saluran": channel, "momen": more.get("momen", ""), "tema": theme,
            "pembuka": more.get("pembuka", "Siap kirim hari ini"), "visual": more.get("visual", "Tumpukan kardus")}


WEEK = {"ringkasan": "Dorong kardus siap kirim untuk akhir tahun.",
        "butir": [item(1), item(1, "P2", "tiktok"), item(1, "P3", "youtube")]}


def maker(models, state=None, **kwargs):
    state = state if state is not None else {"plans": []}

    @contextmanager
    def transactions():
        yield Tx(state, **kwargs)

    return CampaignMaker(transactions, models, today=lambda: TODAY), state


class CommandTests(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual(command_kind("buat kampanye"), ("make", "bulan", 0, ""))
        self.assertEqual(command_kind("buat kampanye minggu depan catatan: fokus toko online"),
                         ("make", "minggu", 1, "fokus toko online"))
        self.assertEqual(command_kind("Buatkan rencana kampanye bulan depan"), ("make", "bulan", 1, ""))
        self.assertEqual(command_kind("kampanye"), ("list",))
        self.assertEqual(command_kind("kampanye K-3"), ("show", 3))
        self.assertIsNone(command_kind("konten"))

    def test_weeks(self):
        self.assertEqual(weeks("minggu", 0, date(2026, 12, 23)), [date(2026, 12, 21)])
        self.assertEqual(weeks("minggu", 1, TODAY), [date(2026, 12, 28)])
        self.assertEqual(weeks("bulan", 0, TODAY), [date(2026, 12, 21), date(2026, 12, 28)])
        self.assertEqual(weeks("bulan", 1, TODAY), [date(2027, 1, 4), date(2027, 1, 11), date(2027, 1, 18),
                                                    date(2027, 1, 25)])
        self.assertEqual(weeks("bulan", 1, date(2027, 12, 5))[0], date(2028, 1, 3))

    def test_moments(self):
        december = [text for _, text in moments(date(2026, 12, 7), date(2026, 12, 31))]
        self.assertTrue(any("12.12" in text for text in december))
        self.assertTrue(any("akhir tahun" in text for text in december))
        lebaran = [text for _, text in moments(date(2027, 3, 8), date(2027, 3, 14))]
        self.assertTrue(any("Lebaran" in text for text in lebaran))
        self.assertTrue(any("Ramadan" in text for text in moments(date(2027, 1, 11), date(2027, 1, 17))[0][1:]))
        self.assertTrue(any("tahun ajaran" in text for _, text in moments(date(2027, 7, 5), date(2027, 7, 11))))


class MakeTests(unittest.TestCase):
    def test_week_plan_kept_with_buttons_and_no_name_to_ai(self):
        model = Model(WEEK)
        plans, state = maker([("Claude", model)])
        out = plans.handle(OWNER, "buat kampanye minggu ini catatan: fokus toko online")
        instructions, sentence = model.asked[0]
        for name in ("Produk Uji A", "Kotak Uji B", "Produk Uji C"):
            self.assertNotIn(name, instructions + sentence)
        self.assertIn("P1: kardus ukuran 20x20x10; ready; paling laris", sentence)
        self.assertIn("CATATAN OWNER: fokus toko online", sentence)
        self.assertNotRegex(sentence, r"\b(50|30)\b")
        plan = state["plans"][0]
        self.assertEqual((plan["scope"], plan["period_start"], plan["period_end"], plan["written_by"]),
                         ("minggu", TODAY, date(2026, 12, 27), "claude"))
        # P1 best seller, P2 most stock, P3 never drafted (the Monday ideas' order).
        self.assertEqual([entry["product_name"] for entry in plan["items"]], ["Produk Uji A", "Produk Uji C",
                                                                             "Kotak Uji B"])
        self.assertIn("P3: kardus ukuran 30x30x30; belum pernah dibuat konten", sentence)
        self.assertEqual(plan["by"], operator_reference(42))
        self.assertIn("🎨 Kampanye K-1", out[0].text)
        self.assertEqual(out[0].buttons[0], (("📣 Konten 1", "cr:k:1:1"), ("🖼️ Gambar 1", "cr:g:1:1")))
        self.assertEqual(len(out[0].buttons), 3)

    def test_bad_items_dropped_prices_and_names_cut(self):
        answer = {"ringkasan": "Harga mulai Rp 2.800!", "butir": [
            item(1, theme="Harga cuma 5rb"), item(1, "P9"), item(7), item(1, theme="Produk Uji A paling kuat"),
            item(2, channel="myspace", pembuka="Hubungi 0812 3456 7890"), item(2, "P2"), item(2, "P3")]}
        plans, state = maker([("Claude", Model(answer))])
        plans.handle(OWNER, "buat kampanye bulan ini")
        plan = state["plans"][0]
        self.assertIsNone(plan["summary"])
        self.assertEqual(len(plan["items"]), 2)  # two a week at most; the bad ones are gone
        first = plan["items"][0]
        self.assertEqual((first["week_start"], first["channel"], first["hook"]),
                         (date(2026, 12, 28), "instagram", None))

    def test_local_ai_when_claude_fails_and_failures(self):
        plans, state = maker([("Claude", Model(RuntimeError())), ("AI lokal", Model(WEEK))])
        plans.handle(OWNER, "buat kampanye minggu ini")
        self.assertEqual(state["plans"][0]["written_by"], "lokal")
        nothing, _ = maker([("Claude", Model({"butir": []}))])
        self.assertEqual(nothing.handle(OWNER, "buat kampanye")[0].text, FAILED)
        self.assertEqual(maker([])[0].handle(OWNER, "buat kampanye")[0].text, NO_AI)
        self.assertEqual(maker([("Claude", Model(WEEK))], rows=[])[0].handle(OWNER, "buat kampanye")[0].text,
                         NO_PRODUCTS)

    def test_refusals(self):
        plans, _ = maker([("Claude", Model(WEEK))])
        self.assertEqual(plans.handle(WORKER, "kampanye")[0].text, ONLY)
        self.assertNotEqual(plans.handle(GROUP, "kampanye")[0].text, ONLY)
        self.assertEqual(plans.handle(Actor(99, 99, "private", False), "kampanye")[0].text,
                         campaigns.DENIED)
        self.assertEqual(maker([], ready=False)[0].handle(OWNER, "kampanye")[0].text, NOT_READY)
        self.assertEqual(plans.handle(OWNER, "halo"), [])

    def test_list_show(self):
        plans, _ = maker([("Claude", Model(WEEK))])
        self.assertIn("Belum ada rencana", plans.handle(OWNER, "kampanye")[0].text)
        plans.handle(OWNER, "buat kampanye minggu ini")
        self.assertIn("K-1 minggu mulai 21-12-2026 · 3 butir, 0 sudah dibuat", plans.handle(OWNER, "kampanye")[0].text)
        self.assertEqual(len(plans.handle(ADMIN, "kampanye K-1")[0].buttons), 3)
        self.assertIn("tidak ada", plans.handle(OWNER, "kampanye K-9")[0].text)


class PressTests(unittest.TestCase):
    def test_buttons_run_content_and_image_commands(self):
        plans, state = maker([("Claude", Model(WEEK))])
        plans.handle(OWNER, "buat kampanye minggu ini")
        kind, command = plans.press(OWNER, "cr:k:1:2")
        self.assertEqual(kind, "content")
        found = content.command_kind(command)
        self.assertEqual(found[:4], ("make", "Produk Uji C", "TikTok", "santai"))
        self.assertIn("kampanye K-1: Kardus kuat", found[4])
        self.assertIsNotNone(state["plans"][0]["items"][1]["done_at"])
        kind, command = plans.press(OWNER, "cr:g:1:1")
        self.assertEqual((kind, command), ("image", "gambar Produk Uji A label latar putih tulisan: Siap kirim hari ini"))
        from core.app import product_images
        self.assertEqual(product_images.command_kind(command), ("make", "Produk Uji A", "label",
                                                                "Siap kirim hari ini", True))
        self.assertIn("✅ sudah dibuat", plans.handle(OWNER, "kampanye K-1")[0].text)

    def test_refused_and_missing(self):
        plans, _ = maker([("Claude", Model(WEEK))])
        plans.handle(OWNER, "buat kampanye minggu ini")
        self.assertEqual(plans.press(WORKER, "cr:k:1:1")[0].text, ONLY)
        self.assertIn("tidak ada", plans.press(OWNER, "cr:k:1:9")[0].text)
        self.assertEqual(plans.press(OWNER, "kt:p:1"), [])


class VideoIdeaTests(unittest.TestCase):
    def test_video_idea_is_a_tiktok_draft(self):
        found = content.command_kind("ide video Produk Uji A")
        self.assertEqual(found[:4], ("make", "Produk Uji A", "TikTok", "santai"))
        self.assertIn("YouTube Shorts", found[4])


if __name__ == "__main__":
    unittest.main()
