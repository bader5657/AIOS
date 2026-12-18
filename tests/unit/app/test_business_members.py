from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import unittest

from core.app.business_members import (
    DENIED, MAX_PENDING, WEB_ID_BASE, WELCOME, BusinessMembers, Reply, clean_name, command_kind, pending_buttons,
    web_only,
)
from core.app.customer_registration import Actor

OWNER = Actor(42, 42, "private", False)
WORKER = Actor(7, 7, "private", False)
START = datetime(2026, 12, 5, 9, 0, tzinfo=timezone.utc)


class FakeTransactions:
    def __init__(self, owner=(42, True)):
        self.owner_row = owner
        self.rows = {}
        self.events = []
        self.now = START
        self.opened = 0

    @contextmanager
    def __call__(self):
        self.opened += 1
        yield self

    def owner(self):
        return self.owner_row

    def clock(self):
        return self.now

    def member(self, user_id):
        row = self.rows.get(user_id)
        return None if row is None else dict(row)

    def members(self):
        rows = [r for r in self.rows.values() if r["status"] in ("pending", "active")]
        return sorted(rows, key=lambda r: (r["status"] == "active", r["display_name"].lower()))

    def pending_count(self):
        return sum(1 for r in self.rows.values() if r["status"] == "pending")

    def save_request(self, user_id, name):
        number = self.rows[user_id]["request_no"] + 1 if user_id in self.rows else 1
        self.rows[user_id] = dict(telegram_user_id=user_id, display_name=name, role=None,
                                  status="pending", requested_at=self.now, decided_at=None,
                                  request_no=number)
        return number

    def decide(self, user_id, status, role):
        self.rows[user_id].update(status=status, role=role, decided_at=self.now)

    def event(self, user_id, action, role, actor_id):
        self.events.append((user_id, action, role, actor_id))


