"""Pengenal jenis foto (rencana Q1a). Test data only: no real paper, names or amounts."""
from contextlib import contextmanager, redirect_stdout
import io
import re
import unittest

from core.app.business_members import DENIED
from core.app.customer_registration import Actor
from core.app.photo_kind import (ASK, BUSY, FAILED, KINDS, NEXT, STALE, PhotoKinds, decide, kind_buttons,
                                 title_kinds)

OWNER = Actor(42, 42, "private", False)
ADMIN = Actor(8, 8, "private", False)
KARYAWAN = Actor(7, 7, "private", False)
IMAGE = b"gambar-uji"


class FakeTx:
    def owner(self):
        return (42, True)

    def active_member(self, user_id):
        return {7: ("karyawan", "Uji Satu"), 8: ("admin", "Uji Dua")}.get(user_id)


class FakeReader:
    def __init__(self, answer):
        self.answer, self.seen = answer, []

    def read(self, image):
        self.seen.append(image)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def tokens(reply):
    return [data for row in reply.buttons for _, data in (row if isinstance(row[0], tuple) else (row,))]


class PhotoKindTests(unittest.TestCase):
    def setUp(self):
        self.now = [1000.0]

        @contextmanager
        def transactions():
            yield FakeTx()

        self.transactions = transactions

    def kinds(self, answer):
        reader = FakeReader(answer)
        return PhotoKinds(self.transactions, reader, clock=lambda: self.now[0]), reader

    def recognize(self, kinds, actor=OWNER):
        with redirect_stdout(io.StringIO()) as journal:
            outcome = kinds.recognize(actor, IMAGE)
        self.journal = journal.getvalue()
        return outcome.replies[0]

    def test_a_sure_guess_is_shown_with_ya_and_ubah(self):
        kinds, reader = self.kinds({"judul": "SURAT JALAN", "jenis": "surat_jalan", "yakin": True})
        reply = self.recognize(kinds)
        self.assertEqual(reader.seen, [IMAGE])
        self.assertIn("Ini surat jalan", reply.text)
        self.assertIn("tidak ada yang disimpan", reply.text)
        labels = [label for label, _ in reply.buttons]
        self.assertEqual(labels, ["✅ Ya", "✏️ Ubah"])
        self.assertTrue(all(len(data) <= 64 for data in tokens(reply)))
        # The journal has the time only: never the kind, the title or the photo.
        self.assertNotIn("surat", self.journal.lower())

    def test_ya_points_to_the_existing_reader_and_is_used_once(self):
        kinds, _ = self.kinds({"judul": "", "jenis": "po", "yakin": True})
        ya, _ = tokens(self.recognize(kinds))
        reply = kinds.press(OWNER, ya).replies[0]
        self.assertIn("catat po", reply.text)
        self.assertEqual(kinds.press(OWNER, ya).replies[0].text, STALE)

    def test_ubah_shows_every_kind_then_the_choice_answers(self):
        kinds, _ = self.kinds({"judul": "NOTA", "jenis": "nota", "yakin": True})
        _, ubah = tokens(self.recognize(kinds))
        listed = kinds.press(OWNER, ubah).replies[0]
        choices = tokens(listed)
        self.assertEqual([data.rsplit(":", 1)[1] for data in choices], list(KINDS))
        picked = kinds.press(OWNER, choices[0]).replies[0]
        self.assertIn("barang masuk", picked.text)
        self.assertEqual(kinds.press(OWNER, choices[1]).replies[0].text, STALE)

    def test_unsure_asks_with_the_list_and_never_guesses(self):
        for answer in ({"judul": "", "jenis": "nota", "yakin": False},
                       {"judul": "", "jenis": "tidak_jelas", "yakin": True},
                       {"judul": "SURAT JALAN", "jenis": "nota", "yakin": True},  # title says otherwise
                       {"judul": "", "jenis": "kuitansi", "yakin": True},  # not a kind
                       "bukan json", None):
            kinds, _ = self.kinds(answer)
            reply = self.recognize(kinds)
            self.assertEqual(reply.text, ASK, answer)
            self.assertEqual(len(tokens(reply)), len(KINDS))
            # [Ya] is never offered for an unsure guess.
            token = tokens(reply)[0].split(":")[2]
            self.assertEqual(kinds.press(OWNER, f"fj:ya:{token}").replies[0].text, STALE)

    def test_money_kinds_store_nothing_and_say_so(self):
        for kind in ("bukti_transfer", "mutasi"):
            kinds, _ = self.kinds({"judul": "", "jenis": kind, "yakin": True})
            ya, _ = tokens(self.recognize(kinds))
            text = kinds.press(OWNER, ya).replies[0].text
            self.assertIn("tidak ada yang dicatat", text)

    def test_only_owner_and_admin(self):
        kinds, _ = self.kinds({"judul": "", "jenis": "po", "yakin": True})
        self.assertIsNone(kinds.allowed(OWNER))
        self.assertIsNone(kinds.allowed(ADMIN))
        self.assertEqual(kinds.allowed(KARYAWAN), DENIED)
        self.assertEqual(kinds.allowed(Actor(9, 9, "private", False)), DENIED)
        self.assertEqual(kinds.allowed(Actor(42, -5, "group", False)), DENIED)

    def test_buttons_belong_to_the_person_and_expire(self):
        kinds, _ = self.kinds({"judul": "", "jenis": "po", "yakin": True})
        ya, _ = tokens(self.recognize(kinds))
        self.assertEqual(kinds.press(ADMIN, ya).replies[0].text, STALE)
        self.now[0] += 601
        self.assertEqual(kinds.press(OWNER, ya).replies[0].text, STALE)
        self.assertIsNone(kinds.press(OWNER, "ob:jalan:0123456789abcdef"))
        self.assertIsNone(kinds.press(OWNER, "fj:pilih:0123456789abcdef:rahasia"))

    def test_a_failed_local_ai_says_so_without_details(self):
        kinds, _ = self.kinds(RuntimeError("http://10.0.0.5 secret"))
        reply = self.recognize(kinds)
        self.assertEqual(reply.text, FAILED)
        self.assertNotIn("secret", self.journal)
        self.assertNotIn("10.0.0.5", self.journal)

    def test_one_photo_at_a_time(self):
        kinds, _ = self.kinds({"judul": "", "jenis": "po", "yakin": True})
        kinds._looking.acquire()
        self.assertEqual(self.recognize(kinds).text, BUSY)

    def test_titles(self):
        self.assertEqual(title_kinds("SURAT JALAN"), {"surat_jalan"})
        self.assertEqual(title_kinds("Purchase Order"), {"po"})
        self.assertEqual(title_kinds("Transfer Berhasil"), {"bukti_transfer"})
        self.assertEqual(title_kinds("Mutasi Rekening"), {"mutasi"})
        self.assertEqual(title_kinds("NOTA"), {"nota"})
        self.assertEqual(title_kinds(""), set())
        self.assertEqual(decide({"judul": "Mutasi Rekening", "jenis": "mutasi", "yakin": True}), ("mutasi", True))
        self.assertEqual(decide({"judul": "SURAT JALAN / NOTA", "jenis": "nota", "yakin": True}), ("nota", False))
        self.assertTrue(re.fullmatch(r"fj:pilih:[0-9a-f]{16}:surat_jalan", tokens(
            type("R", (), {"buttons": kind_buttons("0123456789abcdef")})())[0]))

    def test_every_kind_has_a_next_step(self):
        self.assertEqual(set(NEXT), set(KINDS))


if __name__ == "__main__":
    unittest.main()
