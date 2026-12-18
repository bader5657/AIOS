import unittest
from contextlib import contextmanager

from core.app.customer_registration import Actor
from core.app.web_login import (DENIED, LINK_SECONDS, LOCKED, NO_ADDRESS, NOT_READY, SESSION_SECONDS, WRONG,
                                WebLogin, check_password, command_kind, hash_password, password_problem)

OWNER, ADMIN, WORKER, STRANGER = 101, 202, 303, 404


class Store:
    def __init__(self, ready=True):
        self.ready = ready
        self.members = {ADMIN: ("admin", "Admin Uji"), WORKER: ("karyawan", "Karyawan Uji")}
        self.accounts = {}  # user_id -> [username, hash, must_change, failed, locked]
        self.sessions = {}  # token_hash -> (user_id, csrf)


class FakeTx:
    def __init__(self, store):
        self.s = store

    def owner(self):
        return (OWNER, True)

    def active_member(self, user_id):
        return self.s.members.get(user_id)

    def web_accounts_ready(self):
        return self.s.ready

    def web_people(self):
        return [(OWNER, "owner", "Owner")] + [(user, role, name) for user, (role, name) in self.s.members.items()]

    def web_account(self, user_id=None, username=None):
        for user, (name, stored, must, failed, locked) in self.s.accounts.items():
            if (username is None and user == user_id) or (username is not None and name == username):
                return (user, name, stored, must, failed, locked)
        return None

    def username_taken(self, username, user_id):
        return any(name == username and user != user_id for user, (name, *_) in self.s.accounts.items())

    def save_web_account(self, user_id, username, password_hash, must_change, actor_reference):
        self.s.accounts[user_id] = [username, password_hash, must_change, 0, False]
        for token in [token for token, (user, _) in self.s.sessions.items() if user == user_id]:
            del self.s.sessions[token]

    def web_login_failed(self, user_id, lock_after, lock_minutes):
        account = self.s.accounts[user_id]
        account[3] += 1
        account[4] = account[3] >= lock_after

    def web_login_passed(self, user_id):
        self.s.accounts[user_id][3:5] = [0, False]

    def add_web_session(self, token_hash, user_id, csrf, seconds):
        self.s.sessions[token_hash] = (user_id, csrf)

    def web_session(self, token_hash):
        found = self.s.sessions.get(token_hash)
        return None if found is None else (found[0], found[1], self.s.accounts[found[0]][2])

    def end_web_session(self, token_hash):
        self.s.sessions.pop(token_hash, None)


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def private(user_id):
    return Actor(user_id, user_id, "private", False)