class BusinessMembersTests(unittest.TestCase):
    def setUp(self):
        self.tx = FakeTransactions()
        self.app = BusinessMembers(self.tx)

    def request(self, actor=WORKER, name="Budi (@budi)"):
        return self.app.handle(actor, "daftar", name)

    def test_only_its_own_commands(self):
        self.assertEqual(command_kind("  Daftar "), "request")
        self.assertEqual(command_kind("PENGGUNA"), "list")
        self.assertEqual(command_kind("daftar   pengguna"), "list")
        for text in ("halo", "daftar barang", "catat pelanggan", None, 5):
            self.assertIsNone(command_kind(text))
        self.assertIsNone(self.app.handle(WORKER, "halo"))
        self.assertIsNone(self.app.decide(OWNER, "bm:" + "a" * 48))
        self.assertEqual(self.tx.opened, 0)

    def test_request_reaches_the_owner_with_buttons(self):
        replies = self.request()
        self.assertEqual(replies[0], Reply(7, "Permintaan akses sudah dikirim ke Owner. Tunggu persetujuannya."))
        self.assertEqual(replies[1].chat_id, 42)
        self.assertIn("Budi (@budi)", replies[1].text)
        self.assertEqual(replies[1].buttons, pending_buttons(7, 1))
        self.assertEqual(self.tx.rows[7]["status"], "pending")
        self.assertEqual(self.tx.events, [(7, "request", None, 7)])

    def test_waiting_request_does_not_disturb_the_owner_again(self):
        self.request()
        replies = self.request()
        self.assertEqual([r.chat_id for r in replies], [7])
        self.assertIn("masih menunggu", replies[0].text)
        self.assertEqual(len(self.tx.events), 1)

    def test_owner_allows_as_karyawan_or_admin(self):
        for role, label in (("karyawan", "Karyawan"), ("admin", "Admin")):
            with self.subTest(role=role):
                self.tx.rows.clear()
                self.request()
                replies = self.app.decide(OWNER, f"pg:{role}:7:1")
                self.assertEqual(replies[0], Reply(42, f"Budi (@budi) sekarang terdaftar sebagai {label}."))
                self.assertEqual(replies[1], Reply(7, f"Akses Anda disetujui Owner. Anda terdaftar sebagai {label}.\n" + WELCOME))
                self.assertEqual((self.tx.rows[7]["status"], self.tx.rows[7]["role"]), ("active", role))
                self.assertEqual(self.tx.events[-1], (7, "approve", role, 42))
                self.assertIn(label, self.request()[0].text)  # already registered

    def test_a_second_press_changes_nothing(self):
        self.request()
        self.app.decide(OWNER, "pg:karyawan:7:1")
        replies = self.app.decide(OWNER, "pg:admin:7:1")
        self.assertEqual(replies, [Reply(42, "Budi (@budi): sudah terdaftar sebagai Karyawan. Tidak ada yang diubah.")])
        self.assertEqual(self.tx.rows[7]["role"], "karyawan")
        replies = self.app.decide(OWNER, "pg:tolak:7:1")
        self.assertIn("Tidak ada yang diubah", replies[0].text)

    def test_refuse_then_wait_a_day_to_ask_again(self):
        self.request()
        replies = self.app.decide(OWNER, "pg:tolak:7:1")
        self.assertEqual(replies, [Reply(42, "Permintaan Budi (@budi) ditolak."),
                                   Reply(7, "Permintaan akses Anda ditolak oleh Owner.")])
        self.tx.now += timedelta(hours=23)
        self.assertEqual([r.chat_id for r in self.request()], [7])
        self.assertIn("besok", self.request()[0].text)
        self.tx.now += timedelta(hours=1)
        replies = self.request()
        self.assertEqual([r.chat_id for r in replies], [7, 42])
        self.assertEqual(replies[1].buttons, pending_buttons(7, 2))

    def test_buttons_from_an_earlier_request_do_nothing(self):
        self.request()
        self.app.decide(OWNER, "pg:tolak:7:1")
        self.tx.now += timedelta(days=2)
        self.request()
        for data in ("pg:admin:7:1", "pg:tolak:7:1", "pg:karyawan:7:1"):
            self.assertEqual(self.app.decide(OWNER, data)[0].text,
                             "Tombol ini sudah tidak berlaku. Ketik pengguna untuk melihat keadaan terbaru.")
        self.assertEqual(self.tx.rows[7]["status"], "pending")
        self.assertEqual(len(self.app.decide(OWNER, "pg:admin:7:2")), 2)
        self.assertIn("tidak berlaku", self.app.decide(OWNER, "pg:cabut:7:1")[0].text)
        self.assertEqual(self.tx.rows[7]["status"], "active")

    def test_revoke_only_active_members(self):
        self.request()
        self.assertIn("Tidak ada yang diubah", self.app.decide(OWNER, "pg:cabut:7:1")[0].text)
        self.app.decide(OWNER, "pg:admin:7:1")
        replies = self.app.decide(OWNER, "pg:cabut:7:1")
        self.assertEqual(replies, [Reply(42, "Akses Budi (@budi) sudah dicabut."),
                                   Reply(7, "Akses Anda ke AIOS sudah dicabut oleh Owner.")])
        self.assertEqual((self.tx.rows[7]["status"], self.tx.rows[7]["role"]), ("revoked", "admin"))
        self.assertEqual(self.tx.events[-1], (7, "revoke", "admin", 42))
        self.assertIn("besok", self.request()[0].text)

    def test_only_the_active_owner_decides_and_lists(self):
        self.request()
        other = Actor(8, 8, "private", False)
        self.assertEqual(self.app.decide(other, "pg:admin:7:1"), [Reply(8, "Akses ditolak.")])
        self.assertEqual(self.app.decide(WORKER, "pg:admin:7:1"), [Reply(7, "Akses ditolak.")])
        self.assertEqual(self.app.handle(WORKER, "pengguna"), [Reply(7, "Akses ditolak.")])
        self.tx.owner_row = (42, False)
        self.assertEqual(self.app.decide(OWNER, "pg:admin:7:1"), [Reply(42, "Akses ditolak.")])
        self.assertEqual(self.tx.rows[7]["status"], "pending")
        self.assertIn("Hubungi Owner", self.request(Actor(9, 9, "private", False))[0].text)

    def test_group_chats_bots_and_unknown_people_are_refused(self):
        group = Actor(7, -100, "group", False)
        self.assertEqual(self.app.handle(group, "daftar"), [Reply(-100, "Pendaftaran hanya lewat chat pribadi dengan bot.")])
        self.assertEqual(self.app.decide(Actor(42, -100, "group", False), "pg:admin:7:1"), [Reply(-100, "Akses ditolak.")])
        self.assertEqual(self.app.handle(Actor(7, 7, "private", True), "daftar")[0].chat_id, 7)
        self.assertEqual(self.tx.rows, {})
        self.assertEqual(self.app.decide(OWNER, "pg:admin:999:1"), [Reply(42, "Pengguna tidak ditemukan.")])

    def test_owner_does_not_register(self):
        replies = self.request(OWNER)
        self.assertEqual(len(replies), 1)
        self.assertIn("Anda adalah Owner", replies[0].text)
        self.assertEqual(self.tx.rows, {})

    def test_too_many_waiting_requests_stop_new_ones(self):
        for user_id in range(100, 100 + MAX_PENDING):
            self.request(Actor(user_id, user_id, "private", False))
        replies = self.request()
        self.assertEqual([r.chat_id for r in replies], [7])
        self.assertIn("Coba lagi nanti", replies[0].text)

    def test_owner_list_shows_waiting_and_active_with_buttons(self):
        self.assertIn("Belum ada pengguna lain", self.app.handle(OWNER, "pengguna")[0].text)
        self.request()
        self.request(Actor(8, 8, "private", False), "Ani")
        self.app.decide(OWNER, "pg:karyawan:8:1")
        replies = self.app.handle(OWNER, "pengguna")
        self.assertEqual(replies[0], Reply(42, "Pengguna AIOS: 1 aktif, 1 menunggu."))
        self.assertEqual(replies[1], Reply(42, "Budi (@budi) — menunggu persetujuan", pending_buttons(7, 1)))
        self.assertEqual(replies[2], Reply(42, "Ani — Karyawan", (("🚫 Cabut akses", "pg:cabut:8:1"),)))

    def test_names_are_cleaned_and_bounded(self):
        self.assertEqual(clean_name("  Budi\n‮X\x00  "), "Budi X")
        self.assertEqual(clean_name(""), "Tanpa nama")
        self.assertEqual(clean_name(None), "Tanpa nama")
        self.assertEqual(len(clean_name("x" * 200)), 80)

    def test_callback_data_fits_telegram(self):
        for label, data in pending_buttons(2**63 - 1, 2**31 - 1):
            self.assertLessEqual(len(data.encode()), 64)
        for data in ("pg:admin:0:1", "pg:admin:-1", "pg:hapus:7", "pg:admin:7x", "pg:admin:" + "9" * 20,
                     "pg:admin:" + str(2**63) + ":1", "pg:admin:7", "pg:admin:7:0",
                     "pg:admin:7:" + str(2**31)):
            self.assertIsNone(self.app.decide(OWNER, data))


