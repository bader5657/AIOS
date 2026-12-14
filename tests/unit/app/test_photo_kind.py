"""Pengenal jenis foto (rencana Q1a). Test data only: no real paper, names or amounts."""
from contextlib import contextmanager, redirect_stdout
import io
import re
import unittest

from core.app.business_members import DENIED
from core.app.customer_registration import Actor
from core.app.photo_kind import (ASK, BUSY, COMMANDS, FAILED, KINDS, MAX_CHOICES, NEXT, RECOMMEND, STALE,
                                 PhotoKinds, decide, kind_buttons, title_kinds)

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


class RecommendationTests(unittest.TestCase):
    """Rencana Q2: rekomendasi dari hasil baca."""

    def setUp(self):
        self.now = [1000.0]

        @contextmanager
        def transactions():
            yield FakeTx()

        self.kinds = lambda answer: PhotoKinds(transactions, FakeReader(answer), clock=lambda: self.now[0])

    def guess(self, answer, photo="foto-uji"):
        kinds = self.kinds(answer)
        with redirect_stdout(io.StringIO()):
            reply = kinds.recognize(OWNER, IMAGE, photo).replies[0]
        return kinds, reply

    def test_a_clear_kind_is_recommended_with_jalankan_and_batal(self):
        for kind, command in (("surat_jalan", "barang masuk"), ("po", "catat po")):
            kinds, reply = self.guess({"judul": "", "jenis": kind, "yakin": True})
            ya, _ = tokens(reply)
            shown = kinds.press(OWNER, ya).replies[0]
            self.assertTrue(shown.text.startswith("🧠 Maksud Anda:\n" + command), shown.text)
            self.assertIn("Simpan / Batal", shown.text)
            self.assertEqual([label for label, _ in shown.buttons], ["✅ Jalankan", "❌ Batal"])
            run, _ = tokens(shown)
            outcome = kinds.press(OWNER, run)
            self.assertEqual((outcome.run, outcome.photo, outcome.replies), (command, "foto-uji", ()))
            self.assertEqual(kinds.press(OWNER, run).replies[0].text, STALE)  # used once

    def test_batal_runs_nothing(self):
        kinds, reply = self.guess({"judul": "", "jenis": "surat_jalan", "yakin": True})
        shown = kinds.press(OWNER, tokens(reply)[0]).replies[0]
        _, cancel = tokens(shown)
        outcome = kinds.press(OWNER, cancel)
        self.assertIsNone(outcome.run)
        self.assertIn("tidak ada yang dicatat", outcome.replies[0].text)

    def test_an_unclear_intent_asks_with_at_most_four_choices(self):
        kinds, reply = self.guess({"judul": "NOTA", "jenis": "nota", "yakin": True})
        shown = kinds.press(OWNER, tokens(reply)[0]).replies[0]
        self.assertIn("Maksud Anda yang mana?", shown.text)
        self.assertLessEqual(len(tokens(shown)), MAX_CHOICES)
        self.assertEqual(tokens(shown)[-1].split(":")[1], "batal")
        self.assertEqual(kinds.press(OWNER, tokens(shown)[1]).run, "jual langsung")
        # Not sure what the photo is, then "tidak jelas" from the list: ask, never guess.
        kinds, reply = self.guess({"judul": "", "jenis": "tidak_jelas", "yakin": False})
        unclear = [data for data in tokens(reply) if data.endswith(":tidak_jelas")][0]
        shown = kinds.press(OWNER, unclear).replies[0]
        self.assertLessEqual(len(tokens(shown)), MAX_CHOICES)
        self.assertEqual(kinds.press(OWNER, tokens(shown)[0]).run, "barang masuk")

    def test_money_kinds_get_no_jalankan(self):
        for kind in ("bukti_transfer", "mutasi"):
            kinds, reply = self.guess({"judul": "", "jenis": kind, "yakin": True})
            shown = kinds.press(OWNER, tokens(reply)[0]).replies[0]
            self.assertEqual(shown.buttons, ())
            self.assertIn("tidak ada yang dicatat", shown.text)

    def test_jalankan_needs_ya_first_and_the_same_person(self):
        kinds, reply = self.guess({"judul": "", "jenis": "po", "yakin": True})
        token = tokens(reply)[0].split(":")[2]
        self.assertEqual(kinds.press(OWNER, f"fj:jalan:{token}:0").replies[0].text, STALE)
        shown = kinds.press(OWNER, tokens(reply)[0]).replies[0]
        run, _ = tokens(shown)
        self.assertEqual(kinds.press(ADMIN, run).replies[0].text, STALE)
        self.assertEqual(kinds.press(OWNER, run.replace(":0", ":3")).replies[0].text, STALE)
        self.now[0] += 601
        self.assertEqual(kinds.press(OWNER, run).replies[0].text, STALE)

    def test_only_existing_commands_are_recommended(self):
        from core.app.goods_receipt_form import input_kind as goods_kind
        from core.app.purchase_order import input_kind as po_kind
        from core.app.sales import photo_kind as sales_kind
        for command in COMMANDS:
            self.assertTrue(goods_kind(command) == "start" or po_kind(command) == "start"
                            or sales_kind(command) is not None, command)
        for options in RECOMMEND.values():
            self.assertLess(len(options), MAX_CHOICES)  # room for Batal
