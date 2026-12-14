"""Pengenal jenis foto (rencana Q1). No real data here."""
from contextlib import contextmanager
import unittest

from core.app.customer_registration import Actor
from core.app.photo_kind import KINDS, PHOTO_KIND_SCHEMA, STATEMENT_ANSWER, PhotoKinds, is_callback

OWNER = Actor(42, 42, "private", False)
KARYAWAN = Actor(7, 7, "private", False)
STRANGER = Actor(99, 99, "private", False)


class FakeTx:
    def owner(self):
        return (42, True)

    def active_member(self, user_id):
        return {7: ("karyawan", "Karyawan Uji")}.get(user_id)


def service():
    @contextmanager
    def transactions():
        yield FakeTx()
    return PhotoKinds(transactions, clock=lambda: 0.0)


def token(reply):
    return reply.buttons[0][0][1].split(":")[1]


def labels(reply):
    return [label for row in reply.buttons for label, _ in row]


class PhotoKindTests(unittest.TestCase):
    def test_a_sure_guess_is_shown_with_ya_ubah_batal(self):
        found = service()
        _, reply = found.guess(OWNER, {"kind": "surat_jalan", "title_text": "SURAT JALAN", "sure": True})
        self.assertIn("sepertinya surat jalan (barang masuk) (tertulis \"SURAT JALAN\")", reply.text)
        self.assertEqual(labels(reply), ["✅ Ya", "✏️ Ubah", "❌ Batal"])
        replies, used, caption = found.press(OWNER, f"fq:{token(reply)}:y")
        self.assertEqual((replies, caption), ([], "barang masuk"))
        self.assertIsNotNone(used)
        # Used once.
        self.assertIn("sudah tidak berlaku", found.press(OWNER, f"fq:{token(reply)}:y")[0][0].text)

    def test_unsure_other_or_failed_readings_ask_with_choices(self):
        for reading in ({"kind": "bukti_transfer", "title_text": "", "sure": False},
                        {"kind": "lainnya", "title_text": "", "sure": True}, None, ["x"]):
            found = service()
            _, reply = found.guess(OWNER, reading)
            self.assertNotIn("✅ Ya", labels(reply), reading)
            self.assertIn("Maksud Anda foto ini apa?", reply.text)
            self.assertEqual(len([l for l in labels(reply) if "Batal" not in l]), len(KINDS))
        found = service()
        _, reply = found.guess(OWNER, {"kind": "bukti_transfer", "title_text": "", "sure": False})
        self.assertIn("sepertinya bukti transfer, tapi belum yakin", reply.text)
        replies, _, caption = found.press(OWNER, f"fq:{token(reply)}:y")
        self.assertIsNone(caption)  # no guess to accept: the choices again
        self.assertIn("Pilih jenisnya dulu", replies[0].text)
        self.assertEqual(found.press(OWNER, f"fq:{token(reply)}:tf")[2], "bukti transfer")

    def test_ubah_then_choose_and_batal(self):
        found = service()
        _, reply = found.guess(OWNER, {"kind": "po", "title_text": "PO", "sure": True})
        t = token(reply)
        replies, used, caption = found.press(OWNER, f"fq:{t}:u")
        self.assertIn("Pilih jenis foto yang benar", replies[0].text)
        self.assertEqual((used, caption), (None, None))
        self.assertEqual(found.press(OWNER, f"fq:{t}:nota")[2], "baca nota")
        _, reply = found.guess(OWNER, {"kind": "po", "title_text": "PO", "sure": True})
        replies, used, caption = found.press(OWNER, f"fq:{token(reply)}:b")
        self.assertIn("Dibatalkan", replies[0].text)
        self.assertIsNone(caption)

    def test_a_bank_statement_photo_is_never_read(self):
        found = service()
        _, reply = found.guess(OWNER, {"kind": "mutasi_bank", "title_text": "MUTASI", "sure": True})
        replies, _, caption = found.press(OWNER, f"fq:{token(reply)}:y")
        self.assertIsNone(caption)
        self.assertEqual(replies[0].text, STATEMENT_ANSWER)

    def test_only_the_sender_and_members(self):
        found = service()
        self.assertTrue(found.authorized(OWNER))
        self.assertTrue(found.authorized(KARYAWAN))
        self.assertFalse(found.authorized(STRANGER))
        self.assertFalse(found.authorized(Actor(42, -1, "group", False)))
        _, reply = found.guess(OWNER, {"kind": "po", "title_text": "", "sure": True})
        self.assertIn("sudah tidak berlaku", found.press(KARYAWAN, f"fq:{token(reply)}:y")[0][0].text)

    def test_callbacks_and_schema(self):
        self.assertTrue(is_callback("fq:0123456789ab:y"))
        self.assertTrue(is_callback("fq:0123456789ab:mutasi"))
        self.assertFalse(is_callback("fq:0123456789ab:x"))
        self.assertFalse(is_callback("fbt:0123456789ab:y"))
        # The model only names a kind: it is never asked for names, amounts or numbers.
        self.assertEqual(set(PHOTO_KIND_SCHEMA["properties"]), {"kind", "title_text", "sure"})


if __name__ == "__main__":
    unittest.main()