class WebPeopleTests(unittest.TestCase):
    def setUp(self):
        self.tx = FakeTransactions()
        self.app = BusinessMembers(self.tx)

    def test_the_owner_adds_someone_without_telegram(self):
        user_id, problem = self.app.add_web_person(42, "  Karyawan  Uji ", "karyawan")
        self.assertIsNone(problem)
        self.assertTrue(web_only(user_id))
        self.assertFalse(web_only(7) or web_only(2 ** 52))
        self.assertLess(user_id, 2 ** 63)
        row = self.tx.member(user_id)
        self.assertEqual((row["display_name"], row["status"], row["role"]), ("Karyawan Uji", "active", "karyawan"))
        self.assertEqual(self.tx.events, [(user_id, "request", None, 42), (user_id, "approve", "karyawan", 42)])

    def test_only_the_owner_and_only_admin_or_karyawan(self):
        self.assertEqual(self.app.add_web_person(7, "Uji", "admin"), (None, DENIED))
        self.assertIsNotNone(self.app.add_web_person(42, "Uji", "owner")[1])
        self.assertIsNotNone(self.app.add_web_person(42, "", "admin")[1])
        self.assertEqual(self.tx.rows, {})

    def test_revoke(self):
        user_id, _ = self.app.add_web_person(42, "Admin Uji", "admin")
        self.assertEqual(self.app.revoke(7, user_id), DENIED)
        self.assertIsNone(self.app.revoke(42, user_id))
        self.assertEqual(self.tx.member(user_id)["status"], "revoked")
        self.assertIsNotNone(self.app.revoke(42, user_id))  # Already out.
        self.assertGreaterEqual(user_id, WEB_ID_BASE)


if __name__ == "__main__":
    unittest.main()
