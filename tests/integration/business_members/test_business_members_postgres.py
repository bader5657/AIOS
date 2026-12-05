"""Admin / Karyawan registration against a real disposable PostgreSQL."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import unittest
from uuid import uuid4

import psycopg
from psycopg import conninfo, sql

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tests/integration/customer"))
from test_postgres_customer_repository import disposable_parameters  # noqa: E402

from core.adapters.postgres_business_members import PostgresBusinessMemberTransactions  # noqa: E402
from core.app.business_members import MAX_PENDING, BusinessMembers  # noqa: E402
from core.app.customer_registration import Actor  # noqa: E402
from scripts.bootstrap_business_owner import enroll  # noqa: E402

MIGRATIONS = ROOT / "migrations/postgres"
UP = ("0002_create_material_stock", "0003_create_material_receipt_inventory_movement",
      "0004_add_material_receipt_source_active_uniqueness",
      "0005_add_material_receipt_creator_provenance",
      "0006_create_customers", "0007_customer_registration", "0009_goods_receipt_telegram",
      "0010_business_members")
OWNER = Actor(42, 42, "private", False)
WORKER = Actor(7, 7, "private", False)
GRANTS = ((ROOT / "scripts/admin/goods_receipt_runtime_role.sql").read_text()
          + (ROOT / "scripts/admin/business_members_runtime_role.sql").read_text())


class BusinessMembersPostgresTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parameters = disposable_parameters()

    def admin(self):
        return psycopg.connect(**self.parameters)

    def setUp(self):
        self.role = "aios_members_test_" + uuid4().hex
        password = uuid4().hex
        with self.admin() as connection:
            if connection.execute("SELECT 1 FROM pg_roles WHERE rolname = 'aios_material_receipt_candidate_writer'").fetchone() is None:
                connection.execute("CREATE ROLE aios_material_receipt_candidate_writer NOLOGIN")
            for name in UP:
                connection.execute((MIGRATIONS / f"{name}.up.sql").read_text())
            connection.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEROLE NOINHERIT").format(
                sql.Identifier(self.role), sql.Literal(password)))
            connection.execute(GRANTS.replace("aios_goods_receipt_runtime", '"' + self.role + '"'))
            enroll(connection, 42, "disposable:synthetic", "disposable:test-approval")
        self.dsn = conninfo.make_conninfo(**dict(self.parameters, user=self.role, password=password))
        self.app = BusinessMembers(PostgresBusinessMemberTransactions(self.dsn))

    def tearDown(self):
        with self.admin() as connection:
            for name in reversed(UP):
                connection.execute((MIGRATIONS / f"{name}.down.sql").read_text())
            connection.execute(sql.SQL("REVOKE ALL ON SCHEMA public FROM {}").format(sql.Identifier(self.role)))
            connection.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(self.role)))

    def query(self, statement):
        with self.admin() as connection:
            return connection.execute(statement).fetchall()

    def test_request_allow_list_and_revoke_with_an_event_log(self):
        replies = self.app.handle(WORKER, "daftar", "Budi\x00 (@budi)")
        self.assertEqual([r.chat_id for r in replies], [7, 42])
        self.assertEqual(self.query("SELECT display_name, status, role FROM business_members"),
                         [("Budi (@budi)", "pending", None)])
        self.assertIn("1 menunggu", self.app.handle(OWNER, "pengguna")[0].text)
        self.app.decide(OWNER, "pg:karyawan:7:1")
        self.assertEqual(self.query("SELECT status, role, decided_at IS NOT NULL FROM business_members"),
                         [("active", "karyawan", True)])
        self.assertIn("1 aktif, 0 menunggu", self.app.handle(OWNER, "pengguna")[0].text)
        self.app.decide(OWNER, "pg:cabut:7:1")
        self.assertEqual(self.query("SELECT status, role FROM business_members"), [("revoked", "karyawan")])
        self.assertEqual(self.query("SELECT action, role, actor_id FROM business_member_events ORDER BY event_id"),
                         [("request", None, 7), ("approve", "karyawan", 42), ("revoke", "karyawan", 42)])

    def test_refused_person_may_ask_again_after_a_day(self):
        self.app.handle(WORKER, "daftar", "Budi")
        self.app.decide(OWNER, "pg:tolak:7:1")
        self.assertIn("besok", self.app.handle(WORKER, "daftar", "Budi")[0].text)
        with self.admin() as connection:
            connection.execute("UPDATE business_members SET decided_at = decided_at - INTERVAL '25 hours'")
        replies = self.app.handle(WORKER, "daftar", "Budi B")
        self.assertEqual([r.chat_id for r in replies], [7, 42])
        self.assertEqual(replies[1].buttons[0][1], "pg:karyawan:7:2")
        self.assertEqual(self.query("SELECT display_name, status, role, decided_at, request_no FROM business_members"),
                         [("Budi B", "pending", None, None, 2)])
        self.assertIn("tidak berlaku", self.app.decide(OWNER, "pg:admin:7:1")[0].text)
        self.assertEqual(self.query("SELECT status FROM business_members"), [("pending",)])

    def test_simultaneous_presses_decide_once(self):
        self.app.handle(WORKER, "daftar", "Budi")
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(lambda data: self.app.decide(OWNER, data),
                                    ["pg:karyawan:7:1", "pg:admin:7:1", "pg:tolak:7:1", "pg:karyawan:7:1"]))
        self.assertEqual(sum(len(r) == 2 for r in results), 1)
        self.assertEqual(self.query("SELECT count(*) FROM business_member_events WHERE action <> 'request'"), [(1,)])

    def test_pending_limit_holds_in_the_database(self):
        for user_id in range(100, 100 + MAX_PENDING + 2):
            self.app.handle(Actor(user_id, user_id, "private", False), "daftar", "x")
        self.assertEqual(self.query("SELECT count(*) FROM business_members"), [(MAX_PENDING,)])

    def test_runtime_role_cannot_rewrite_history_or_the_owner(self):
        self.app.handle(WORKER, "daftar", "Budi")
        with psycopg.connect(self.dsn, autocommit=True) as connection:
            for statement in ("UPDATE business_member_events SET actor_id = 1",
                              "DELETE FROM business_member_events",
                              "DELETE FROM business_members",
                              "UPDATE business_owner SET telegram_user_id = 7",
                              "INSERT INTO business_owner (telegram_user_id, verification_evidence, "
                              "approval_reference) VALUES (7, 'x', 'y')"):
                with self.subTest(statement=statement), self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    connection.execute(statement)
        with self.admin() as connection, self.assertRaises(psycopg.errors.RaiseException):
            connection.execute("UPDATE business_member_events SET actor_id = 1")

    def test_overprivileged_role_is_refused(self):
        with self.admin() as connection:
            connection.execute(sql.SQL("GRANT DELETE ON business_members TO {}").format(sql.Identifier(self.role)))
        with self.assertRaises(PermissionError):
            self.app.handle(WORKER, "daftar", "Budi")

    def test_down_migration_removes_everything(self):
        with self.admin() as connection:
            connection.execute((MIGRATIONS / "0010_business_members.down.sql").read_text())
            self.assertIsNone(connection.execute("SELECT to_regclass('business_members')").fetchone()[0])
            connection.execute((MIGRATIONS / "0010_business_members.up.sql").read_text())


if __name__ == "__main__":
    unittest.main()
