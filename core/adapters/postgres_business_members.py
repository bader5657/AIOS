"""PostgreSQL unit of work for registering Admin / Karyawan (migration 0010).

Uses the goods-receipt runtime role with the grants in
scripts/admin/business_members_runtime_role.sql. One transaction per request,
serialized by an advisory lock, committed before any Telegram message.
"""
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row

_LOCK_KEY = 7_120_051_210


class PostgresBusinessMemberTransactions:
    def __init__(self, dsn):
        if not dsn:
            raise ValueError("explicit business members database DSN is required")
        self._dsn = dsn

    @contextmanager
    def __call__(self):
        with psycopg.connect(self._dsn, autocommit=False) as connection:
            with connection.transaction():
                connection.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
                row = connection.execute("""
                    SELECT r.rolsuper OR r.rolcreaterole OR r.rolbypassrls
                      OR has_table_privilege(current_user, 'business_owner', 'INSERT,UPDATE,DELETE,TRUNCATE')
                      OR has_table_privilege(current_user, 'business_members', 'DELETE,TRUNCATE')
                      OR has_table_privilege(current_user, 'business_member_events', 'UPDATE,DELETE,TRUNCATE')
                      OR pg_has_role(current_user, c.relowner, 'MEMBER')
                    FROM pg_roles r, pg_class c
                    WHERE r.rolname = current_user AND c.oid = 'business_members'::regclass
                """).fetchone()
                if row is None or row[0]:
                    raise PermissionError("business members runtime database role is overprivileged")
                connection.execute("SELECT pg_advisory_xact_lock(%s)", (_LOCK_KEY,))
                yield _Transaction(connection)


class _Transaction:
    def __init__(self, connection):
        self.connection = connection

    def owner(self):
        return self.connection.execute(
            "SELECT telegram_user_id, active FROM business_owner WHERE singleton = TRUE"
        ).fetchone()

    def clock(self):
        return self.connection.execute("SELECT clock_timestamp()").fetchone()[0]

    def member(self, user_id):
        with self.connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute("SELECT * FROM business_members WHERE telegram_user_id = %s FOR UPDATE",
                           (user_id,))
            return cursor.fetchone()

    def members(self):
        """Waiting requests first (oldest first), then active members by name."""
        with self.connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                "SELECT * FROM business_members WHERE status IN ('pending', 'active') "
                "ORDER BY status = 'active', "
                "CASE WHEN status = 'pending' THEN requested_at END, lower(display_name), telegram_user_id")
            return cursor.fetchall()

    def pending_count(self):
        return self.connection.execute(
            "SELECT count(*) FROM business_members WHERE status = 'pending'").fetchone()[0]

    def save_request(self, user_id, name):
        """Store a new request and return its number for this person."""
        return self.connection.execute(
            """INSERT INTO business_members
                   (telegram_user_id, display_name, role, status, requested_at, decided_at)
               VALUES (%s, %s, NULL, 'pending', clock_timestamp(), NULL)
               ON CONFLICT (telegram_user_id) DO UPDATE SET
                   display_name = EXCLUDED.display_name, role = NULL, status = 'pending',
                   requested_at = EXCLUDED.requested_at, decided_at = NULL,
                   request_no = business_members.request_no + 1
               RETURNING request_no""",
            (user_id, name),
        ).fetchone()[0]

    def decide(self, user_id, status, role):
        result = self.connection.execute(
            "UPDATE business_members SET status = %s, role = %s, decided_at = clock_timestamp() "
            "WHERE telegram_user_id = %s",
            (status, role, user_id),
        )
        if result.rowcount != 1:
            raise RuntimeError("business member disappeared during the decision")

    def event(self, user_id, action, role, actor_id):
        self.connection.execute(
            "INSERT INTO business_member_events (telegram_user_id, action, role, actor_id) "
            "VALUES (%s, %s, %s, %s)",
            (user_id, action, role, actor_id),
        )
