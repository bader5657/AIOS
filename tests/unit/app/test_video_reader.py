"""🎬 Memahami video (I6) with made-up words only."""
from contextlib import contextmanager
from datetime import datetime, timezone
import unittest

from core.app.customer_registration import Actor
from core.app.link_reader import LinkReader
from core.app.video_reader import (BUSY, NO_SPEECH, OFF, TOO_LARGE, TOO_LONG, UNREADABLE, MAX_BYTES,
                                   VideoReader)
from core.app.voice import NOT_INSTALLED, VoiceError

OWNER, ADMIN = Actor(42, 42, "private", False), Actor(8, 8, "private", False)
WORDS = "Langkah pertama adalah merencanakan produksi mingguan dengan teliti. " * 40


class Tx:
    saved = []

    def owner(self):
        return (42, True)

    def active_member(self, user_id):
        return {8: ("admin", "Contoh B")}.get(user_id)

    def knowledge_ready(self):
        return True

    def add_knowledge(self, title, kind, source, parts, operator):
        Tx.saved.append((title, kind, source, parts))
        return 7


class Model:
    def __init__(self):
        self.asked = []

    def answer(self, instructions, sentence, schema):
        self.asked.append(sentence)
        return {"judul": "Perencanaan produksi mingguan", "ringkasan": "Rencanakan produksi tiap minggu.",
                "poin": ["Buat jadwal mingguan."], "peringatan": ""}


def links(models):
    @contextmanager
    def transactions():
        yield Tx()
    return LinkReader(transactions, fetch=None, models=models,
                      now=lambda: datetime(2026, 12, 22, 3, tzinfo=timezone.utc))


class VideoReaderTests(unittest.TestCase):
    def setUp(self):
        Tx.saved = []
        self.claude, self.local = Model(), Model()
        self.links = links((("Claude", self.claude), ("AI lokal", self.local)))

    def reader(self, heard=WORDS):
        def hear(data, seconds, too_long):
            if isinstance(heard, Exception):
                raise heard
            self.limits = (seconds, too_long)
            return heard
        return VideoReader(self.links, hear)

    def test_the_local_ai_only_summarizes_and_the_owner_saves(self):
        reader = self.reader()
        self.assertIsNone(reader.allowed(OWNER))
        self.assertTrue(reader.start())
        (reply,) = reader.read(OWNER, b"video", "tutorial.mp4")
        self.assertEqual(self.claude.asked, [])  # the Owner's own file never goes to Claude
        self.assertEqual(len(self.local.asked), 1)
        self.assertIn("<<<ISI>>>", self.local.asked[0])
        self.assertEqual(self.limits[0], 30 * 60)
        self.assertIn("🎬 Berkas video: tutorial.mp4", reply.text)
        self.assertIn("Diringkas oleh AI lokal di server ini", reply.text)
        (save, drop), = (reply.buttons,)
        (done,) = self.links.press(OWNER, save[1])
        self.assertIn("P-7", done.text)
        self.assertIn("dari video", done.text)
        title, kind, source, parts = Tx.saved[0]
        self.assertEqual(title, "Perencanaan produksi mingguan")
        self.assertEqual(source, "video: tutorial.mp4")
        body = " ".join(parts) if isinstance(parts[0], str) else str(parts)
        self.assertIn("Berkas video: tutorial.mp4", body)
        self.assertNotIn("Langkah pertama adalah", body)  # the heard words themselves are not kept

    def test_a_long_video_is_summarized_in_parts(self):
        reader = self.reader("kata " * 10_000)
        reader.start()
        (reply,) = reader.read(OWNER, b"video", "panjang.mp4")
        self.assertEqual(len(self.local.asked), 4)
        self.assertIn("bagian 1 dari 4", self.local.asked[0])
        self.assertIn("videonya panjang", reply.text)

    def test_owner_only_one_at_a_time_and_the_answers(self):
        reader = self.reader()
        self.assertIsNotNone(reader.allowed(ADMIN))
        self.assertTrue(reader.start())
        self.assertFalse(reader.start())  # busy
        reader.read(OWNER, b"x" * (MAX_BYTES + 1), "besar.mp4")
        self.assertTrue(reader.start())  # released after the answer
        self.assertEqual(reader.read(OWNER, b"x" * (MAX_BYTES + 1), "besar.mp4")[0].text, TOO_LARGE)
        for heard, expected in ((VoiceError(TOO_LONG), TOO_LONG), (VoiceError(NOT_INSTALLED), OFF),
                                (VoiceError("🎤 tidak bisa"), UNREADABLE), ("halo", NO_SPEECH)):
            reader = self.reader(heard)
            reader.start()
            self.assertEqual(reader.read(OWNER, b"video", "v.mp4")[0].text, expected)
        self.assertTrue(BUSY.startswith("🎬"))


if __name__ == "__main__":
    unittest.main()
