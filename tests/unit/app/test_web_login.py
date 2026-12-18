import unittest
from contextlib import contextmanager

from core.app.customer_registration import Actor
from core.app.web_login import DENIED, LINK_SECONDS, NO_ADDRESS, SESSION_SECONDS, WebLogin, command_kind

OWNER, ADMIN, WORKER, STRANGER = 101, 202, 303, 404


class FakeTx:
    def __init__(self, members):
        self.members = members

    def owner(self):
        return (OWNER, True)

    def active_member(self, user_id):
        return self.members.get(user_id)


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def private(user_id):
    return Actor(user_id, user_id, "private", False)


class WebLoginTests(unittest.TestCase):
    def setUp(self):
        self.members = {ADMIN: ("admin", "Admin Uji"), WORKER: ("karyawan", "Karyawan Uji")}
        self.clock = Clock()

        @contextmanager
        def transactions():
            yield FakeTx(self.members)

        self.login = WebLogin(transactions, "https://aios.contoh.test/", self.clock)

    def token(self, user_id):
        (reply,) = self.login.handle(private(user_id), "web")
        return reply.text.split("/masuk?t=")[1].split()[0]

    def test_commands(self):
        self.assertEqual(command_kind(" Buka  Web "), "link")
        self.assertIsNone(command_kind("website"))
        self.assertIsNone(self.login.handle(private(OWNER), "stok"))

    def test_owner_and_admin_get_a_link_others_do_not(self):
        (reply,) = self.login.handle(private(OWNER), "web")
        self.assertIn("https://aios.contoh.test/masuk?t=", reply.text)
        self.assertEqual(reply.chat_id, OWNER)
        self.assertIn("/masuk?t=", self.login.handle(private(ADMIN), "web")[0].text)
        for user_id in (WORKER, STRANGER):
            self.assertEqual([r.text for r in self.login.handle(private(user_id), "web")], [DENIED])
        group = Actor(OWNER, -5, "group", False)
        self.assertEqual([r.text for r in self.login.handle(group, "web")], [DENIED])

    def test_a_link_works_once(self):
        token = self.token(OWNER)
        session = self.login.redeem(token)
        self.assertEqual(session.user_id, OWNER)
        self.assertIs(self.login.session(session.sid), session)
        self.assertIsNone(self.login.redeem(token))
        self.assertIsNone(self.login.redeem("tebakan"))
        self.assertIsNone(self.login.redeem(None))

    def test_only_the_newest_link_works(self):
        first, second = self.token(OWNER), self.token(OWNER)
        self.assertIsNone(self.login.redeem(first))
        self.assertIsNotNone(self.login.redeem(second))

    def test_a_link_expires(self):
        token = self.token(OWNER)
        self.clock.now += LINK_SECONDS + 1
        self.assertIsNone(self.login.redeem(token))

    def test_a_session_ends_on_time_on_sign_out_and_when_the_role_goes(self):
        session = self.login.redeem(self.token(ADMIN))
        self.clock.now += 60
        self.assertIsNotNone(self.login.session(session.sid))
        del self.members[ADMIN]
        self.assertIsNone(self.login.session(session.sid))
        self.members[ADMIN] = ("admin", "Admin Uji")
        self.assertIsNone(self.login.session(session.sid))  # Removed for good: sign in again.
        session = self.login.redeem(self.token(ADMIN))
        self.login.end(session.sid)
        self.assertIsNone(self.login.session(session.sid))
        session = self.login.redeem(self.token(OWNER))
        self.clock.now += SESSION_SECONDS + 1
        self.assertIsNone(self.login.session(session.sid))
        self.assertIsNone(self.login.session(None))

    def test_without_an_https_address_there_is_no_link(self):
        @contextmanager
        def transactions():
            yield FakeTx(self.members)

        for address in (None, "", "http://aios.contoh.test"):
            login = WebLogin(transactions, address, self.clock)
            self.assertEqual([r.text for r in login.handle(private(OWNER), "web")], [NO_ADDRESS])


if __name__ == "__main__":
    unittest.main()
