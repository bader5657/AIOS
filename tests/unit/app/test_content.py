import unittest
from contextlib import contextmanager
from datetime import datetime

from core.app import content
from core.app.content import FOOTER, HOW, NO_AI, NOT_READY, ONLY, ContentMaker, command_kind
from core.app.customer_registration import Actor
from core.app.goods_receipt import operator_reference

OWNER = Actor(42, 42, "private", False)
ADMIN = Actor(7, 7, "private", False)
WORKER = Actor(8, 8, "private", False)
GROUP = Actor(42, -100, "group", False)
PRODUCT = ("p-1", "Produk Uji A", "20x20x10", 2800, "lem", None)
OTHER = ("p-2", "Kotak Uji B", "", 1500, "", None)


class ContentTx:
    def __init__(self, store, ready=True, stock=5):
        self.store, self.ready, self.stock = store, ready, stock

    def owner(self):
        return (42, True)

    def active_member(self, user_id):
        return {7: ("admin", "Admin Uji"), 8: ("karyawan", "Karyawan Uji")}.get(user_id)

    def content_ready(self):
        return self.ready

    def content_drafts(self, limit=10):
        return sorted(self.store, key=lambda row: row["number"], reverse=True)[:limit]

    def search_content_drafts(self, words, limit=10):
        found = [row for row in self.store if words.casefold() in (row["product_name"] + " " + row["draft"]).casefold()]
        return sorted(found, key=lambda row: row["number"], reverse=True)[:limit]

    def mark_content_used(self, number, actor):
        row = self.content_draft(number)
        row["used_at"], row["used_by"] = datetime(2026, 12, 21, 10, 0), actor
        return True

    def content_draft(self, number):
        return next((row for row in self.store if row["number"] == number), None)

    def add_content_draft(self, product_id, name, channel, style, note, draft, written_by, actor):
        number = len(self.store) + 1
        self.store.append({"number": number, "product_id": product_id, "product_name": name, "channel": channel,
                           "style": style, "note": note, "draft": draft, "written_by": written_by,
                           "created_at": datetime(2026, 12, 20, 9, 0), "used_at": None, "by": actor})
        return number

    def products(self):
        return [PRODUCT, OTHER]

    def product_stock_ready(self):
        return True

    def product_stock(self):
        return [("p-1", "Produk Uji A", "20x20x10", self.stock, None)]


class Model:
    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def answer(self, instructions, sentence, schema):
        self.asked.append((instructions, sentence))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


GOOD = {"judul": "Kardus kuat untuk usaha", "pendek": "Kardus kuat, siap kirim! 📦",
        "panjang": "Butuh kemasan kuat?\nHarga mulai Rp 2.800 saja!\nHubungi 0812 3456 7890.\nPesan lewat DM.",
        "tagar": ["kardus", "#kemasan", "#harga10rb", "#kardus"], "naskah": "Adegan 1: tumpukan kardus."}


def maker(models, store=None, **kwargs):
    store = [] if store is None else store

    @contextmanager
    def transactions():
        yield ContentTx(store, **kwargs)

    return ContentMaker(transactions, models), store


class CommandTests(unittest.TestCase):
    def test_the_commands(self):
        self.assertEqual(command_kind("buat konten Produk Uji A untuk Instagram"),
                         ("make", "Produk Uji A", "Instagram", "santai", ""))
        self.assertEqual(command_kind("Buatkan konten Box untuk Kue untuk tiktok resmi catatan: promo akhir tahun"),
                         ("make", "Box untuk Kue", "TikTok", "resmi", "promo akhir tahun"))
        self.assertEqual(command_kind("buat konten X untuk yt"), ("make", "X", "YouTube", "santai", ""))
        self.assertEqual(command_kind("konten"), ("list",))
        self.assertEqual(command_kind("konten D-12"), ("show", 12))
        self.assertEqual(command_kind("buat konten"), ("how",))
        self.assertEqual(command_kind("pakai konten D-3"), ("use", 3))
        self.assertEqual(command_kind("sudah dipakai d3"), ("use", 3))
        self.assertEqual(command_kind("cari konten kardus kuat"), ("search", "kardus kuat"))
        self.assertIsNone(command_kind("konten bagus"))
        self.assertIsNone(command_kind("stok"))


