import asyncio
import os
import tempfile
import unittest
from types import SimpleNamespace

from core.adapters.telegram.voice import SpokenMessage, handle_voice, sound_of
from core.adapters.whisper_voice import WhisperEngine
from core.app.voice import HEARD, LISTENING, NOT_INSTALLED, NOT_UNDERSTOOD, NOTHING, TOO_LONG, VoiceError
from tests.unit.adapters.test_telegram_knowledge import File, Message


class Service:
    def __init__(self, heard="Sisa po", refusal=None, error=None):
        self.heard, self.refusal, self.error, self.data = heard, refusal, error, []

    def allowed(self, actor):
        return self.refusal

    def hear(self, data):
        self.data.append(data)
        if self.error:
            raise VoiceError(self.error)
        return self.heard


def run(message, service, answered=True):
    seen = []

    async def answer(update):
        seen.append(update)
        return answered

    update = SimpleNamespace(message=message, effective_user=SimpleNamespace(id=42, is_bot=False),
                             effective_chat=SimpleNamespace(id=42, type="private"))
    return asyncio.run(handle_voice(update, service, answer)), seen


def voice_message(data=b"OggS-suara"):
    message = Message()
    message.voice, message.audio = File(data, "suara.ogg"), None
    return message


class VoiceAdapterTests(unittest.TestCase):
    def test_a_voice_message_runs_as_the_same_sentence_typed(self):
        service, message = Service(), voice_message()
        taken, seen = run(message, service)
        self.assertTrue(taken)
        self.assertEqual(service.data, [b"OggS-suara"])
        self.assertEqual(message.replies, [LISTENING, HEARD.format(text="Sisa po")])
        (spoken,) = seen
        self.assertEqual(spoken.message.text, "Sisa po")
        self.assertIsNone(spoken.message.voice)  # Never heard twice.
        self.assertIsNone(spoken.message.caption)
        self.assertEqual(spoken.effective_user.id, 42)

    def test_not_understood_nothing_heard_and_errors_say_so(self):
        message = voice_message()
        self.assertTrue(run(message, Service(), answered=False)[0])
        self.assertEqual(message.replies[-1], NOT_UNDERSTOOD)
        message = voice_message()
        taken, seen = run(message, Service(heard=""))
        self.assertEqual((message.replies[-1], seen), (NOTHING, []))
        message = voice_message()
        run(message, Service(error=TOO_LONG))
        self.assertEqual(message.replies[-1], TOO_LONG)

    def test_refused_people_and_other_messages(self):
        message = voice_message()
        service = Service(refusal="🎤 Perintah suara hanya untuk Owner dan Admin.")
        self.assertTrue(run(message, service)[0])
        self.assertEqual((message.replies, service.data), (["🎤 Perintah suara hanya untuk Owner dan Admin."], []))
        self.assertFalse(run(Message(text="stok"), Service())[0])
        self.assertFalse(run(voice_message(), None)[0])  # Off: the archive keeps it as before.
        forwarded = voice_message()
        forwarded.forward_origin = object()
        self.assertTrue(run(forwarded, Service())[0])
        self.assertEqual(forwarded.replies, ["Akses ditolak."])

    def test_sound_files_and_documents_count_as_voice(self):
        sound = File(b"ID3", "rekaman.mp3")
        sound.mime_type = "audio/mpeg"
        self.assertIs(sound_of(Message(document=sound)), sound)
        pdf = File(b"%PDF", "a.pdf")
        pdf.mime_type = "application/pdf"
        self.assertIsNone(sound_of(Message(document=pdf)))
        spoken = SpokenMessage(voice_message(), "stok", SimpleNamespace(id=42))
        self.assertEqual((spoken.text, spoken.voice, spoken.audio), ("stok", None, None))

    def test_without_the_model_files_voice_says_it_is_not_installed(self):
        with tempfile.TemporaryDirectory() as folder:
            engine = WhisperEngine(os.path.join(folder, "tidak-ada"))
            self.assertFalse(engine.installed())
            with self.assertRaises(VoiceError) as caught:
                engine(b"OggS")
            self.assertEqual(str(caught.exception), NOT_INSTALLED)


if __name__ == "__main__":
    unittest.main()
