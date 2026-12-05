"""Run only in the existing admitted disposable Customer PostgreSQL database.

Verifies scripts/admin/customer_registration_runtime_role.sql against real
migrations: the role it creates must be accepted by the runtime privilege check,
complete a real registration, and be unable to exceed the documented contract.
"""
from pathlib import Path
import unittest
from uuid import uuid4

import psycopg
from psycopg import conninfo, errors, sql

from test_postgres_customer_repository import disposable_parameters
from core.app.customer_registration import Actor, CustomerRegistration
from core.adapters.postgres_customer_registration import PostgresCustomerRegistrationTransactions
from scripts.bootstrap_business_owner import enroll

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts/admin/customer_registration_runtime_role.sql"
MEMBERS_SCRIPT = ROOT / "scripts/admin/customer_members_runtime_role.sql"
ROLE = "aios_customer_runtime"
TEXT = 'catat_pelanggan {"name":"Ani","address":"Jalan 1","city":"Solo","notes":null}'
ACTOR = Actor(42, 42, "private", False)


class CustomerRegistrationRuntimeRoleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parameters = disposable_parameters()

    def admin(self):
        return psycopg.connect(**self.parameters)

    def setUp(self):
        self.password = "pw" + uuid4().hex
        with self.admin() as connection:
            # No IF NOT EXISTS / destructive pre-clean: unknown state must fail.
            for filename in ("0006_create_customers.up.sql", "0007_customer_registration.up.sql",
                             "0008_customer_phone.up.sql", "0010_business_members.up.sql", "0012_customer_registration_members.up.sql"):
                connection.execute((ROOT / "migrations/postgres" / filename).read_text())
            connection.execute(SCRIPT.read_text())
            connection.execute(MEMBERS_SCRIPT.read_text())
            # The administrator enables login only after setting a password.
            connection.execute(sql.SQL("ALTER ROLE {} LOGIN PASSWORD {}").format(
                sql.Identifier(ROLE), sql.Literal(self.password)))
            enroll(connection, 42, "disposable:synthetic-verified-identity", "disposable:test-approval")
        self.dsn = conninfo.make_conninfo(**dict(self.parameters, user=ROLE, password=self.password))

    def tearDown(self):
        with self.admin() as connection:
            for filename in ("0012_customer_registration_members.down.sql", "0010_business_members.down.sql", "0007_customer_registration.down.sql", "0006_create_customers.down.sql"):
                connection.execute((ROOT / "migrations/postgres" / filename).read_text())
            connection.execute(sql.SQL("REVOKE USAGE ON SCHEMA public FROM {}").format(sql.Identifier(ROLE)))
            connection.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(ROLE)))

    def runtime(self):
        return psycopg.connect(self.dsn)

    def test_script_creates_no_login_role_without_password(self):
        with self.admin() as connection:
            connection.execute("DROP OWNED BY " + ROLE)
            connection.execute("DROP ROLE " + ROLE)
            connection.execute(SCRIPT.read_text())
            # pg_roles masks rolpassword; read the real value from pg_authid (admin only).
            row = connection.execute(
                "SELECT rolcanlogin, rolpassword IS NULL, rolsuper, rolcreatedb, rolcreaterole, "
                "rolreplication, rolbypassrls FROM pg_authid WHERE rolname = %s", (ROLE,)).fetchone()
        self.assertEqual(row, (False, True, False, False, False, False, False))

    def test_runtime_role_passes_privilege_check_and_registers_customer(self):
        app = CustomerRegistration(PostgresCustomerRegistrationTransactions(self.dsn))
        app.handle(ACTOR, 1, TEXT)
        with self.admin() as connection:
            token = connection.execute("SELECT token FROM customer_confirmations").fetchone()[0]
        app.handle(ACTOR, 2, "konfirmasi_pelanggan " + token)
        with self.admin() as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM customers").fetchone()[0], 1)
            self.assertEqual(connection.execute("SELECT count(*) FROM customer_registration_audit").fetchone()[0], 1)

    def test_runtime_role_cannot_exceed_contract(self):
        statements = (
            "INSERT INTO business_owner (telegram_user_id, verification_evidence, approval_reference) VALUES (43, 'e', 'a')",
            "UPDATE business_owner SET active = FALSE",
            "UPDATE business_owner SET telegram_user_id = 99",
            "UPDATE customer_registration_audit SET action = action",
            "DELETE FROM customer_registration_audit",
            "TRUNCATE customer_registration_audit",
            "DELETE FROM customers",
            "TRUNCATE customers",
            "DELETE FROM customer_confirmations",
            "CREATE TABLE public.runtime_role_must_not_create (a integer)",
        )
        for statement in statements:
            with self.subTest(statement=statement):
                with self.runtime() as connection:
                    with self.assertRaises(errors.InsufficientPrivilege):
                        connection.execute(statement)

    def test_script_is_idempotent_and_removes_extra_grants(self):
        with self.admin() as connection:
            connection.execute(sql.SQL("GRANT DELETE, TRUNCATE ON customers TO {}").format(sql.Identifier(ROLE)))
            connection.execute(sql.SQL("GRANT UPDATE ON business_owner TO {}").format(sql.Identifier(ROLE)))
            connection.execute(SCRIPT.read_text())
            connection.execute(SCRIPT.read_text())
            extras = connection.execute(
                "SELECT has_table_privilege(%s, 'customers', 'DELETE, TRUNCATE'), "
                "has_table_privilege(%s, 'business_owner', 'UPDATE'), "
                "(SELECT rolcanlogin FROM pg_roles WHERE rolname = %s)", (ROLE, ROLE, ROLE)).fetchone()
        # Extra privileges are gone; the existing LOGIN setting is left untouched.
        self.assertEqual(extras, (False, False, True))

    def test_script_aborts_when_privilege_cannot_be_revoked(self):
        with self.admin() as connection:
            connection.execute("GRANT DELETE ON customers TO PUBLIC")
        try:
            with self.admin() as connection:
                with self.assertRaises(errors.RaiseException):
                    connection.execute(SCRIPT.read_text())
        finally:
            with self.admin() as connection:
                connection.execute("REVOKE DELETE ON customers FROM PUBLIC")


if __name__ == "__main__":
    unittest.main()