class MakerTests(unittest.TestCase):
    def test_claude_writes_and_no_price_or_phone_is_sent_or_shown(self):
        claude = Model(GOOD)
        service, store = maker([("Claude", claude), ("AI lokal", Model())])
        reply = service.handle(OWNER, "buat konten produk uji a untuk tiktok catatan: untuk reseller")[0].text
        instructions, request = claude.asked[0]
        self.assertIn("- Produk: kardus ukuran 20x20x10\n- Stok: ready (siap kirim)", request)
        self.assertNotIn("Produk Uji A", request)  # Owner 2026-12-21: the product's own name is never used
        self.assertIn("Catatan Owner: untuk reseller", request)
        for secret in ("2800", "2.800", "5"):
            self.assertNotIn(secret, request.replace("20x20x10", ""))
        self.assertIn("JANGAN menulis harga", instructions)
        self.assertTrue(reply.startswith("📣 Draf konten D-1 · Produk Uji A · TikTok · santai (ditulis Claude)"))
        self.assertIn("🎯 Judul:\nKardus kuat untuk usaha", reply)
        self.assertIn("2️⃣ Teks panjang:\nButuh kemasan kuat?\nPesan lewat DM.", reply)
        self.assertNotIn("Rp", reply)
        self.assertNotIn("0812", reply)
        self.assertIn("#️⃣ Tagar:\n#kardus #kemasan", reply)
        self.assertNotIn("harga10rb", reply)
        self.assertIn("🎬 Naskah video:", reply)
        self.assertTrue(reply.endswith(FOOTER))
        self.assertEqual(store[0]["written_by"], "claude")
        self.assertEqual(store[0]["channel"], "tiktok")
        self.assertEqual(store[0]["by"], operator_reference(42))
        self.assertNotIn("Draf konten D-", store[0]["draft"])  # the heading is made when shown

    def test_the_local_ai_writes_when_claude_does_not_answer_and_no_video_parts_for_instagram(self):
        local = Model(GOOD)
        service, store = maker([("Claude", Model(RuntimeError("down"))), ("AI lokal", local)], stock=0)
        reply = service.handle(ADMIN, "buat konten Produk Uji A untuk instagram resmi")[0].text
        self.assertIn("(ditulis AI lokal)", reply)
        self.assertNotIn("🎯 Judul", reply)
        self.assertNotIn("🎬 Naskah", reply)
        self.assertNotIn("Stok: ready", local.asked[0][1])  # nothing in stock: not said
        self.assertEqual(store[0]["written_by"], "lokal")

    def test_an_unknown_product_gets_close_names_and_nothing_is_asked(self):
        claude = Model()
        service, store = maker([("Claude", claude)])
        reply = service.handle(OWNER, "buat konten Produk Uji untuk facebook")[0].text
        self.assertIn("tidak ada di daftar produk", reply)
        self.assertIn("Produk Uji A", reply)
        self.assertEqual((claude.asked, store), ([], []))

    def test_empty_answers_and_no_models(self):
        service, store = maker([("Claude", Model({"pendek": "Rp 5.000", "panjang": ""}))])
        self.assertEqual(service.handle(OWNER, "buat konten Produk Uji A untuk instagram")[0].text, content.FAILED)
        self.assertEqual(store, [])
        service, _ = maker([])
        self.assertEqual(service.handle(OWNER, "buat konten Produk Uji A untuk instagram")[0].text, NO_AI)

    def test_who_may_use_it(self):
        service, _ = maker([("Claude", Model(GOOD))])
        self.assertEqual(service.handle(WORKER, "konten")[0].text, ONLY)
        self.assertEqual(service.handle(GROUP, "konten")[0].text, "Akses ditolak.")
        self.assertEqual(service.handle(Actor(99, 99, "private", False), "konten")[0].text, "Akses ditolak.")
        service, _ = maker([], ready=False)
        self.assertEqual(service.handle(OWNER, "konten")[0].text, NOT_READY)
        self.assertEqual(service.handle(OWNER, "halo"), [])

    def test_list_and_show(self):
        service, store = maker([("Claude", Model(GOOD, GOOD))])
        self.assertEqual(service.handle(OWNER, "konten")[0].text, content.NONE_YET)
        self.assertEqual(service.handle(OWNER, "buat konten")[0].text, HOW)
        service.handle(OWNER, "buat konten Produk Uji A untuk instagram")
        service.handle(OWNER, "buat konten Kotak Uji B untuk youtube")
        listed = service.handle(OWNER, "konten")[0].text
        self.assertIn("- D-2 20-12 Kotak Uji B · YouTube\n- D-1 20-12 Produk Uji A · Instagram", listed)
        shown = service.handle(OWNER, "konten D-1")[0].text
        self.assertTrue(shown.startswith("📣 Draf konten D-1 · Produk Uji A · Instagram · santai"))
        self.assertEqual(service.handle(OWNER, "konten D-9")[0].text, "Draf D-9 tidak ada.")


class NameAndShortsTests(unittest.TestCase):
    def test_the_name_is_never_sent_nor_shown_and_youtube_is_shorts(self):
        answer = {"judul": "Produk Uji A kuat", "pendek": "Kardus kuat siap kirim.",
                  "panjang": "Produk uji a pilihan tepat.\nKardus kokoh untuk usaha.", "tagar": ["#produkujia", "#kardus"],
                  "naskah": "Adegan 1."}
        claude = Model(answer)
        service, store = maker([("Claude", claude)])
        reply = service.handle(OWNER, "buat konten Produk Uji A untuk youtube")[0].text
        instructions, request = claude.asked[0]
        self.assertIn("untuk YouTube Shorts (video tegak pendek)", instructions)
        self.assertNotIn("Produk Uji A", request)
        body = store[0]["draft"]
        self.assertNotIn("uji a", body.casefold())
        self.assertNotIn("🎯 Judul", body)  # its only line held the name
        self.assertIn("Kardus kokoh untuk usaha.", body)
        self.assertIn("#kardus", body)
        self.assertTrue(reply.startswith("📣 Draf konten D-1 · Produk Uji A · YouTube"))  # the Owner still sees it

    def test_a_product_without_size_is_just_kardus(self):
        self.assertEqual(content.facts(OTHER, False), "- Produk: kardus")


