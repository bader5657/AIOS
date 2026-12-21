import asyncio
import unittest
from types import SimpleNamespace

from core.adapters.telegram.campaigns import DRAWING, handle_campaign_callback, handle_campaigns
from core.app.business_members import Reply
from core.app.goods_export import Document


class Bot:
    def __init__(self):
        self.sent, self.files = [], []

    async def send_message(self, chat_id, text, reply_markup=None, **options):
        self.sent.append(text)

    async def send_document(self, chat_id, document=None, filename=None, caption=None):
        self.files.append(filename)


class Query:
    def __init__(self, data, bot):
        self.data, self.bot = data, bot
        self.message = SimpleNamespace(chat=SimpleNamespace(id=42, type="private"))
        self.from_user = SimpleNamespace(id=42, is_bot=False)

    async def answer(self):
        pass

    def get_bot(self):
        return self.bot


class Maker:
    def __init__(self, found):
        self.found, self.seen = found, []

    def press(self, actor, data):
        self.seen.append(data)
        return self.found

    def handle(self, actor, text, photo=None):
        self.seen.append(text)
        return self.found


def press(data, maker, writer=None, images=None):
    bot = Bot()
    done = asyncio.run(handle_campaign_callback(SimpleNamespace(callback_query=Query(data, bot)), maker, writer,
                                                images))
    return done, bot


class CallbackTests(unittest.TestCase):
    def test_other_buttons_pass(self):
        self.assertFalse(press("kt:p:1", Maker([]))[0])

    def test_content_button_runs_the_writer(self):
        writer = Maker([Reply(42, "📣 Draf konten D-5")])
        done, bot = press("cr:k:1:2", Maker(("content", "buat konten Produk Uji A untuk tiktok")), writer)
        self.assertTrue(done)
        self.assertEqual(writer.seen, ["buat konten Produk Uji A untuk tiktok"])
        self.assertIn("📣 Draf konten D-5", bot.sent)

    def test_image_button_runs_the_image_maker(self):
        images = Maker([Reply(42, "🖼️ Gambar G-1"), Document(42, "gambar-G1-persegi.jpg", b"x", "G-1")])
        done, bot = press("cr:g:1:1", Maker(("image", "gambar Produk Uji A label latar putih")), images=images)
        self.assertEqual(images.seen, ["gambar Produk Uji A label latar putih"])
        self.assertEqual(bot.sent[0], DRAWING)
        self.assertEqual(bot.files, ["gambar-G1-persegi.jpg"])

    def test_refusals_and_missing_parts(self):
        done, bot = press("cr:k:1:1", Maker([Reply(42, "Hanya Owner")]))
        self.assertEqual(bot.sent, ["Hanya Owner"])
        self.assertEqual(press("cr:k:1:1", Maker(("content", "x")))[1].sent, ["Pembuat Konten belum aktif."])
        self.assertEqual(press("cr:g:1:1", Maker(("image", "x")))[1].sent, ["Gambar produk belum aktif."])
        self.assertEqual(press("cr:g:1:1", None)[1].sent, ["Rencana kampanye belum aktif."])


class TextTests(unittest.TestCase):
    def test_not_a_campaign_line(self):
        update = SimpleNamespace(message=SimpleNamespace(text="stok"))
        self.assertFalse(asyncio.run(handle_campaigns(update, None)))


if __name__ == "__main__":
    unittest.main()