class WebLoginTests(unittest.TestCase):
    def setUp(self):
        self.store = Store()
        self.clock = Clock()

        open_now = []

        @contextmanager
        def transactions():
            # Like the database: one lock per transaction, so a second one while the first is open would
            # wait forever. Here it fails at once.
            self.assertFalse(open_now, "a transaction inside a transaction waits for itself forever")
            open_now.append(True)
            try:
                yield FakeTx(self.store)
            finally:
                open_now.pop()

        self.transactions = transactions
        self.login = WebLogin(transactions, "https://aios.contoh.test/", self.clock)

    def token(self, user_id):
        (reply,) = self.login.handle(private(user_id), "web")
        return reply.text.split("/masuk?t=")[1].split()[0]

    def fresh_server(self):
        """The same database after a restart: nothing in memory."""
        return WebLogin(self.transactions, "https://aios.contoh.test/", self.clock)

    def test_commands(self):
        self.assertEqual(command_kind(" Buka  Web "), "link")
        self.assertIsNone(command_kind("website"))
        self.assertIsNone(self.login.handle(private(OWNER), "stok"))

    def test_everyone_on_the_business_gets_a_link_others_do_not(self):
        for user_id in (OWNER, ADMIN, WORKER):
            self.assertIn("https://aios.contoh.test/masuk?t=", self.login.handle(private(user_id), "web")[0].text)
        self.assertEqual([r.text for r in self.login.handle(private(STRANGER), "web")], [DENIED])
        self.assertEqual([r.text for r in self.login.handle(Actor(OWNER, -5, "group", False), "web")], [DENIED])

    def test_a_link_works_once_only_the_newest_and_expires(self):
        token = self.token(OWNER)
        session = self.login.redeem(token)
        self.assertEqual((session.user_id, session.role), (OWNER, "owner"))
        self.assertTrue(session.must_change)  # No account yet: choose one first.
        self.assertIsNone(self.login.redeem(token))
        first, second = self.token(ADMIN), self.token(ADMIN)
        self.assertIsNone(self.login.redeem(first))
        self.assertIsNotNone(self.login.redeem(second))
        late = self.token(ADMIN)
        self.clock.now += LINK_SECONDS + 1
        self.assertIsNone(self.login.redeem(late))

    def test_choose_an_account_then_sign_in_with_it_also_after_a_restart(self):
        session = self.login.redeem(self.token(OWNER))
        self.assertEqual(self.login.set_own(session, "Owner Uji!", "", "rahasia12", "rahasia12")[1][:13],
                         "Nama pengguna")
        self.assertIn("tidak sama", self.login.set_own(session, "owner", "", "rahasia12", "rahasia13")[1])
        self.assertIn("paling sedikit", self.login.set_own(session, "owner", "", "pendek", "pendek")[1])
        fresh, problem = self.login.set_own(session, " Owner ", "", "rahasia12", "rahasia12")
        self.assertIsNone(problem)
        self.assertTrue(fresh.stored)
        self.assertFalse(fresh.must_change)
        self.assertIsNone(self.login.session(session.sid))
        self.assertEqual(self.login.account(OWNER), ("owner", False))
        later = self.fresh_server()
        self.assertEqual(later.login("owner", "salah-sandi"), (None, WRONG))
        self.assertEqual(later.login("tidakada", "rahasia12"), (None, WRONG))
        signed, problem = later.login("OWNER", "rahasia12")
        self.assertIsNone(problem)
        self.assertEqual(self.fresh_server().session(signed.sid).user_id, OWNER)  # Kept over a restart.
        self.assertNotIn(signed.sid, self.store.sessions)  # Only its hash is stored.
        later.end(signed.sid)
        self.assertIsNone(self.fresh_server().session(signed.sid))
        # A link signs in to the existing account.
        again = self.login.redeem(self.token(OWNER))
        self.assertTrue(again.stored)
        self.assertFalse(again.must_change)
        # Changing a known password needs the current one.
        self.assertEqual(self.login.set_own(again, "owner", "salah", "baru12345", "baru12345")[1],
                         "Kata sandi sekarang salah.")
        self.assertIsNone(self.login.set_own(again, "owner", "rahasia12", "baru12345", "baru12345")[1])

    def test_five_wrong_passwords_lock_the_account(self):
        self.store.accounts[OWNER] = ["owner", hash_password("rahasia12"), False, 0, False]
        for _ in range(5):
            self.assertEqual(self.login.login("owner", "salah")[1], WRONG)
        self.assertEqual(self.login.login("owner", "rahasia12"), (None, LOCKED))

    def test_the_owner_gives_admins_and_karyawan_a_temporary_password(self):
        self.store.accounts[OWNER] = ["owner", hash_password("rahasia12"), False, 0, False]
        owner = self.login.login("owner", "rahasia12")[0]
        people = self.login.people(owner)
        self.assertEqual([row[1] for row in people], ["Owner", "Admin", "Karyawan"])
        password, problem = self.login.give_password(owner, WORKER, "karyawan1")
        self.assertIsNone(problem)
        self.assertEqual(self.login.give_password(owner, ADMIN, "karyawan1")[1],
                         "Nama pengguna itu sudah dipakai orang lain.")
        self.assertIsNotNone(self.login.give_password(owner, STRANGER, "orang")[1])
        self.assertIsNotNone(self.login.give_password(owner, OWNER, "owner")[1])
        worker = self.login.login("karyawan1", password)[0]
        self.assertEqual(worker.role, "karyawan")
        self.assertTrue(worker.must_change)
        self.assertEqual(self.login.people(worker), [])
        self.assertEqual(self.login.give_password(worker, ADMIN, "admin1"), (None, DENIED))
        fresh = self.login.set_own(worker, "karyawan1", "", "sendiri123", "sendiri123")[0]
        self.assertFalse(fresh.must_change)
        # A new temporary password signs them out everywhere.
        self.login.give_password(owner, WORKER, "karyawan1")
        self.assertIsNone(self.fresh_server().session(fresh.sid))

    def test_sessions_end_when_the_role_goes_and_on_time(self):
        session = self.login.redeem(self.token(ADMIN))
        del self.store.members[ADMIN]
        self.assertIsNone(self.login.session(session.sid))
        session = self.login.redeem(self.token(OWNER))
        self.clock.now += SESSION_SECONDS + 1
        self.assertIsNone(self.login.session(session.sid))
        self.assertIsNone(self.login.session(None))
        self.assertIsNone(self.login.session("x" * 500))

    def test_before_the_migration(self):
        self.store.ready = False
        self.assertEqual(self.login.login("owner", "rahasia12"), (None, NOT_READY))
        session = self.login.redeem(self.token(OWNER))
        self.assertFalse(session.must_change)  # Link sessions in memory, as in W1a.
        self.assertIs(self.login.session(session.sid), session)
        self.assertEqual(self.login.set_own(session, "owner", "", "rahasia12", "rahasia12")[1], NOT_READY)

    def test_without_an_https_address_there_is_no_link(self):
        for address in (None, "", "http://aios.contoh.test"):
            login = WebLogin(self.transactions, address, self.clock)
            self.assertEqual([r.text for r in login.handle(private(OWNER), "web")], [NO_ADDRESS])

    def test_passwords(self):
        stored = hash_password("rahasia12")
        self.assertTrue(stored.startswith("scrypt$"))
        self.assertTrue(check_password("rahasia12", stored))
        self.assertFalse(check_password("rahasia13", stored))
        self.assertFalse(check_password("rahasia12", "rusak"))
        self.assertIsNotNone(password_problem("12345678"))
        self.assertIsNotNone(password_problem("aaaaaaaa"))
        self.assertIsNone(password_problem("rahasia12"))


if __name__ == "__main__":
    unittest.main()
