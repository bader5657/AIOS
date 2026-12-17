"""Run only in the existing admitted disposable Customer PostgreSQL database."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from threading import Barrier
import unittest
from unittest.mock import patch
from uuid import uuid4

import psycopg
from psycopg import conninfo, sql

from test_postgres_customer_repository import disposable_parameters
from core.app.customer_registration import Actor, CustomerRegistration
from core.adapters.postgres_customer_registration import PostgresCustomerRegistrationTransactions, _Transaction
from scripts.bootstrap_business_owner import enroll

ROOT = Path(__file__).resolve().parents[3]
TEXT = 'catat_pelanggan {"name":"Ani","address":"Jalan 1","city":"Solo","notes":"  x  "}'
ACTOR = Actor(42, 42, "private", False)

class CustomerRegistrationIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parameters = disposable_parameters()

    def admin(self):
        return psycopg.connect(**self.parameters)

    def setUp(self):
        self.role = "aios_customer_test_" + uuid4().hex
        password = uuid4().hex
        with self.admin() as connection:
            # No IF NOT EXISTS / destructive pre-clean: unknown state must fail.
            for filename in ("0006_create_customers.up.sql", "0007_customer_registration.up.sql", "0008_customer_phone.up.sql",
                             "0010_business_members.up.sql", "0012_customer_registration_members.up.sql"):
                connection.execute((ROOT / "migrations/postgres" / filename).read_text())
            connection.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEROLE NOINHERIT").format(sql.Identifier(self.role), sql.Literal(password)))
            for grant in (
                "GRANT USAGE ON SCHEMA public TO {}",
                "GRANT SELECT, INSERT, UPDATE ON customers TO {}",
                "GRANT SELECT, UPDATE(last_draft_message_id) ON business_owner TO {}",
                "GRANT SELECT, INSERT, UPDATE ON customer_confirmations TO {}",
                "GRANT SELECT, INSERT ON customer_registration_audit TO {}",
                "GRANT SELECT ON business_members TO {}",
                "GRANT SELECT, INSERT, UPDATE ON customer_draft_cursors TO {}",
            ):
                connection.execute(sql.SQL(grant).format(sql.Identifier(self.role)))
            enroll(connection, 42, "disposable:synthetic-verified-identity", "disposable:test-approval")
        values = dict(self.parameters, user=self.role, password=password)
        self.dsn = conninfo.make_conninfo(**values)
        self.app = CustomerRegistration(PostgresCustomerRegistrationTransactions(self.dsn))

    def tearDown(self):
        with self.admin() as connection:
            for filename in ("0012_customer_registration_members.down.sql", "0010_business_members.down.sql", "0007_customer_registration.down.sql", "0006_create_customers.down.sql"):
                connection.execute((ROOT / "migrations/postgres" / filename).read_text())
            connection.execute(sql.SQL("REVOKE USAGE ON SCHEMA public FROM {}").format(sql.Identifier(self.role)))
            connection.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(self.role)))

    def send(self, mid=1, text=TEXT, actor=ACTOR):
        return self.app.handle(actor, mid, text)

    def prepare(self):
        self.send()
        with self.admin() as connection:
            return connection.execute("SELECT token FROM customer_confirmations").fetchone()[0]

    def confirm(self, token, mid=2):
        return self.send(mid, "konfirmasi_pelanggan " + token)

    def counts(self):
        with self.admin() as connection:
            return tuple(connection.execute("SELECT count(*) FROM " + table).fetchone()[0]
                         for table in ("customers", "customer_registration_audit"))

    def test_roundtrip_commit_receipt_and_restart_retry(self):
        token = self.prepare()
        reply = self.confirm(token)
        self.app = CustomerRegistration(PostgresCustomerRegistrationTransactions(self.dsn))
        self.assertEqual(self.confirm(token, 3), reply)
        self.assertEqual(self.counts(), (1,1))
        with self.admin() as connection:
            self.assertEqual(connection.execute("SELECT notes FROM customers").fetchone()[0], "  x  ")
            self.assertEqual(connection.execute("SELECT state FROM customer_confirmations").fetchone()[0], "consumed")

    def test_concurrent_confirmation_exactly_once(self):
        token = self.prepare()
        barrier = Barrier(2)
        def run(mid):
            barrier.wait(timeout=10)
            return self.confirm(token, mid)
        with ThreadPoolExecutor(max_workers=2) as executor:
            replies = list(executor.map(run, (2,3)))
        self.assertEqual(replies[0], replies[1])
        self.assertEqual(self.counts(), (1,1))

    def test_concurrent_duplicate_draft_returns_same_confirmation(self):
        barrier = Barrier(2)
        def run(_):
            barrier.wait(timeout=10)
            return self.send()
        with ThreadPoolExecutor(max_workers=2) as executor:
            replies = list(executor.map(run, (1,2)))
        self.assertEqual(replies[0], replies[1])
        with self.admin() as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM customer_confirmations").fetchone()[0], 1)

    def test_audit_failure_rolls_back_customer_and_consumption(self):
        token = self.prepare()
        with patch.object(_Transaction, "audit", side_effect=RuntimeError("injected")):
            with self.assertRaises(RuntimeError):
                self.confirm(token)
        self.assertEqual(self.counts(), (0,0))
        self.assertIn("tersimpan", self.confirm(token, 3))

    def test_expiry_during_persistence_rolls_back_everything(self):
        token = self.prepare()
        original = _Transaction.save_customer
        # Use a single timestamp to preserve the exact ten-minute DB constraint.
        def expire(tx, customer):
            original(tx, customer)
            tx.connection.execute("UPDATE customer_confirmations SET created_at = t.now - INTERVAL '11 minutes', expires_at = t.now - INTERVAL '1 minute' FROM (SELECT clock_timestamp() AS now) t")
        with patch.object(_Transaction, "save_customer", expire):
            with self.assertRaises(RuntimeError):
                self.confirm(token)
        self.assertEqual(self.counts(), (0,0))

    def test_expired_or_superseded_confirmation_cannot_save(self):
        token = self.prepare()
        with self.admin() as connection:
            connection.execute("UPDATE customer_confirmations SET created_at = created_at - INTERVAL '11 minutes', expires_at = expires_at - INTERVAL '11 minutes'")
        self.assertIn("kedaluwarsa", self.confirm(token))
        self.send(3, TEXT.replace("Ani", "Budi"))
        self.assertIn("berlaku", self.confirm(token, 4))
        self.assertEqual(self.counts(), (0,0))

    def test_revocation_and_wrong_identity_deny(self):
        self.assertIn("ditolak", self.send(actor=Actor(99,99,"private",False)))
        token = self.prepare()
        with self.admin() as connection:
            connection.execute("UPDATE business_owner SET active = FALSE")
        self.assertIn("ditolak", self.confirm(token))
        self.assertEqual(self.counts(), (0,0))

    def test_runtime_cannot_enroll_or_change_authority_or_mutate_audit(self):
        for statement in (
            "INSERT INTO business_owner(telegram_user_id, verification_evidence, approval_reference) VALUES (99,'x','x')",
            "UPDATE business_owner SET active = FALSE",
            "UPDATE business_owner SET telegram_user_id = 99",
            "DELETE FROM customer_registration_audit",
            "TRUNCATE customer_registration_audit",
        ):
            with self.subTest(statement=statement), self.assertRaises(psycopg.errors.InsufficientPrivilege):
                with psycopg.connect(self.dsn) as connection:
                    connection.execute(statement)

    def test_superuser_runtime_is_rejected_and_bootstrap_cannot_replace_owner(self):
        unsafe = CustomerRegistration(PostgresCustomerRegistrationTransactions(conninfo.make_conninfo(**self.parameters)))
        with self.assertRaises(PermissionError):
            unsafe.handle(ACTOR,1,TEXT)
        with self.assertRaises(psycopg.errors.UniqueViolation):
            with self.admin() as connection:
                enroll(connection, 99, "test:identity", "test:approval")

    def test_audit_is_append_only_even_for_schema_owner(self):
        token = self.prepare()
        self.confirm(token)
        for statement in ("UPDATE customer_registration_audit SET action='catat_pelanggan'",
                          "DELETE FROM customer_registration_audit", "TRUNCATE customer_registration_audit"):
            with self.subTest(statement=statement), self.assertRaises(psycopg.Error):
                with self.admin() as connection:
                    connection.execute(statement)
        self.assertEqual(self.counts(), (1,1))

    def test_postgresql_invalid_unicode_replacement_commits_invalidation(self):
        import json
        token = self.prepare()
        payload = json.dumps(dict(name="Ani", address="Jalan 1", city="Solo", notes="\u0000"))
        self.assertIn("tidak valid", self.send(2, "catat_pelanggan " + payload))
        self.assertIn("berlaku", self.confirm(token, 3))
        self.assertEqual(self.counts(), (0,0))

    def test_existing_customer_identity_is_never_overwritten(self):
        token = self.prepare()
        with self.admin() as connection:
            connection.execute("INSERT INTO customers(customer_id,name,address,city) VALUES (%s,'Original','Jalan 1','Solo')", ("tg-customer-"+token,))
        with self.assertRaises(RuntimeError):
            self.confirm(token)
        with self.admin() as connection:
            self.assertEqual(connection.execute("SELECT name FROM customers").fetchone()[0], "Original")
        self.assertEqual(self.counts(), (1,0))

    def test_form_phone_roundtrip_audit_and_restart(self):
        text = "Nama: Pelanggan Fiktif\nAlamat: Jalan Uji 123\nKota: Solo\nNo. Telp: 001234567\nKet:"
        self.assertIn("Nama:", self.send(1, "catat pelanggan").followups[0])
        self.assertIn("konfirmasi_pelanggan", self.send(2, text))
        self.assertEqual(self.counts(), (0, 0))
        with self.admin() as connection:
            token, snapshot = connection.execute("SELECT token,snapshot FROM customer_confirmations").fetchone()
            self.assertEqual(snapshot["phone"], "001234567")
        receipt = self.confirm(token, 3)
        self.app = CustomerRegistration(PostgresCustomerRegistrationTransactions(self.dsn))
        self.assertEqual(self.confirm(token, 4), receipt)
        self.assertEqual(self.counts(), (1, 1))
        with self.admin() as connection:
            self.assertEqual(connection.execute("SELECT phone,notes FROM customers").fetchone(), ("001234567", None))
            self.assertEqual(connection.execute("SELECT state FROM customer_confirmations").fetchone()[0], "consumed")
        from core.adapters.postgres_customer_repository import PostgresCustomerRepository
        from core.domain.customer import CustomerId
        from datetime import datetime, timezone
        with psycopg.connect(self.dsn) as connection, connection.transaction():
            repo = PostgresCustomerRepository(connection, event_id_source=lambda: "unused",
                                               occurred_at_source=lambda: datetime.now(timezone.utc))
            loaded = repo.get(CustomerId("tg-customer-" + token))
            self.assertEqual(loaded.phone, "001234567")
            self.assertEqual(loaded.pending_events(), ())

    def test_form_cancel_and_invalid_replacement_cannot_save(self):
        text = "Nama: Ani\nAlamat: Jalan Uji 123\nKota: Solo\nNo. Telp: +62 0812\nKet:"
        for mid, replacement in ((1, "batal pelanggan"), (4, text + "\nNama: Duplicate")):
            self.send(mid, text)
            with self.admin() as connection:
                token = connection.execute("SELECT token FROM customer_confirmations WHERE state='pending'").fetchone()[0]
            self.send(mid+1, replacement)
            self.assertNotIn("tersimpan", self.confirm(token, mid+2))
        self.assertEqual(self.counts(), (0, 0))

    def test_form_phone_audit_failure_rolls_back(self):
        self.send(1, "Nama: Ani\nAlamat: Jalan Uji 123\nKota: Solo\nNo. Telp: 001234\nKet:")
        with self.admin() as connection:
            token = connection.execute("SELECT token FROM customer_confirmations").fetchone()[0]
        with patch.object(_Transaction, "audit", side_effect=RuntimeError("injected")):
            with self.assertRaises(RuntimeError):
                self.confirm(token, 2)
        self.assertEqual(self.counts(), (0, 0))
        with self.admin() as connection:
            self.assertEqual(connection.execute("SELECT state FROM customer_confirmations").fetchone()[0], "pending")

    def test_phone_migration_preserves_legacy_rows_and_old_writer(self):
        with self.admin() as connection:
            connection.execute((ROOT / "migrations/postgres/0008_customer_phone.down.sql").read_text())
            connection.execute("INSERT INTO customers(customer_id,name,address,city,notes) VALUES ('legacy','Ani','Jalan Uji 123','Solo','keep')")
            before = connection.execute("SELECT customer_id,name,address,city,notes,created_at FROM customers").fetchone()
            connection.execute((ROOT / "migrations/postgres/0008_customer_phone.up.sql").read_text())
            after = connection.execute("SELECT customer_id,name,address,city,notes,created_at,phone FROM customers").fetchone()
            self.assertEqual(after[:-1], before)
            self.assertIsNone(after[-1])
            connection.execute("INSERT INTO customers(customer_id,name,address,city) VALUES ('old-writer','Budi','Jalan Uji 456','Solo')")
            self.assertIsNone(connection.execute("SELECT phone FROM customers WHERE customer_id='old-writer'").fetchone()[0])

    # Buttons reuse the typed commands; the pressed preview's message ID orders them.
    FORM_A = "Nama: Ani\nAlamat: Jalan Uji 123\nKota: Solo\nNo. Telp: 0812\nKet:"
    FORM_B = "Nama: Budi\nAlamat: Jalan Uji 456\nKota: Solo\nNo. Telp:\nKet:"

    def press(self, data, preview_mid):
        import asyncio
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        from core.adapters.telegram.customer_registration import handle_customer_callback
        bot = SimpleNamespace(send_message=AsyncMock())
        query = SimpleNamespace(
            data=data, answer=AsyncMock(), edit_message_reply_markup=AsyncMock(),
            message=SimpleNamespace(message_id=preview_mid, chat=SimpleNamespace(id=42, type="private")),
            from_user=SimpleNamespace(id=42, is_bot=False), get_bot=lambda: bot)
        self.assertTrue(asyncio.run(handle_customer_callback(SimpleNamespace(callback_query=query), self.app)))
        return bot.send_message.await_args.args[1]

    def pending_token(self):
        with self.admin() as connection:
            return connection.execute("SELECT token FROM customer_confirmations WHERE state='pending'").fetchone()[0]

    def test_save_button_after_form_persists_once(self):
        self.send(10, self.FORM_A)
        token = self.pending_token()
        receipt = self.press(token, 11)
        self.assertEqual(receipt, "Pelanggan tersimpan. ID: tg-customer-" + token)
        self.assertEqual(self.press(token, 11), receipt)
        self.assertEqual(self.counts(), (1, 1))
        with self.admin() as connection:
            self.assertEqual(connection.execute("SELECT name, phone FROM customers").fetchone(), ("Ani", "0812"))

    def test_cancel_button_then_save_button_saves_nothing(self):
        self.send(10, self.FORM_A)
        token = self.pending_token()
        self.assertEqual(self.press("batal_pelanggan", 11), "Draft pelanggan dibatalkan.")
        self.assertEqual(self.press(token, 11), "Konfirmasi tidak berlaku; kirim draft baru.")
        self.assertEqual(self.counts(), (0, 0))

    def test_buttons_on_older_preview_cannot_touch_newer_draft(self):
        self.send(10, self.FORM_A)
        old = self.pending_token()
        self.send(12, self.FORM_B)
        new = self.pending_token()
        self.assertEqual(self.press(old, 11), "Konfirmasi tidak berlaku; kirim draft baru.")
        self.assertEqual(self.press("batal_pelanggan", 11), "Pesan lama tidak berlaku; gunakan pesan baru.")
        self.assertEqual(self.pending_token(), new)
        self.assertEqual(self.press(new, 13), "Pelanggan tersimpan. ID: tg-customer-" + new)
        with self.admin() as connection:
            self.assertEqual(connection.execute("SELECT name FROM customers").fetchall(), [("Budi",)])

    def test_other_user_pressing_owner_button_is_denied(self):
        self.send(10, self.FORM_A)
        token = self.pending_token()
        import asyncio
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        from core.adapters.telegram.customer_registration import handle_customer_callback
        bot = SimpleNamespace(send_message=AsyncMock())
        query = SimpleNamespace(
            data=token, answer=AsyncMock(), edit_message_reply_markup=AsyncMock(),
            message=SimpleNamespace(message_id=11, chat=SimpleNamespace(id=7, type="private")),
            from_user=SimpleNamespace(id=7, is_bot=False), get_bot=lambda: bot)
        asyncio.run(handle_customer_callback(SimpleNamespace(callback_query=query), self.app))
        self.assertEqual(bot.send_message.await_args.args[1], "Akses ditolak.")
        self.assertEqual(self.counts(), (0, 0))


class CustomerRegistrationMemberIntegrationTests(CustomerRegistrationIntegrationTests):
    """Admin / Karyawan (0010, 0012) on the same disposable database."""
    WORKER = Actor(7, 7, "private", False)

    def setUp(self):
        super().setUp()
        with self.admin() as connection:
            connection.execute(
                "INSERT INTO business_members (telegram_user_id, display_name, role, status, requested_at, decided_at) "
                "VALUES (7, 'Budi', 'karyawan', 'active', now(), now())")

    def rows(self, statement):
        with self.admin() as connection:
            return connection.execute(statement).fetchall()

    def test_member_saves_with_audit_cursor_and_notice(self):
        self.send(1, TEXT, self.WORKER)
        token = self.rows("SELECT token FROM customer_confirmations WHERE owner_id = 7")[0][0]
        reply = self.send(2, "konfirmasi_pelanggan " + token, self.WORKER)
        self.assertIn("Pelanggan tersimpan", reply)
        self.assertEqual(reply.notice[0], 42)
        self.assertEqual(self.rows("SELECT owner_id, chat_id FROM customer_registration_audit"), [(7, 7)])
        self.assertEqual(self.rows("SELECT telegram_user_id, last_draft_message_id FROM customer_draft_cursors"), [(7, 1)])
        self.assertEqual(self.rows("SELECT last_draft_message_id FROM business_owner"), [(0,)])

    def test_owner_and_member_drafts_are_independent(self):
        self.send(40, TEXT)
        self.send(3, TEXT, self.WORKER)
        self.send(4, "batal pelanggan", self.WORKER)
        self.assertEqual(self.rows("SELECT owner_id, state FROM customer_confirmations ORDER BY owner_id"),
                         [(7, "superseded"), (42, "pending")])

    def test_revoked_member_has_no_access_and_role_cannot_manage_people(self):
        with self.admin() as connection:
            connection.execute("UPDATE business_members SET status = 'revoked'")
        self.assertEqual(self.send(1, TEXT, self.WORKER), "Akses ditolak.")
        with psycopg.connect(self.dsn, autocommit=True) as connection:
            for statement in ("UPDATE business_members SET status = 'active'",
                              "INSERT INTO business_members (telegram_user_id, display_name, status, requested_at) "
                              "VALUES (9, 'x', 'pending', now())"):
                with self.subTest(statement=statement), self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    connection.execute(statement)

    def test_column_grants_on_business_members_are_refused(self):
        for grant in ("GRANT UPDATE (status, role, decided_at) ON business_members TO {}",
                      "GRANT INSERT (telegram_user_id) ON business_members TO {}"):
            with self.subTest(grant=grant):
                with self.admin() as connection:
                    connection.execute(sql.SQL(grant).format(sql.Identifier(self.role)))
                with self.assertRaises(PermissionError):
                    self.send(1, TEXT, self.WORKER)
                with self.admin() as connection:
                    connection.execute(sql.SQL("REVOKE INSERT, UPDATE ON business_members FROM {}").format(
                        sql.Identifier(self.role)))
                    for column in ("status", "role", "decided_at", "telegram_user_id"):
                        connection.execute(sql.SQL("REVOKE INSERT ({c}), UPDATE ({c}) ON business_members FROM {r}").format(
                            c=sql.Identifier(column), r=sql.Identifier(self.role)))
        self.assertIn("Periksa data pelanggan", self.send(1, TEXT, self.WORKER))

    def test_migration_0012_rolls_back_after_a_member_saved(self):
        self.send(1, TEXT, self.WORKER)
        token = self.rows("SELECT token FROM customer_confirmations")[0][0]
        self.send(2, "konfirmasi_pelanggan " + token, self.WORKER)
        with self.admin() as connection:
            connection.execute((ROOT / "migrations/postgres/0012_customer_registration_members.down.sql").read_text())
        self.assertEqual(self.rows("SELECT owner_id, state FROM customer_confirmations"), [(7, "consumed")])
        self.assertIn("Periksa data pelanggan", self.send(5, TEXT))
        with self.admin() as connection:
            connection.execute((ROOT / "migrations/postgres/0012_customer_registration_members.up.sql").read_text())
            connection.execute(sql.SQL("GRANT SELECT, INSERT, UPDATE ON customer_draft_cursors TO {}").format(
                sql.Identifier(self.role)))

