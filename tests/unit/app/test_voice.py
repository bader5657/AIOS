import threading
import unittest
from contextlib import contextmanager

from core.app.customer_registration import Actor
from core.app.voice import (MAX_BYTES, ONLY_DECIDERS, TOO_LARGE, UNREADABLE, Voice, VoiceError, clean)


class FakeTx:
    def owner(self):
        return (42, True)

    def active_member(self, user_id):
        return {7: ("karyawan", "Karyawan Uji"), 8: ("admin", "Admin Uji")}.get(user_id)


@contextmanager
def transactions():
    yield FakeTx()


def actor(user_id):
    return Actor(user_id, user_id, "private", False)


class VoiceTests(unittest.TestCase):
    def test_heard_text_becomes_a_typed_line(self):
        self.assertEqual(clean("  Catat pengeluaran 50 ribu\n untuk bensin. "), "Catat pengeluaran 50 ribu untuk bensin")
        self.assertEqual(clean("Stok."), "Stok")
        self.assertEqual(clean("Stok kardus hari ini berapa?"), "Stok kardus hari ini berapa?")
        self.assertEqual(clean(None), "")
        self.assertEqual(len(clean("kata " * 300)), 500)

    def test_only_owner_and_admins_may_speak_commands(self):
        voice = Voice(transactions, lambda data: "stok")
        self.assertIsNone(voice.allowed(actor(42)))
        self.assertIsNone(voice.allowed(actor(8)))
        self.assertEqual(voice.allowed(actor(7)), ONLY_DECIDERS)
        self.assertEqual(voice.allowed(actor(9)), "Akses ditolak.")
        self.assertEqual(voice.allowed(Actor(42, -100, "group", False)), "Akses ditolak.")

    def test_hearing_uses_the_engine_one_at_a_time(self):
        inside, most = [0], [0]
        lock = threading.Lock()

        def engine(data):
            with lock:
                inside[0] += 1
                most[0] = max(most[0], inside[0])
            with lock:
                inside[0] -= 1
            return " Sisa po. "

        voice = Voice(transactions, engine)
        threads = [threading.Thread(target=voice.hear, args=(b"OggS",)) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(most[0], 1)
        self.assertEqual(voice.hear(b"OggS"), "Sisa po")

    def test_empty_or_large_sound_is_refused_before_the_engine(self):
        voice = Voice(transactions, lambda data: self.fail("engine must not run"))
        with self.assertRaises(VoiceError) as caught:
            voice.hear(b"")
        self.assertEqual(str(caught.exception), UNREADABLE)
        with self.assertRaises(VoiceError) as caught:
            voice.hear(b"0" * (MAX_BYTES + 1))
        self.assertEqual(str(caught.exception), TOO_LARGE)


if __name__ == "__main__":
    unittest.main()
