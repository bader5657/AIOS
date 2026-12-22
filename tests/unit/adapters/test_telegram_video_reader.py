"""🎬 Memahami video (I6): the Telegram/web transport answers at once and sends the summary later."""
import asyncio
import unittest

from core.adapters.telegram.video_reader import _running, handle_video, video_of
from core.app.business_members import Reply
from core.app.video_reader import BUSY, OFF, STARTED


class Bot:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat_id, text, reply_markup=None, parse_mode=None):
        self.sent.append(text)


class File:
    file_name, file_size, mime_type = "tutorial.mp4", 100, "video/mp4"

    async def get_file(self):
        return self

    async def download_as_bytearray(self):
        return bytearray(b"video")


class Message:
    forward_origin = sender_chat = via_bot = document = None

    def __init__(self, bot, video=None):
        self.bot, self.video, self.answers = bot, video, []

    async def reply_text(self, text, parse_mode=None, **options):
        self.answers.append(text)

    def get_bot(self):
        return self.bot


class Who:
    id, is_bot, type = 42, False, "private"


class Update:
    def __init__(self, message):
        self.message, self.effective_user, self.effective_chat = message, Who(), Who()


class Reader:
    def __init__(self):
        self.free, self.read_with = True, None

    def allowed(self, actor):
        return None

    def start(self):
        free, self.free = self.free, False
        return free

    def read(self, actor, data, name):
        self.read_with = (data, name)
        self.free = True
        return [Reply(actor.chat_id, "🎬 Berkas video: tutorial.mp4 ringkasan")]


class HandleVideoTests(unittest.TestCase):
    def run_now(self, coroutine):
        async def both():
            result = await coroutine
            await asyncio.gather(*list(_running))
            return result
        return asyncio.run(both())

    def test_answers_at_once_then_sends_the_summary(self):
        bot, reader = Bot(), Reader()
        message = Message(bot, File())
        self.assertTrue(self.run_now(handle_video(Update(message), reader)))
        self.assertEqual(message.answers, [STARTED])
        self.assertEqual(reader.read_with, (b"video", "tutorial.mp4"))
        self.assertEqual(bot.sent, ["🎬 Berkas video: tutorial.mp4 ringkasan"])

    def test_busy_off_and_other_messages(self):
        bot, reader = Bot(), Reader()
        reader.free = False
        message = Message(bot, File())
        self.assertTrue(self.run_now(handle_video(Update(message), reader)))
        self.assertEqual(message.answers, [BUSY])
        message = Message(bot, File())
        self.assertTrue(self.run_now(handle_video(Update(message), None)))
        self.assertEqual(message.answers, [OFF])
        self.assertFalse(self.run_now(handle_video(Update(Message(bot)), reader)))

    def test_a_video_document_counts(self):
        message = Message(Bot())
        message.document = File()
        self.assertIs(video_of(message), message.document)


if __name__ == "__main__":
    unittest.main()
