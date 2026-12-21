import asyncio
import unittest
from types import SimpleNamespace

from core.adapters.telegram.knowledge import ASKING, READING, TOO_LARGE, handle_knowledge
from core.app.business_members import Reply


class Bot:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat_id, text, reply_markup=None, **options):
        self.sent.append(text)


class File:
    def __init__(self, data, name="jurnal.docx", size=None):
        self.data, self.file_name = data, name
        self.file_size = len(data) if size is None else size

    async def get_file(self):
        return self

    async def download_as_bytearray(self):
        return bytearray(self.data)


class Message:
    def __init__(self, text=None, caption=None, document=None, reply_to=None):
        self.text, self.caption, self.document, self.reply_to_message = text, caption, document, reply_to
        self.forward_origin = self.sender_chat = self.via_bot = None
        self.bot, self.replies = Bot(), []

    async def reply_text(self, text, **options):
        self.replies.append(text)

    def get_bot(self):
        return self.bot


class Service:
    def __init__(self):
        self.saved, self.handled = [], []

    def save(self, actor, name, data, caption):
        self.saved.append((name, data, caption))
        return [Reply(42, "📚 Disimpan ke Pengetahuan: P-1")]

    def handle(self, actor, text):
        self.handled.append(text)
        return [Reply(42, "📚 jawaban")]


def run(message, service):
    update = SimpleNamespace(message=message, effective_user=SimpleNamespace(id=42, is_bot=False),
                             effective_chat=SimpleNamespace(id=42, type="private"))
    return asyncio.run(handle_knowledge(update, service))


class KnowledgeTransportTests(unittest.TestCase):
    def test_a_captioned_file_is_kept(self):
        service, message = Service(), Message(caption="simpan pengetahuan: Jurnal", document=File(b"PK-data"))
        self.assertTrue(run(message, service))
        self.assertEqual(service.saved, [("jurnal.docx", b"PK-data", "simpan pengetahuan: Jurnal")])
        self.assertEqual(message.replies, [READING])
        self.assertEqual(message.bot.sent, ["📚 Disimpan ke Pengetahuan: P-1"])

    def test_a_replied_file_is_kept(self):
        service = Service()
        message = Message(text="simpan pengetahuan", reply_to=Message(document=File(b"x", "a.xlsx")))
        self.assertTrue(run(message, service))
        self.assertEqual(service.saved[0][:2], ("a.xlsx", b"x"))

    def test_questions_and_other_messages(self):
        service, message = Service(), Message(text="tanya: gramatur kardus")
        self.assertTrue(run(message, service))
        self.assertEqual((message.replies, service.handled), ([ASKING], ["tanya: gramatur kardus"]))
        self.assertFalse(run(Message(text="stok"), service))
        self.assertFalse(run(Message(caption="baca produk", document=File(b"x")), service))

    def test_too_large_and_off(self):
        service, message = Service(), Message(caption="simpan pengetahuan", document=File(b"x", size=30 << 20))
        self.assertTrue(run(message, service))
        self.assertEqual((message.replies, service.saved), ([TOO_LARGE], []))
        off = Message(text="pengetahuan")
        self.assertTrue(run(off, None))
        self.assertIn("belum aktif", off.replies[0])


if __name__ == "__main__":
    unittest.main()
