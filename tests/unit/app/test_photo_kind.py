"""Pengenal jenis foto (rencana Q1). No real data here."""
from contextlib import contextmanager
import unittest

from core.app.business_members import DENIED
from core.app.customer_registration import Actor
from core.app.photo_kind import (
    INTENT_SECONDS, KINDS, MAX_CHOICES, PHOTO_KIND_SCHEMA, STATEMENT_ANSWER, PhotoKinds, is_callback,
)

OWNER = Actor(42, 42, "private", False)
KARYAWAN = Actor(7, 7, "private", False)
STRANGER = Actor(99, 99, "private", False)


class FakeTx:
    def owner(self):
        return (42, True)

    def active_member(self, user_id):
        return {7: ("karyawan", "Karyawan Uji")}.get(user_id)


def service(clock=lambda: 0.0, tx=None):
    @contextmanager
    def transactions():
        yield tx or FakeTx()
    return PhotoKinds(transactions, clock=clock)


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
        # A surat jalan is not read at once: Maksud Anda comes first, and the photo stays kept.
        self.assertEqual((used, caption), (None, None))
        self.assertTrue(replies[0].text.startswith("🧠 Maksud Anda:\nbarang masuk\n"))
        self.assertEqual(labels(replies[0]), ["✅ Jalankan", "❌ Batal"])
        self.assertEqual(found.press(OWNER, replies[0].buttons[0][0][1]), ([], token(reply), "barang masuk"))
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
        replies, used, caption = found.press(OWNER, f"fq:{t}:nota")
        self.assertEqual((used, caption), (None, None))
        self.assertIn("Maksud Anda yang mana?", replies[0].text)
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



class MaksudAndaTests(unittest.TestCase):
    """Rencana Q2: after the kind is confirmed, Maksud Anda with Jalankan / Batal."""

    def confirmed(self, found, kind, actor=OWNER):
        _, reply = found.guess(actor, {"kind": kind, "title_text": "", "sure": True})
        replies, used, caption = found.press(actor, f"fq:{token(reply)}:y")
        return token(reply), replies, used, caption

    def test_a_clear_intent_shows_maksud_anda_then_runs_the_existing_caption(self):
        for kind, caption in (("surat_jalan", "barang masuk"), ("po", "catat po")):
            found = service()
            photo, replies, used, run = self.confirmed(found, kind)
            self.assertEqual((used, run), (None, None))
            reply = replies[0]
            self.assertTrue(reply.text.startswith(f"🧠 Maksud Anda:\n{caption}\n"), reply.text)
            self.assertIn("berlaku 10 menit", reply.text)
            self.assertEqual(labels(reply), ["✅ Jalankan", "❌ Batal"])
            jalankan = reply.buttons[0][0][1]
            self.assertTrue(is_callback(jalankan))
            self.assertEqual(found.press(OWNER, jalankan), ([], photo, caption))
            # Once only.
            again, used, run = found.press(OWNER, jalankan)
            self.assertIn("sudah tidak berlaku", again[0].text)
            self.assertEqual((used, run), (None, None))

    def test_an_unclear_intent_asks_with_at_most_four_buttons(self):
        found = service()
        photo, replies, _, _ = self.confirmed(found, "nota_penjualan")
        reply = replies[0]
        self.assertIn("Maksud Anda yang mana?", reply.text)
        self.assertNotIn("✅ Jalankan", labels(reply))  # no guess: the person chooses
        self.assertLessEqual(len(labels(reply)), MAX_CHOICES)
        self.assertEqual(labels(reply)[-1], "❌ Batal")
        self.assertEqual(found.press(OWNER, reply.buttons[1][0][1]), ([], photo, "jual langsung"))
        found = service()
        photo, replies, _, _ = self.confirmed(found, "nota_penjualan")
        self.assertEqual(found.press(OWNER, replies[0].buttons[0][0][1]), ([], photo, "baca nota"))

    def test_a_kind_chosen_from_the_list_also_gets_maksud_anda(self):
        found = service()
        _, reply = found.guess(OWNER, None)
        replies, used, caption = found.press(OWNER, f"fq:{token(reply)}:po")
        self.assertEqual((used, caption), (None, None))
        self.assertTrue(replies[0].text.startswith("🧠 Maksud Anda:\ncatat po"))

    def test_transfer_and_statement_get_no_jalankan(self):
        found = service()
        _, replies, used, caption = self.confirmed(found, "bukti_transfer")
        self.assertEqual((replies, caption), ([], "bukti transfer"))  # the Q1 path, unchanged
        self.assertIsNotNone(used)
        _, replies, _, caption = self.confirmed(found, "mutasi_bank")
        self.assertIsNone(caption)
        self.assertEqual([r.text for r in replies], [STATEMENT_ANSWER])
        self.assertEqual(replies[0].buttons, ())

    def test_batal_records_nothing_and_drops_the_photo(self):
        found = service()
        photo, replies, _, _ = self.confirmed(found, "surat_jalan")
        batal = replies[0].buttons[0][1][1]
        replies, used, caption = found.press(OWNER, batal)
        self.assertIn("Dibatalkan", replies[0].text)
        self.assertEqual((used, caption), (photo, None))
        self.assertIn("sudah tidak berlaku", found.press(OWNER, batal)[0][0].text)

    def test_ten_minutes_only(self):
        now = [0.0]
        found = service(clock=lambda: now[0])
        _, replies, _, _ = self.confirmed(found, "surat_jalan")
        now[0] = INTENT_SECONDS + 1
        replies, used, caption = found.press(OWNER, replies[0].buttons[0][0][1])
        self.assertIn("lebih dari 10 menit", replies[0].text)
        self.assertEqual((used, caption), (None, None))

    def test_only_the_sender_and_the_role_is_checked_again(self):
        found = service()
        _, replies, _, _ = self.confirmed(found, "surat_jalan")
        jalankan = replies[0].buttons[0][0][1]
        for other in (KARYAWAN, Actor(42, 43, "private", False)):
            self.assertIn("sudah tidak berlaku", found.press(other, jalankan)[0][0].text)
        self.assertEqual(found.press(OWNER, jalankan)[2], "barang masuk")  # still the sender's
        # A member removed after the photo was sent is refused when pressing.
        tx = FakeTx()
        found = service(tx=tx)
        _, replies, _, _ = self.confirmed(found, "surat_jalan", KARYAWAN)
        tx.active_member = lambda user_id: None
        replies, used, caption = found.press(KARYAWAN, replies[0].buttons[0][0][1])
        self.assertEqual(replies[0].text, DENIED)
        self.assertIsNone(caption)

    def test_intent_callbacks(self):
        self.assertTrue(is_callback("fm:0123456789abcdef:0"))
        self.assertTrue(is_callback("fm:0123456789abcdef:x"))
        self.assertFalse(is_callback("fm:0123456789abcdef:y"))
        self.assertFalse(is_callback("fm:0123456789ab:0"))
        found = service()
        self.assertIn("sudah tidak berlaku", found.press(OWNER, "fm:0123456789abcdef:0")[0][0].text)


if __name__ == "__main__":
    unittest.main()
