"""KT4: a content draft into the Buffer queue (made-up data only)."""

import json
import unittest
from contextlib import contextmanager
from datetime import datetime

import httpx

from core.adapters.buffer import BufferPublisher, BufferUnavailable, fit, literal
from core.app import content, social_posting
from core.app.customer_registration import Actor

OWNER = Actor(42, 42, "private", False)
WORKER = Actor(8, 8, "private", False)
GROUP = Actor(42, -100, "group", False)
DRAFT = ("1️⃣ Teks pendek:\nKardus kuat siap kirim.\n\n2️⃣ Teks panjang:\nKardus uji yang kuat untuk kirim paket.\n\n"
         "#️⃣ Tagar:\n#kardusuji #kemasan\n\n" + content.FOOTER)


def row(number=1, channel="instagram", used=None):
    return {"number": number, "product_id": "p-1", "product_name": "Produk Uji A", "channel": channel,
            "style": "santai", "note": "", "draft": DRAFT, "written_by": "claude",
            "created_at": datetime(2026, 12, 23, 9, 0), "used_at": used}


class Tx:
    def __init__(self, state):
        self.state = state

    def owner(self):
        return (42, True)

    def active_member(self, user_id):
        return {8: ("karyawan", "Karyawan Uji")}.get(user_id)

    def content_ready(self):
        return True

    def content_draft(self, number):
        return next((item for item in self.state["drafts"] if item["number"] == number), None)

    def images_ready(self):
        return True

    def product_images(self, limit=200):
        return self.state["pictures"]

    def mark_content_used(self, number, actor):
        self.content_draft(number)["used_at"] = datetime(2026, 12, 23, 10, 0)
        return True


class Publisher:
    def __init__(self, error=None, problem=None):
        self.calls, self.error, self.problem = [], error, problem

    def post(self, service, text, picture, filename):
        if self.error:
            raise self.error
        self.calls.append((service, text, picture, filename))
        return ["Akun Uji"], self.problem


def poster(drafts, pictures=(), publisher=None):
    state = {"drafts": drafts, "pictures": list(pictures)}

    @contextmanager
    def transactions():
        yield Tx(state)

    files = {"/data/kotak.jpg": b"persegi", "/data/tegak.jpg": b"tegak"}
    return social_posting.SocialPoster(transactions, publisher, files.__getitem__), state


PICTURE = {"number": 3, "product_id": "p-1", "draft_number": None, "square_path": "/data/kotak.jpg",
           "tall_path": "/data/tegak.jpg"}


class SocialPostingTests(unittest.TestCase):
    def test_the_button_shows_only_when_buffer_is_connected(self):
        self.assertNotIn("kt:b:1", [data for _, data in content._buttons(row())])
        self.assertIn(("📤 Kirim ke Buffer", "kt:b:1"), content._buttons(row(), True))
        self.assertNotIn("kt:b:1", [data for _, data in content._buttons(row(channel="youtube"), True)])
        self.assertNotIn("kt:b:1", [data for _, data in content._buttons(row(used=datetime(2026, 1, 1)), True)])

    def test_text_is_the_long_text_and_the_tags(self):
        self.assertEqual(social_posting.post_text(DRAFT), "Kardus uji yang kuat untuk kirim paket.\n\n#kardusuji #kemasan")
        self.assertEqual(social_posting.post_text("1️⃣ Teks pendek:\nSingkat."), "Singkat.")

    def test_posts_with_the_picture_and_marks_the_draft_used(self):
        publisher = Publisher()
        maker, state = poster([row(), row(2, "tiktok")], [PICTURE], publisher)
        (reply,) = maker.press(OWNER, "kt:b:1")
        self.assertTrue(reply.text.startswith("📤 Draf D-1 dengan gambar masuk antrean Buffer untuk Instagram"))
        self.assertEqual(publisher.calls[0][0], "instagram")
        self.assertEqual(publisher.calls[0][2], b"persegi")
        self.assertIsNotNone(state["drafts"][0]["used_at"])
        maker.press(OWNER, "kt:b:2")
        self.assertEqual(publisher.calls[1][2], b"tegak")  # TikTok takes the tall picture
        self.assertIn("sudah ditandai dipakai", maker.press(OWNER, "kt:b:1")[0].text)
        self.assertEqual(len(publisher.calls), 2)

    def test_refusals(self):
        publisher = Publisher()
        maker, state = poster([row(), row(2, "youtube"), row(3, "facebook")], (), publisher)
        self.assertIn("perlu gambar", maker.press(OWNER, "kt:b:1")[0].text)  # Instagram needs a picture
        self.assertIn("YouTube perlu video", maker.press(OWNER, "kt:b:2")[0].text)
        self.assertEqual(maker.press(WORKER, "kt:b:3")[0].text, social_posting.ONLY)
        self.assertNotIn("📤", maker.press(GROUP, "kt:b:3")[0].text)
        self.assertEqual(publisher.calls, [])
        self.assertTrue(maker.press(OWNER, "kt:b:3")[0].text.startswith("📤"))  # Facebook may go without
        self.assertEqual(maker.press(OWNER, "kt:x:3"), [])

    def test_a_buffer_refusal_keeps_the_draft(self):
        maker, state = poster([row()], [PICTURE], Publisher(BufferUnavailable("kunci Buffer ditolak")))
        self.assertIn("kunci Buffer ditolak", maker.press(OWNER, "kt:b:1")[0].text)
        self.assertIsNone(state["drafts"][0]["used_at"])
        maker, _ = poster([row()], [PICTURE], Publisher(RuntimeError("rahasia")))
        self.assertNotIn("rahasia", maker.press(OWNER, "kt:b:1")[0].text)
        maker, state = poster([row()], [PICTURE], Publisher(problem="Buffer menolak untuk Akun Dua: x"))
        text = maker.press(OWNER, "kt:b:1")[0].text
        self.assertTrue(text.startswith("📤") and "Akun Dua" in text)  # one account took it: no second send
        self.assertIsNotNone(state["drafts"][0]["used_at"])
        maker, _ = poster([row()], [PICTURE], None)
        self.assertEqual(maker.press(OWNER, "kt:b:1")[0].text, social_posting.NO_BUFFER)