class UsedAndSearchTests(unittest.TestCase):
    def test_mark_used_by_button_and_by_typing_and_search(self):
        service, store = maker([("Claude", Model(GOOD, GOOD))])
        made = service.handle(OWNER, "buat konten Produk Uji A untuk instagram")[0]
        self.assertEqual(made.buttons, ((content.USE_BUTTON, "kt:p:1"), (content.IMAGE_BUTTON, "gb:d:1")))
        service.handle(ADMIN, "buat konten Kotak Uji B untuk facebook")
        self.assertIn("✅ Draf D-1 (Produk Uji A, Instagram) ditandai sudah dipakai.",
                      service.press(ADMIN, "kt:p:1")[0].text)
        self.assertEqual(store[0]["used_by"], operator_reference(7))
        self.assertIn("sudah ditandai dipakai 21-12-2026", service.handle(OWNER, "pakai konten D-1")[0].text)
        shown = service.handle(OWNER, "konten D-1")[0]
        self.assertIn("✅ Sudah dipakai 21-12-2026.", shown.text)
        self.assertEqual(shown.buttons, ((content.IMAGE_BUTTON, "gb:d:1"),))
        self.assertEqual(service.handle(OWNER, "konten D-2")[0].buttons[0], (content.USE_BUTTON, "kt:p:2"))
        self.assertIn("- D-1 20-12 Produk Uji A · Instagram · sudah dipakai", service.handle(OWNER, "konten")[0].text)
        self.assertEqual(service.handle(OWNER, "pakai konten D-9")[0].text, "Draf D-9 tidak ada.")
        found = service.handle(OWNER, "cari konten kotak")[0].text
        self.assertIn("Kotak Uji B", found)
        self.assertNotIn("Produk Uji A", found)
        self.assertEqual(service.handle(OWNER, "cari konten zzz")[0].text, 'Tidak ada draf konten dengan kata "zzz".')
        self.assertEqual(service.press(WORKER, "kt:p:2")[0].text, ONLY)
        self.assertEqual(service.press(OWNER, "lain"), [])

    def test_the_otak_classes(self):
        from core.app.admin_brain import classify
        self.assertEqual(classify("pakai konten D-3"), "write")
        self.assertEqual(classify("cari konten kardus"), "read")


class ClaudeContentModelTests(unittest.TestCase):
    def test_best_model_json_schema_and_daily_cap(self):
        from types import SimpleNamespace
        from core.adapters.claude import CONTENT_MODEL, ClaudeContentModel, ClaudeUnavailable

        class Messages:
            def __init__(self):
                self.requests = []

            def create(self, **request):
                self.requests.append(request)
                return SimpleNamespace(stop_reason="end_turn",
                                       content=[SimpleNamespace(type="text", text='{"pendek": "a"}')])

        client = SimpleNamespace(messages=Messages())
        model = ClaudeContentModel("key", daily_limit=1, client=client)
        self.assertEqual(model.answer("i", "s", content.SCHEMA), {"pendek": "a"})
        request = client.messages.requests[0]
        self.assertEqual(request["model"], CONTENT_MODEL)
        self.assertEqual(request["output_config"]["format"]["schema"]["additionalProperties"], False)
        with self.assertRaises(ClaudeUnavailable):
            model.answer("i", "s", content.SCHEMA)


class WebFormTests(unittest.TestCase):
    def test_the_form_text(self):
        from core.app.web_data import WebData
        values = {"produk": "Produk Uji A", "tujuan": "tiktok", "gaya": "resmi", "catatan": " promo  akhir tahun "}
        self.assertEqual(WebData.form_text("konten", values.get),
                         ("buat konten Produk Uji A untuk tiktok resmi catatan: promo akhir tahun", None))
        self.assertEqual(command_kind(WebData.form_text("konten", values.get)[0])[0], "make")
        self.assertEqual(WebData.form_text("konten", {"produk": "X"}.get)[1], "Pilih produk dan tujuannya.")


if __name__ == "__main__":
    unittest.main()


class PostCommandTests(unittest.TestCase):
    def test_the_typed_post_line(self):
        self.assertEqual(command_kind("kirim konten D-3 ke buffer"), ("post", 3))
        self.assertEqual(command_kind("Kirim D3 buffer"), ("post", 3))
        self.assertEqual(command_kind("konten D-3"), ("show", 3))
