import unittest

from core.adapters.telegram.voice import dictation
from core.app.voice import NOTHING, VoiceError


class DictationTests(unittest.TestCase):
    """I3-b: the web's 🎤 beside a form field hears the words only; the same checks as a voice command."""

    def test_heard_refused_and_silent(self):
        class Voice:
            refusal = None
            said = "promo akhir tahun"

            def allowed(self, actor):
                self.actor = actor
                return self.refusal

            def hear(self, data):
                if data == b"rusak":
                    raise VoiceError("tidak bisa dibuka")
                return self.said

        voice = Voice()
        listen = dictation(voice)
        self.assertEqual(listen(7, b"suara"), ("promo akhir tahun", None))
        self.assertEqual((voice.actor.user_id, voice.actor.chat_type), (7, "private"))
        self.assertEqual(listen(7, b"rusak"), (None, "tidak bisa dibuka"))
        voice.said = ""
        self.assertEqual(listen(7, b"suara"), (None, NOTHING))
        voice.refusal = "ditolak"
        self.assertEqual(listen(7, b"suara"), (None, "ditolak"))