class BufferClientTests(unittest.TestCase):
    def test_upload_and_queue_on_every_instagram_account(self):
        seen = []

        def answer(request):
            seen.append(request)
            if request.url.host == "uploads.buffer.com":
                return httpx.Response(201, json={"id": "aset-1", "status": "ready"})
            query = json.loads(request.content)["query"]
            if "organizations" in query:
                return httpx.Response(200, json={"data": {"account": {"organizations": [{"id": "org-1"}]}}})
            if "channels" in query:
                return httpx.Response(200, json={"data": {"channels": [
                    {"id": "c1", "name": "Akun Uji", "service": "instagram"},
                    {"id": "c2", "name": "Halaman Uji", "service": "facebook"}]}})
            return httpx.Response(200, json={"data": {"createPost": {"post": {"id": "p1"}}}})

        client = BufferPublisher("kunci-uji", httpx.Client(transport=httpx.MockTransport(answer)))
        self.assertEqual(client.post("instagram", 'Kardus "uji"', b"gambar", "g.jpg"), (["Akun Uji"], None))
        self.assertEqual(seen[0].headers["authorization"], "Bearer kunci-uji")
        upload = next(item for item in seen if item.url.host == "uploads.buffer.com")
        self.assertEqual(upload.headers["upload-length"], "6")
        create = json.loads(seen[-1].content)["query"]
        for part in ('channelId: "c1"', "mode: addToQueue", 'id: "aset-1"', "type: post",
                     'text: "Kardus \\"uji\\""'):
            self.assertIn(part, create)

    def test_errors_are_safe_messages(self):
        def refused(request):
            return httpx.Response(401, json={})

        client = BufferPublisher("kunci-uji", httpx.Client(transport=httpx.MockTransport(refused)))
        with self.assertRaisesRegex(BufferUnavailable, "kunci Buffer ditolak"):
            client.post("facebook", "teks")

        def no_accounts(request):
            query = json.loads(request.content)["query"]
            data = ({"account": {"organizations": [{"id": "o"}]}} if "organizations" in query
                    else {"channels": []} if "channels" in query
                    else {"createPost": {"message": "teks terlalu panjang"}})
            return httpx.Response(200, json={"data": data})

        client = BufferPublisher("kunci-uji", httpx.Client(transport=httpx.MockTransport(no_accounts)))
        with self.assertRaisesRegex(BufferUnavailable, "belum ada akun tiktok"):
            client.post("tiktok", "teks", b"x")
        self.assertEqual(literal({"a": [True, "x"], "mode": "addToQueue"}), '{ a: [true, "x"], mode: addToQueue }')

    def test_every_organization_and_a_refusal_after_one_account(self):
        created = []

        def answer(request):
            if request.url.host == "uploads.buffer.com":
                return httpx.Response(201, json={"id": "aset"})
            query = json.loads(request.content)["query"]
            if "organizations" in query:
                return httpx.Response(200, json={"data": {"account": {"organizations": [{"id": "o1"}, {"id": "o2"}]}}})
            if "channels" in query:
                name = "Satu" if '"o1"' in query else "Dua"
                return httpx.Response(200, json={"data": {"channels": [{"id": name, "name": name,
                                                                         "service": "facebook"}]}})
            created.append(query)
            ok = len(created) == 1
            return httpx.Response(200, json={"data": {"createPost": {"post": {"id": "p"}} if ok
                                                      else {"message": "akun terputus"}}})

        client = BufferPublisher("kunci-uji", httpx.Client(transport=httpx.MockTransport(answer)))
        posted, problem = client.post("facebook", "teks")
        self.assertEqual(posted, ["Satu"])
        self.assertIn("Dua", problem)
        self.assertEqual(len(created), 2)

    def test_captions_are_cut_at_a_boundary(self):
        self.assertEqual(fit("pendek", 100), "pendek")
        text = "Kalimat satu. Kalimat dua.\n\n#a #bb #ccc"
        self.assertEqual(fit(text, 33), "Kalimat satu. Kalimat dua.\n\n#a")
        self.assertEqual(fit(text, 26), "Kalimat satu. Kalimat dua.")
        self.assertEqual(fit("Kalimat satu. Kalimat dua panjang", 25), "Kalimat satu.")
        self.assertTrue(len(fit("kata " * 1000, 2200)) <= 2200)


if __name__ == "__main__":
    unittest.main()
