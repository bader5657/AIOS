"""PostgreSQL unit of work for the goods-receipt capability.

Writes the existing material tables (migrations 0002-0005) plus 0009. One
transaction records the receipt, its items, one RECEIPT movement per item
and the stock balance, then consumes the confirmation; any error rolls back
all of it.
"""
import re
from contextlib import contextmanager
from decimal import Decimal
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from core.app.goods_receipt_form import colly_layout, line_total

# Serializes this capability's writes for everyone (no extra grants).
_LOCK_KEY = 7_120_051_202


class PostgresGoodsReceiptTransactions:
    """Fresh connection per request, committed before any Telegram reply."""

    def __init__(self, dsn):
        if not dsn:
            raise ValueError("explicit goods receipt database DSN is required")
        self._dsn = dsn

    @contextmanager
    def __call__(self):
        with psycopg.connect(self._dsn, autocommit=False) as connection:
            with connection.transaction():
                connection.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
                row = connection.execute("""
                    SELECT r.rolsuper OR r.rolcreaterole OR r.rolbypassrls
                      OR has_table_privilege(current_user, 'business_owner', 'INSERT,UPDATE,DELETE,TRUNCATE')
                      OR has_table_privilege(current_user, 'inventory_movements', 'UPDATE,DELETE,TRUNCATE')
                      OR has_table_privilege(current_user, 'material_receipts', 'UPDATE,DELETE,TRUNCATE')
                      OR has_table_privilege(current_user, 'material_receipt_items', 'UPDATE,DELETE,TRUNCATE')
                      OR has_table_privilege(current_user, 'material_stock', 'UPDATE,DELETE,TRUNCATE')
                      OR EXISTS (
                          SELECT 1 FROM pg_attribute a
                          WHERE a.attrelid = 'material_stock'::regclass AND a.attnum > 0
                            AND NOT a.attisdropped
                            AND a.attname NOT IN ('stock_qty', 'updated_at')
                            AND has_column_privilege(current_user, a.attrelid, a.attnum, 'UPDATE'))
                      OR pg_has_role(current_user, c.relowner, 'MEMBER')
                      -- Supplier list (0013), checked only once it exists.
                      OR COALESCE(has_table_privilege(current_user, to_regclass('suppliers'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR COALESCE(has_table_privilege(current_user, to_regclass('supplier_names'),
                                                      'DELETE,TRUNCATE'), FALSE)
                      -- 0014: only the name and merge columns may change.
                      OR COALESCE(has_column_privilege(current_user, to_regclass('suppliers'),
                                                       'supplier_id', 'UPDATE'), FALSE)
                      OR COALESCE(has_column_privilege(current_user, to_regclass('suppliers'),
                                                       'created_by_actor_reference', 'UPDATE'), FALSE)
                      OR COALESCE(has_column_privilege(current_user, to_regclass('suppliers'),
                                                       'created_at', 'UPDATE'), FALSE)
                      OR COALESCE(has_table_privilege(current_user, to_regclass('supplier_events'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      -- Sisa bahan (0015): counts and their lines are add-only.
                      OR COALESCE(has_table_privilege(current_user, to_regclass('stock_counts'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR COALESCE(has_table_privilege(current_user, to_regclass('stock_count_lines'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR COALESCE(has_any_column_privilege(current_user, to_regclass('stock_counts'),
                                                           'UPDATE'), FALSE)
                      OR COALESCE(has_any_column_privilege(current_user, to_regclass('stock_count_lines'),
                                                           'UPDATE'), FALSE)
                      OR COALESCE(has_table_privilege(current_user, to_regclass('stock_count_confirmations'),
                                                      'DELETE,TRUNCATE'), FALSE)
                      -- Koreksi (0016): a cancellation is add-only.
                      OR COALESCE(has_table_privilege(current_user, to_regclass('receipt_cancellations'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR COALESCE(has_any_column_privilege(current_user, to_regclass('receipt_cancellations'),
                                                           'UPDATE'), FALSE)
                      -- Stok menipis (0017): minimums are settings, but never truncated.
                      OR COALESCE(has_table_privilege(current_user, to_regclass('material_minimums'),
                                                      'TRUNCATE'), FALSE)
                      -- PO pembelian (0018): POs and their lines are add-only.
                      OR COALESCE(has_table_privilege(current_user, to_regclass('purchase_orders'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR COALESCE(has_table_privilege(current_user, to_regclass('purchase_order_lines'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR COALESCE(has_any_column_privilege(current_user, to_regclass('purchase_orders'),
                                                           'UPDATE'), FALSE)
                      OR COALESCE(has_any_column_privilege(current_user, to_regclass('purchase_order_lines'),
                                                           'UPDATE'), FALSE)
                      OR COALESCE(has_table_privilege(current_user, to_regclass('purchase_order_confirmations'),
                                                      'DELETE,TRUNCATE'), FALSE)
                      -- Koreksi PO (0019): a cancellation is add-only.
                      OR COALESCE(has_table_privilege(current_user, to_regclass('purchase_order_cancellations'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR COALESCE(has_any_column_privilege(current_user, to_regclass('purchase_order_cancellations'),
                                                           'UPDATE'), FALSE)
                      -- PO lama (0020): closures are only read here.
                      OR COALESCE(has_table_privilege(current_user, to_regclass('purchase_order_closures'),
                                                      'INSERT,UPDATE,DELETE,TRUNCATE'), FALSE)
                      -- Surat jalan ke PO (0021): a match is add-only.
                      OR COALESCE(has_table_privilege(current_user, to_regclass('purchase_order_receipts'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR COALESCE(has_any_column_privilege(current_user, to_regclass('purchase_order_receipts'),
                                                           'UPDATE'), FALSE)
                      -- Produk (0022): a product is made inactive, never deleted; recipe lines are
                      -- replaced, never rewritten in place.
                      OR COALESCE(has_table_privilege(current_user, to_regclass('products'),
                                                      'DELETE,TRUNCATE'), FALSE)
                      OR COALESCE(has_table_privilege(current_user, to_regclass('product_materials'),
                                                      'UPDATE,TRUNCATE'), FALSE)
                      OR COALESCE(has_any_column_privilege(current_user, to_regclass('product_materials'),
                                                           'UPDATE'), FALSE)
                      -- HPP (0023): costs are settings, never truncated; work lines are replaced.
                      OR COALESCE(has_table_privilege(current_user, to_regclass('cost_rates'),
                                                      'TRUNCATE'), FALSE)
                      OR COALESCE(has_table_privilege(current_user, to_regclass('product_work'),
                                                      'UPDATE,TRUNCATE'), FALSE)
                      OR COALESCE(has_any_column_privilege(current_user, to_regclass('product_work'),
                                                           'UPDATE'), FALSE)
                      -- Penjualan (0025): orders, notes and payments are add-only; an order is
                      -- only marked cancelled. With 0027 only a customer's data fields and the
                      -- day of an order, a note or a payment may change (logged in sales_changes).
                      OR COALESCE(has_table_privilege(current_user, to_regclass('customers'),
                                                      'INSERT,UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR EXISTS (SELECT 1 FROM pg_attribute a
                                 WHERE a.attrelid = to_regclass('customers') AND a.attnum > 0
                                   AND NOT a.attisdropped
                                   -- 0032: hidden_at, set by `hapus pelanggan` (Owner only).
                                   AND a.attname NOT IN ('name', 'address', 'city', 'notes', 'phone', 'hidden_at')
                                   AND has_column_privilege(current_user, a.attrelid, a.attnum, 'UPDATE'))
                      OR COALESCE(has_table_privilege(current_user, to_regclass('sales_orders'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR EXISTS (SELECT 1 FROM pg_attribute a
                                 WHERE a.attrelid = to_regclass('sales_orders') AND a.attnum > 0
                                   AND NOT a.attisdropped
                                   AND a.attname NOT IN ('cancelled_at', 'cancelled_by_actor_reference',
                                                         'order_date')
                                   AND has_column_privilege(current_user, a.attrelid, a.attnum, 'UPDATE'))
                      OR COALESCE(has_table_privilege(current_user, to_regclass('sales_order_lines'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR COALESCE(has_table_privilege(current_user, to_regclass('sales_notes'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR EXISTS (SELECT 1 FROM pg_attribute a
                                 WHERE a.attrelid = to_regclass('sales_notes') AND a.attnum > 0
                                   AND NOT a.attisdropped AND a.attname <> 'note_date'
                                   AND has_column_privilege(current_user, a.attrelid, a.attnum, 'UPDATE'))
                      OR COALESCE(has_table_privilege(current_user, to_regclass('sales_note_lines'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR COALESCE(has_any_column_privilege(current_user, to_regclass('sales_note_lines'),
                                                           'UPDATE'), FALSE)
                      OR COALESCE(has_table_privilege(current_user, to_regclass('sales_payments'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR EXISTS (SELECT 1 FROM pg_attribute a
                                 WHERE a.attrelid = to_regclass('sales_payments') AND a.attnum > 0
                                   AND NOT a.attisdropped
                                   AND a.attname NOT IN ('paid_on', 'cancelled_at', 'cancelled_by_actor_reference')
                                   AND has_column_privilege(current_user, a.attrelid, a.attnum, 'UPDATE'))
                      OR COALESCE(has_table_privilege(current_user, to_regclass('sales_changes'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR COALESCE(has_any_column_privilege(current_user, to_regclass('sales_changes'),
                                                           'UPDATE'), FALSE)
                      -- Stok barang jadi (0024): movements are add-only.
                      OR COALESCE(has_table_privilege(current_user, to_regclass('product_stock_movements'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR COALESCE(has_any_column_privilege(current_user, to_regclass('product_stock_movements'),
                                                           'UPDATE'), FALSE)
                      -- Keuangan (0028): wallets and categories are never removed; only a
                      -- wallet's sales method changes; entries are add-only, only marked cancelled.
                      -- With 0034 a wallet is also renamed and closed, each change kept.
                      OR COALESCE(has_table_privilege(current_user, to_regclass('finance_wallets'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR EXISTS (SELECT 1 FROM pg_attribute a
                                 WHERE a.attrelid = to_regclass('finance_wallets') AND a.attnum > 0
                                   AND NOT a.attisdropped
                                   AND a.attname NOT IN ('sales_method', 'closed_at', 'closed_by_actor_reference')
                                   AND NOT (a.attname = 'name'
                                            AND to_regclass('finance_wallet_changes') IS NOT NULL)
                                   AND has_column_privilege(current_user, a.attrelid, a.attnum, 'UPDATE'))
                      OR COALESCE(has_table_privilege(current_user, to_regclass('finance_wallet_changes'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR COALESCE(has_any_column_privilege(current_user, to_regclass('finance_wallet_changes'),
                                                           'UPDATE'), FALSE)
                      OR COALESCE(has_table_privilege(current_user, to_regclass('finance_categories'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR COALESCE(has_any_column_privilege(current_user, to_regclass('finance_categories'),
                                                           'UPDATE'), FALSE)
                      OR COALESCE(has_table_privilege(current_user, to_regclass('finance_entries'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR EXISTS (SELECT 1 FROM pg_attribute a
                                 WHERE a.attrelid = to_regclass('finance_entries') AND a.attnum > 0
                                   AND NOT a.attisdropped
                                   AND a.attname NOT IN ('cancelled_at', 'cancelled_by_actor_reference',
                                                         'category_id', 'category_changed_at',
                                                         'category_changed_by_actor_reference')
                                   AND has_column_privilege(current_user, a.attrelid, a.attnum, 'UPDATE'))
                      -- Impor e-Statement (0029): imports are add-only, only marked cancelled.
                      OR COALESCE(has_table_privilege(current_user, to_regclass('finance_imports'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR EXISTS (SELECT 1 FROM pg_attribute a
                                 WHERE a.attrelid = to_regclass('finance_imports') AND a.attnum > 0
                                   AND NOT a.attisdropped
                                   AND a.attname NOT IN ('cancelled_at', 'cancelled_by_actor_reference')
                                   AND has_column_privilege(current_user, a.attrelid, a.attnum, 'UPDATE'))
                      -- Utang (0037): debts and their entries are add-only, only marked cancelled.
                      OR COALESCE(has_table_privilege(current_user, to_regclass('debts'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR COALESCE(has_table_privilege(current_user, to_regclass('debt_entries'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR EXISTS (SELECT 1 FROM pg_attribute a
                                 WHERE a.attrelid IN (to_regclass('debts'), to_regclass('debt_entries'))
                                   AND a.attnum > 0 AND NOT a.attisdropped
                                   AND a.attname NOT IN ('cancelled_at', 'cancelled_by_actor_reference')
                                   AND has_column_privilege(current_user, a.attrelid, a.attnum, 'UPDATE'))
                      -- Saran bulanan (0038): reports are added once; only sent_at is filled in.
                      OR COALESCE(has_table_privilege(current_user, to_regclass('advice_reports'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR EXISTS (SELECT 1 FROM pg_attribute a
                                 WHERE a.attrelid = to_regclass('advice_reports') AND a.attnum > 0
                                   AND NOT a.attisdropped AND a.attname <> 'sent_at'
                                   AND has_column_privilege(current_user, a.attrelid, a.attnum, 'UPDATE'))
                      -- Pengetahuan (0042): documents and parts are added once; a document is only hidden
                      -- and, after 0043, its summary filled in.
                      OR COALESCE(has_table_privilege(current_user, to_regclass('knowledge_documents'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR EXISTS (SELECT 1 FROM pg_attribute a
                                 WHERE a.attrelid = to_regclass('knowledge_documents') AND a.attnum > 0
                                   AND NOT a.attisdropped
                                   AND a.attname NOT IN ('hidden_at', 'hidden_by_actor_reference', 'summary',
                                                         'summarized_at')
                                   AND has_column_privilege(current_user, a.attrelid, a.attnum, 'UPDATE'))
                      OR COALESCE(has_table_privilege(current_user, to_regclass('knowledge_parts'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR COALESCE(has_any_column_privilege(current_user, to_regclass('knowledge_parts'),
                                                           'UPDATE'), FALSE)
                      -- Kampanye (0041): plans are added once; only an item's done_at is filled in.
                      OR COALESCE(has_table_privilege(current_user, to_regclass('campaign_plans'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR COALESCE(has_any_column_privilege(current_user, to_regclass('campaign_plans'),
                                                           'UPDATE'), FALSE)
                      OR COALESCE(has_table_privilege(current_user, to_regclass('campaign_items'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR EXISTS (SELECT 1 FROM pg_attribute a
                                 WHERE a.attrelid = to_regclass('campaign_items') AND a.attnum > 0
                                   AND NOT a.attisdropped
                                   AND a.attname NOT IN ('done_at', 'done_by_actor_reference')
                                   AND has_column_privilege(current_user, a.attrelid, a.attnum, 'UPDATE'))
                      -- Gambar produk (0040): rows are added once, never rewritten or removed.
                      OR COALESCE(has_table_privilege(current_user, to_regclass('product_images'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR COALESCE(has_any_column_privilege(current_user, to_regclass('product_images'),
                                                           'UPDATE'), FALSE)
                      -- Pembuat Konten (0039): drafts are added once; only the moment used is filled in.
                      OR COALESCE(has_table_privilege(current_user, to_regclass('content_drafts'),
                                                      'UPDATE,DELETE,TRUNCATE'), FALSE)
                      OR EXISTS (SELECT 1 FROM pg_attribute a
                                 WHERE a.attrelid = to_regclass('content_drafts') AND a.attnum > 0
                                   AND NOT a.attisdropped
                                   AND a.attname NOT IN ('used_at', 'used_by_actor_reference')
                                   AND has_column_privilege(current_user, a.attrelid, a.attnum, 'UPDATE'))
                      -- Akun web (0036): accounts are never deleted; sessions never rewritten.
                      OR COALESCE(has_table_privilege(current_user, to_regclass('web_accounts'),
                                                      'DELETE,TRUNCATE'), FALSE)
                      OR COALESCE(has_table_privilege(current_user, to_regclass('web_sessions'),
                                                      'UPDATE,TRUNCATE'), FALSE)
                      OR COALESCE(has_any_column_privilege(current_user, to_regclass('web_sessions'),
                                                           'UPDATE'), FALSE)
                      -- Memori pilihan (0031): added, counted and removed; never rewritten.
                      OR COALESCE(has_table_privilege(current_user, to_regclass('choice_memories'),
                                                      'TRUNCATE'), FALSE)
                      OR EXISTS (SELECT 1 FROM pg_attribute a
                                 WHERE a.attrelid = to_regclass('choice_memories') AND a.attnum > 0
                                   AND NOT a.attisdropped
                                   AND a.attname NOT IN ('use_count', 'last_used_at')
                                   AND has_column_privilege(current_user, a.attrelid, a.attnum, 'UPDATE'))
                    FROM pg_roles r, pg_class c
                    WHERE r.rolname = current_user AND c.oid = 'material_receipts'::regclass
                """).fetchone()
                if row is None or row[0]:
                    raise PermissionError("goods receipt runtime database role is overprivileged")
                connection.execute("SELECT pg_advisory_xact_lock(%s)", (_LOCK_KEY,))
                yield _Transaction(connection)


def _key(name):
    # Same normalization as the unique index lower(btrim(name)); inner spaces
    # are collapsed before a name is stored.
    return " ".join(name.split()).lower()


def _loose(sql):
    """SQL for a supplier name without PT / CV / UD, case, spaces and punctuation:
    'PT. UNIVERSAL JASA KEMAS' and 'PT Universal Jasa Kemas' are one supplier."""
    return (f"regexp_replace(regexp_replace(lower({sql}), '^[[:space:]]*(pt|cv|ud)[.[:space:]]+', ''), "
            "'[^a-z0-9]+', '', 'g')")


class _Twin(Exception):
    """Rolls back a customer change that would make two customers with one name and town."""


class _Transaction:
    def __init__(self, connection):
        self.connection = connection
        self._cancellations = None
        self._order_cancellations = None

    def _live(self, alias="r"):
        """SQL keeping only delivery notes that were not cancelled (migration 0016, once applied)."""
        if self._cancellations is None:
            self._cancellations = self.connection.execute(
                "SELECT to_regclass('receipt_cancellations') IS NOT NULL").fetchone()[0]
        if not self._cancellations:
            return ""
        return f" AND NOT EXISTS (SELECT 1 FROM receipt_cancellations x WHERE x.receipt_id = {alias}.receipt_id)"

    def _one(self, sql, parameters=()):
        with self.connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(sql, parameters)
            return cursor.fetchone()

    def owner(self):
        return self.connection.execute(
            "SELECT telegram_user_id, active FROM business_owner WHERE singleton = TRUE"
        ).fetchone()

    def active_member(self, user_id):
        """(role, display name) of an active Admin / Karyawan, else None."""
        return self.connection.execute(
            "SELECT role, display_name FROM business_members "
            "WHERE telegram_user_id = %s AND status = 'active'",
            (user_id,),
        ).fetchone()

    # ---- Akun web (0036) ----
    def web_accounts_ready(self):
        return self.connection.execute("SELECT to_regclass('web_sessions') IS NOT NULL").fetchone()[0]

    def web_people(self):
        """(user_id, role, name) of the Owner and every active Admin and Karyawan, Owner first."""
        owner = self.owner()
        rows = [] if owner is None or owner[1] is not True else [(owner[0], "owner", "Owner")]
        rows += self.connection.execute(
            "SELECT telegram_user_id, role, display_name FROM business_members WHERE status = 'active' "
            "ORDER BY lower(display_name), telegram_user_id").fetchall()
        return rows

    def web_account(self, user_id=None, username=None):
        """(user_id, username, password_hash, must_change, failed_count, locked) or None; locked: still locked."""
        column, value = ("user_id", user_id) if username is None else ("username", username)
        return self.connection.execute(
            f"SELECT user_id, username, password_hash, must_change, failed_count, "
            f"COALESCE(locked_until > clock_timestamp(), FALSE) FROM web_accounts WHERE {column} = %s",
            (value,)).fetchone()

    def username_taken(self, username, user_id):
        return self.connection.execute(
            "SELECT EXISTS (SELECT 1 FROM web_accounts WHERE username = %s AND user_id <> %s)",
            (username, user_id)).fetchone()[0]

    def save_web_account(self, user_id, username, password_hash, must_change, actor_reference):
        """Add or change a person's account; their sessions end (a new password signs everyone out)."""
        self.connection.execute(
            """INSERT INTO web_accounts (user_id, username, password_hash, must_change, updated_by_actor_reference)
               VALUES (%s, %s, %s, %s, %s)
               ON CONFLICT (user_id) DO UPDATE SET username = EXCLUDED.username,
                   password_hash = EXCLUDED.password_hash, must_change = EXCLUDED.must_change,
                   failed_count = 0, locked_until = NULL, updated_at = clock_timestamp(),
                   updated_by_actor_reference = EXCLUDED.updated_by_actor_reference""",
            (user_id, username, password_hash, must_change, actor_reference))
        self.connection.execute("DELETE FROM web_sessions WHERE user_id = %s", (user_id,))

    def web_login_failed(self, user_id, lock_after, lock_minutes):
        self.connection.execute(
            """UPDATE web_accounts SET failed_count = failed_count + 1,
                   locked_until = CASE WHEN failed_count + 1 >= %s
                                       THEN clock_timestamp() + make_interval(mins => %s) ELSE locked_until END
               WHERE user_id = %s""", (lock_after, lock_minutes, user_id))

    def web_login_passed(self, user_id):
        self.connection.execute(
            "UPDATE web_accounts SET failed_count = 0, locked_until = NULL WHERE user_id = %s", (user_id,))

    def add_web_session(self, token_hash, user_id, csrf, seconds):
        self.connection.execute("DELETE FROM web_sessions WHERE expires_at <= clock_timestamp()")
        self.connection.execute(
            "INSERT INTO web_sessions (token_hash, user_id, csrf, expires_at) "
            "VALUES (%s, %s, %s, clock_timestamp() + make_interval(secs => %s))",
            (token_hash, user_id, csrf, seconds))

    def web_session(self, token_hash):
        """(user_id, csrf, must_change) of a live session, else None."""
        return self.connection.execute(
            "SELECT s.user_id, s.csrf, a.must_change FROM web_sessions s JOIN web_accounts a USING (user_id) "
            "WHERE s.token_hash = %s AND s.expires_at > clock_timestamp()", (token_hash,)).fetchone()

    def end_web_session(self, token_hash):
        self.connection.execute("DELETE FROM web_sessions WHERE token_hash = %s", (token_hash,))

    def clock(self):
        return self.connection.execute("SELECT clock_timestamp()").fetchone()[0]

    def last_message_id(self, owner_id):
        return self.connection.execute(
            "SELECT COALESCE(max(message_id), 0) FROM goods_receipt_confirmations WHERE owner_id = %s",
            (owner_id,),
        ).fetchone()[0]

    def supersede_pending(self, owner_id):
        self.connection.execute(
            "UPDATE goods_receipt_confirmations SET state = 'superseded' "
            "WHERE owner_id = %s AND state = 'pending'",
            (owner_id,),
        )

    def by_message(self, owner_id, message_id):
        return self._one(
            "SELECT * FROM goods_receipt_confirmations WHERE owner_id = %s AND message_id = %s",
            (owner_id, message_id),
        )

    def pending_confirmation(self, owner_id):
        """The person's one pending goods draft, locked, else None."""
        return self._one("SELECT * FROM goods_receipt_confirmations WHERE owner_id = %s AND state = 'pending' "
                         "FOR UPDATE", (owner_id,))

    def set_snapshot(self, token, snapshot):
        """Store the PO picks of a pending draft (rencana 8d lanjutan)."""
        self.connection.execute(
            "UPDATE goods_receipt_confirmations SET snapshot = %s WHERE token = %s AND state = 'pending'",
            (Jsonb(snapshot), token))

    def by_token(self, token):
        return self._one("SELECT * FROM goods_receipt_confirmations WHERE token = %s FOR UPDATE", (token,))

    def add_confirmation(self, row):
        self.connection.execute(
            """INSERT INTO goods_receipt_confirmations
               (token, owner_id, chat_id, message_id, snapshot, created_at, expires_at, state)
               VALUES (%s,%s,%s,%s,%s,%s,%s,'pending')""",
            (row["token"], row["owner_id"], row["chat_id"], row["message_id"],
             Jsonb(row["snapshot"]), row["created_at"], row["expires_at"]),
        )

    def material_state(self, name, unit):
        """None for a new material, else whether the existing one is active."""
        row = self.connection.execute(
            "SELECT is_active FROM material_stock WHERE lower(btrim(name)) = %s AND unit = %s",
            (_key(name), unit),
        ).fetchone()
        return None if row is None else row[0]

    def stock(self):
        return self.connection.execute(
            "SELECT name, stock_qty, unit FROM material_stock WHERE is_active "
            "ORDER BY lower(name), unit"
        ).fetchall()

    def _material(self, name, unit, now):
        found = self.connection.execute(
            "SELECT material_id, stock_qty, is_active FROM material_stock "
            "WHERE lower(btrim(name)) = %s AND unit = %s FOR UPDATE",
            (_key(name), unit),
        ).fetchone()
        if found is not None:
            if not found[2]:
                raise ValueError("material is inactive")
            return found[0], found[1]
        material_id = uuid4()
        self.connection.execute(
            """INSERT INTO material_stock (material_id, name, stock_qty, unit, is_active, updated_at)
               VALUES (%s, %s, 0, %s, TRUE, %s)""",
            (material_id, " ".join(name.split()), unit, now),
        )
        return material_id, Decimal(0)

    def post_receipt(self, row, actor_reference, matches=()):
        """matches: per item, the PO line (dict with order_id, line_number) it goes to, or None."""
        snapshot = row["snapshot"]
        matches = list(matches) or [None] * len(snapshot["items"])
        now = self.clock()
        receipt_id = uuid4()
        self.connection.execute(
            """INSERT INTO material_receipts
               (receipt_id, supplier_name, document_number, document_date, received_at,
                source_asset_reference, status, version, confirmed_version, confirmed_at,
                confirmation_actor_reference, created_by_actor_reference)
               VALUES (%s,%s,%s,%s,%s,%s,'POSTED',1,1,%s,%s,%s)""",
            (receipt_id, snapshot["supplier"], snapshot["document_number"],
             snapshot["document_date"], now,
             f"telegram-form:{row['chat_id']}:{row['message_id']}",
             now, actor_reference, actor_reference),
        )
        for number, item in enumerate(snapshot["items"], 1):
            quantity = Decimal(item["qty"])
            material_id, before = self._material(item["name"], item["unit"], now)
            full, per_colly, loose = colly_layout(item)
            item_id = uuid4()
            price = None if item["price"] is None else Decimal(item["price"])
            self.connection.execute(
                """INSERT INTO material_receipt_items
                   (receipt_item_id, receipt_id, line_number, candidate_material_description,
                    canonical_display_name, material_id, full_colly_count, qty_per_full_colly,
                    partial_qty, total_qty, unit, status, unit_price, line_total)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'POSTED',%s,%s)""",
                # Database formula: total = full colly x qty per colly + loose qty.
                # As written on the note; the stock name may be the uniform one.
                (item_id, receipt_id, number, item.get("written", item["name"]), " ".join(item["name"].split()),
                 material_id, full, per_colly, loose, quantity, item["unit"], price, line_total(item)),
            )
            if matches[number - 1] is not None:
                self.connection.execute(
                    "INSERT INTO purchase_order_receipts (receipt_item_id, order_id, line_number, matched_at) "
                    "VALUES (%s, %s, %s, %s)",
                    (item_id, matches[number - 1]["order_id"], matches[number - 1]["line_number"], now))
            after = before + quantity
            self.connection.execute(
                """INSERT INTO inventory_movements
                   (movement_id, material_id, movement_type, quantity_delta, unit,
                    source_receipt_item_id, occurred_at, posting_actor_reference,
                    balance_before, balance_after)
                   VALUES (%s,%s,'RECEIPT',%s,%s,%s,%s,%s,%s,%s)""",
                (uuid4(), material_id, quantity, item["unit"], item_id, now,
                 actor_reference, before, after),
            )
            self.connection.execute(
                "UPDATE material_stock SET stock_qty = %s, updated_at = %s WHERE material_id = %s",
                (after, now, material_id),
            )
        return receipt_id

    # Preview warnings (rencana no 6a).

    def same_document(self, supplier, document_number, by_supplier_list):
        """(document date, saved at, supplier as written, same supplier?) of posted receipts
        with this number from any supplier, this supplier first (rencana 6c)."""
        # Inner spaces too: older receipts may keep "Acme  Paper" as written.
        same_supplier = ("lower(regexp_replace(btrim(r.supplier_name), '[[:space:]]+', ' ', 'g')) "
                         "= lower(regexp_replace(btrim(%(supplier)s), '[[:space:]]+', ' ', 'g'))")
        if by_supplier_list:
            # Any spelling of the same supplier on the list (migration 0013).
            same_supplier = f"""({same_supplier} OR EXISTS (
                SELECT 1 FROM supplier_names a JOIN supplier_names b ON a.supplier_id = b.supplier_id
                WHERE a.name_key = supplier_name_key(r.supplier_name)
                  AND b.name_key = supplier_name_key(%(supplier)s)))"""
        return self.connection.execute(
            f"""SELECT r.document_date, r.received_at, r.supplier_name, ({same_supplier}) AS same
                FROM material_receipts r
                WHERE r.status = 'POSTED'
                  AND lower(regexp_replace(btrim(r.document_number), '[[:space:]]+', ' ', 'g'))
                      = lower(regexp_replace(btrim(%(number)s), '[[:space:]]+', ' ', 'g')){self._live()}
                ORDER BY same DESC, r.received_at DESC""",
            {"supplier": supplier, "number": document_number},
        ).fetchall()

    def material_history(self, name, unit):
        """(last unit price, largest quantity in one receipt) of a material, None when unknown."""
        live = self._live()
        row = self.connection.execute(
            f"""SELECT
                 (SELECT i.unit_price FROM material_receipt_items i JOIN material_receipts r USING (receipt_id)
                  WHERE i.material_id = m.material_id AND i.unit_price IS NOT NULL AND r.status = 'POSTED'{live}
                  ORDER BY r.received_at DESC, i.line_number DESC LIMIT 1),
                 (SELECT max(per_receipt) FROM (
                    -- A delivery note may list one material on several lines.
                    SELECT sum(i.total_qty) AS per_receipt
                    FROM material_receipt_items i JOIN material_receipts r USING (receipt_id)
                    WHERE i.material_id = m.material_id AND r.status = 'POSTED'{live}
                    GROUP BY r.receipt_id) totals)
               FROM material_stock m WHERE lower(btrim(m.name)) = %s AND m.unit = %s""",
            (_key(name), unit),
        ).fetchone()
        return (None, None) if row is None else (row[0], row[1])

    # Laporan pembelian (rencana No 8, docs/business/laporan_pembelian.md).

    def _supplier_shown(self):
        """SQL for the supplier as listed (No 4, once 0013 exists), else as written."""
        found = self.connection.execute("SELECT to_regclass('supplier_names') IS NOT NULL").fetchone()[0]
        if not found:
            return "r.supplier_name", ""
        return ("COALESCE(s.name, r.supplier_name)",
                " LEFT JOIN supplier_names n ON n.name_key = supplier_name_key(r.supplier_name)"
                " LEFT JOIN suppliers s ON s.supplier_id = n.supplier_id")

    def purchase_lines(self, start, end):
        """(receipt id, supplier, material, unit, qty, unit price, line total) of the
        delivery notes saved in [start, end) WIB days that were not cancelled."""
        supplier, joins = self._supplier_shown()
        return self.connection.execute(
            f"""SELECT r.receipt_id, {supplier}, COALESCE(m.name, i.canonical_display_name), i.unit,
                      i.total_qty, i.unit_price, i.line_total
               FROM material_receipts r
               JOIN material_receipt_items i ON i.receipt_id = r.receipt_id
               LEFT JOIN material_stock m ON m.material_id = i.material_id{joins}
               WHERE r.status = 'POSTED'{self._live()}
                 AND r.received_at >= (%s::date)::timestamp AT TIME ZONE 'Asia/Jakarta'
                 AND r.received_at < (%s::date)::timestamp AT TIME ZONE 'Asia/Jakarta'
               ORDER BY r.received_at, r.receipt_id, i.line_number""",
            (start, end),
        ).fetchall()

    def purchase_total(self, start, end):
        """Sum of the priced lines of live notes saved in [start, end) WIB days."""
        return self.connection.execute(
            f"""SELECT COALESCE(sum(i.line_total), 0)
               FROM material_receipts r JOIN material_receipt_items i ON i.receipt_id = r.receipt_id
               WHERE r.status = 'POSTED'{self._live()}
                 AND r.received_at >= (%s::date)::timestamp AT TIME ZONE 'Asia/Jakarta'
                 AND r.received_at < (%s::date)::timestamp AT TIME ZONE 'Asia/Jakarta'""",
            (start, end),
        ).fetchone()[0]

    # Pemakaian bahan (rencana F2, docs/business/pemakaian_bahan.md).

    def usage_lines(self, start, end):
        """(count id, material, unit, quantity delta) of the sisa bahan counts made in [start, end) WIB
        days: negative is usage, positive more than the system had. A count that changed nothing is one
        row of (count id, None, None, None), so it is still counted; an update stok of finished goods only
        (no material line) is not a sisa bahan count."""
        return self.connection.execute(
            """SELECT c.count_id, s.name, m.unit, m.quantity_delta
               FROM stock_counts c
               LEFT JOIN (stock_count_lines l
                          JOIN inventory_movements m ON m.source_count_line_id = l.count_line_id
                          JOIN material_stock s ON s.material_id = m.material_id)
                 ON l.count_id = c.count_id
               WHERE EXISTS (SELECT 1 FROM stock_count_lines x WHERE x.count_id = c.count_id)
                 AND c.counted_at >= (%s::date)::timestamp AT TIME ZONE 'Asia/Jakarta'
                 AND c.counted_at < (%s::date)::timestamp AT TIME ZONE 'Asia/Jakarta'
               ORDER BY c.counted_at, s.name""",
            (start, end),
        ).fetchall()

    # Ekspor Excel (rencana F4, docs/business/ekspor_excel.md).

    def export_lines(self, start, end, limit):
        """One row per delivery-note line saved in [start, end) WIB days, oldest first.

        (receipt id, document date, saved at, supplier, number, material, qty, unit,
        full colly, per colly, unit price, line total, cancelled).
        """
        cancelled = ("EXISTS (SELECT 1 FROM receipt_cancellations x WHERE x.receipt_id = r.receipt_id)"
                     if self._live() else "FALSE")
        return self.connection.execute(
            f"""SELECT r.receipt_id, r.document_date, r.received_at, r.supplier_name, r.document_number,
                      COALESCE(i.canonical_display_name, m.name), i.total_qty, i.unit, i.full_colly_count,
                      i.qty_per_full_colly, i.unit_price, i.line_total, {cancelled}
               FROM material_receipts r
               JOIN material_receipt_items i ON i.receipt_id = r.receipt_id
               LEFT JOIN material_stock m ON m.material_id = i.material_id
               WHERE r.status = 'POSTED'
                 AND r.received_at >= (%s::date)::timestamp AT TIME ZONE 'Asia/Jakarta'
                 AND r.received_at < (%s::date)::timestamp AT TIME ZONE 'Asia/Jakarta'
               ORDER BY r.received_at, r.receipt_id, i.line_number LIMIT %s""",
            (start, end, limit),
        ).fetchall()

    # Riwayat harga (rencana F3, docs/business/riwayat_harga.md).

    def all_materials(self):
        """(material_id, name, unit) of every material, also inactive ones, by name."""
        return self.connection.execute(
            "SELECT material_id, name, unit FROM material_stock ORDER BY lower(name), unit"
        ).fetchall()

    def price_history(self, material_id, limit):
        """(day, supplier, number, unit price, quantity) of a material per delivery note, newest first.

        A note listing the material on several priced lines counts once: its
        quantity is summed and its price is the average weighted by quantity.
        Notes that were cancelled and lines without a price are left out; day is
        the note's date, else the day it was saved (WIB).
        """
        return self.connection.execute(
            f"""SELECT COALESCE(r.document_date, (r.received_at AT TIME ZONE 'Asia/Jakarta')::date),
                      r.supplier_name, r.document_number,
                      round(sum(i.line_total) / sum(i.total_qty)), sum(i.total_qty)
               FROM material_receipt_items i JOIN material_receipts r USING (receipt_id)
               WHERE i.material_id = %s AND i.unit_price IS NOT NULL AND r.status = 'POSTED'{self._live()}
               GROUP BY r.receipt_id
               ORDER BY r.received_at DESC, r.receipt_id LIMIT %s""",
            (material_id, limit),
        ).fetchall()

    def last_prices(self):
        """(name, unit, last unit price, day, supplier) of every active material with a price."""
        return self.connection.execute(
            f"""SELECT DISTINCT ON (lower(m.name), m.unit) m.name, m.unit, i.unit_price,
                      COALESCE(r.document_date, (r.received_at AT TIME ZONE 'Asia/Jakarta')::date),
                      r.supplier_name
               FROM material_stock m
               JOIN material_receipt_items i ON i.material_id = m.material_id
               JOIN material_receipts r ON r.receipt_id = i.receipt_id
               WHERE m.is_active AND i.unit_price IS NOT NULL AND r.status = 'POSTED'{self._live()}
               ORDER BY lower(m.name), m.unit, r.received_at DESC, i.line_number DESC"""
        ).fetchall()

    # Koreksi barang masuk (rencana no 6b, migration 0016).

    def recent_receipts(self, limit):
        """(receipt_id, supplier, number, document date, saved at, lines) of the newest live notes."""
        return self.connection.execute(
            f"""SELECT r.receipt_id, r.supplier_name, r.document_number, r.document_date, r.received_at,
                      (SELECT count(*) FROM material_receipt_items i WHERE i.receipt_id = r.receipt_id)
               FROM material_receipts r WHERE r.status = 'POSTED'{self._live()}
               ORDER BY r.received_at DESC, r.receipt_id LIMIT %s""",
            (limit,),
        ).fetchall()

    def receipts_by_prefix(self, prefix, limit):
        """Rows as recent_receipts for posted notes whose No. catatan (hex digits, no hyphens) starts with prefix."""
        return self.connection.execute(
            """SELECT r.receipt_id, r.supplier_name, r.document_number, r.document_date, r.received_at,
                      (SELECT count(*) FROM material_receipt_items i WHERE i.receipt_id = r.receipt_id)
               FROM material_receipts r
               WHERE r.status = 'POSTED' AND replace(r.receipt_id::text, '-', '') LIKE %s
               ORDER BY r.received_at DESC, r.receipt_id LIMIT %s""",
            (prefix + "%", limit),
        ).fetchall()

    def cancellation(self, receipt_id, lock=False):
        """The note, its lines and what cancelling does to each material's stock; None if unknown."""
        receipt = self._one(
            """SELECT r.receipt_id, r.supplier_name, r.document_number, r.document_date, r.received_at,
                      c.cancelled_at
               FROM material_receipts r LEFT JOIN receipt_cancellations c USING (receipt_id)
               WHERE r.receipt_id = %s AND r.status = 'POSTED'""",
            # The note is not row-locked (the role may not update it): the
            # advisory lock serializes requests and its primary key stops a
            # second cancellation.
            (receipt_id,),
        )
        if receipt is None:
            return None
        with self.connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """SELECT receipt_item_id, line_number, canonical_display_name AS name, material_id,
                          total_qty AS qty, unit, unit_price AS price
                   FROM material_receipt_items WHERE receipt_id = %s ORDER BY line_number""",
                (receipt_id,),
            )
            items = cursor.fetchall()
            cursor.execute(
                """SELECT m.material_id, m.name, m.unit, m.stock_qty AS stock,
                          (SELECT max(c.counted_at) FROM stock_count_lines l JOIN stock_counts c USING (count_id)
                           WHERE l.material_id = m.material_id AND c.counted_at > %s) AS counted_at
                   FROM material_stock m WHERE m.material_id = ANY(%s)
                   ORDER BY lower(m.name), m.unit""" + (" FOR UPDATE OF m" if lock else ""),
                (receipt["received_at"], [item["material_id"] for item in items]),
            )
            materials = cursor.fetchall()
        for material in materials:
            material["qty"] = sum((item["qty"] for item in items if item["material_id"] == material["material_id"]),
                                  Decimal(0))
        return dict(receipt, items=items, materials=materials)

    def cancel_receipt(self, plan, actor_reference):
        """Record the cancellation; stock goes back for every material not counted since."""
        now = self.clock()
        self.connection.execute(
            "INSERT INTO receipt_cancellations (receipt_id, cancelled_at, cancelled_by_actor_reference) "
            "VALUES (%s, %s, %s)",
            (plan["receipt_id"], now, actor_reference),
        )
        stock = {m["material_id"]: m["stock"] for m in plan["materials"] if m["counted_at"] is None}
        for item in plan["items"]:
            if item["material_id"] not in stock:
                continue
            before = stock[item["material_id"]]
            after = before - item["qty"]
            if after < 0:
                raise ValueError("stock would go below zero")
            self.connection.execute(
                """INSERT INTO inventory_movements
                   (movement_id, material_id, movement_type, quantity_delta, unit,
                    source_cancelled_item_id, occurred_at, posting_actor_reference,
                    balance_before, balance_after)
                   VALUES (%s,%s,'RECEIPT_CANCEL',%s,%s,%s,%s,%s,%s,%s)""",
                (uuid4(), item["material_id"], -item["qty"], item["unit"], item["receipt_item_id"], now,
                 actor_reference, before, after),
            )
            stock[item["material_id"]] = after
        for material_id, quantity in stock.items():
            self.connection.execute(
                "UPDATE material_stock SET stock_qty = %s, updated_at = %s WHERE material_id = %s",
                (quantity, now, material_id),
            )

    def active_admins(self):
        return [row[0] for row in self.connection.execute(
            "SELECT telegram_user_id FROM business_members "
            "WHERE status = 'active' AND role = 'admin' ORDER BY telegram_user_id"
        ).fetchall()]

    # Supplier list (migration 0013, docs/business/daftar_supplier.md).

    def supplier_by_name(self, name):
        """The spelling's row with its supplier's name, or None if never seen."""
        return self._one(
            """SELECT n.name_id, n.sample_name, n.supplier_id, s.name AS supplier_name
               FROM supplier_names n LEFT JOIN suppliers s USING (supplier_id)
               WHERE n.name_key = supplier_name_key(%s)""",
            (name,),
        )

    def supplier_name(self, name_id):
        return self._one(
            """SELECT n.name_id, n.sample_name, n.supplier_id, s.name AS supplier_name
               FROM supplier_names n LEFT JOIN suppliers s USING (supplier_id)
               WHERE n.name_id = %s FOR UPDATE OF n""",
            (name_id,),
        )

    def supplier(self, supplier_id):
        row = self.connection.execute(
            "SELECT name FROM suppliers WHERE supplier_id = %s AND merged_into_supplier_id IS NULL FOR UPDATE",
            (supplier_id,)).fetchone()
        return None if row is None else row[0]

    def suppliers(self):
        """(supplier_id, name) of every supplier, by name."""
        return self.connection.execute(
            "SELECT supplier_id, name FROM suppliers WHERE merged_into_supplier_id IS NULL "
            "ORDER BY supplier_name_key(name), supplier_id"
        ).fetchall()

    def supplier_counts(self):
        """(supplier_id, name, number of delivery notes) of every supplier in use, by name."""
        return self.connection.execute(
            f"""SELECT s.supplier_id, s.name, count(r.receipt_id)
               FROM suppliers s
               LEFT JOIN supplier_names n ON n.supplier_id = s.supplier_id
               LEFT JOIN material_receipts r ON supplier_name_key(r.supplier_name) = n.name_key{self._live()}
               WHERE s.merged_into_supplier_id IS NULL
               GROUP BY s.supplier_id, s.name
               ORDER BY supplier_name_key(s.name), s.supplier_id"""
        ).fetchall()

    def pending_names(self):
        """(name_id, written name, number of delivery notes) not on the list yet, oldest first."""
        return self.connection.execute(
            f"""SELECT n.name_id, n.sample_name, count(r.receipt_id)
               FROM supplier_names n
               LEFT JOIN material_receipts r ON supplier_name_key(r.supplier_name) = n.name_key{self._live()}
               WHERE n.supplier_id IS NULL
               GROUP BY n.name_id, n.sample_name
               ORDER BY n.name_id"""
        ).fetchall()

    def pending_name(self, name):
        """The name_id of this spelling, recorded as waiting if it is new."""
        self.connection.execute(
            """INSERT INTO supplier_names (name_key, sample_name, created_at)
               VALUES (supplier_name_key(%s), supplier_name_clean(%s), clock_timestamp())
               ON CONFLICT (name_key) DO NOTHING""",
            (name, name),
        )
        return self.connection.execute(
            "SELECT name_id FROM supplier_names WHERE name_key = supplier_name_key(%s)", (name,)
        ).fetchone()[0]

    def register_supplier(self, name, actor_reference):
        """Add a supplier named as written; its spelling points at it."""
        supplier_id = self.connection.execute(
            """INSERT INTO suppliers (name, created_at, created_by_actor_reference)
               VALUES (supplier_name_clean(%s), clock_timestamp(), %s) RETURNING supplier_id""",
            (name, actor_reference),
        ).fetchone()[0]
        self._spelling(name, supplier_id, actor_reference)
        return supplier_id

    def _spelling(self, name, supplier_id, actor_reference):
        """This spelling points at the supplier, unless it already points elsewhere."""
        self.connection.execute(
            """INSERT INTO supplier_names
                   (name_key, sample_name, supplier_id, created_at, decided_at, decided_by_actor_reference)
               VALUES (supplier_name_key(%s), supplier_name_clean(%s), %s,
                       clock_timestamp(), clock_timestamp(), %s)
               ON CONFLICT (name_key) DO UPDATE
                   SET supplier_id = EXCLUDED.supplier_id, decided_at = EXCLUDED.decided_at,
                       decided_by_actor_reference = EXCLUDED.decided_by_actor_reference
                   WHERE supplier_names.supplier_id IS NULL""",
            (name, name, supplier_id, actor_reference),
        )

    def link_name(self, name_id, supplier_id, actor_reference):
        result = self.connection.execute(
            """UPDATE supplier_names
               SET supplier_id = %s, decided_at = clock_timestamp(), decided_by_actor_reference = %s
               WHERE name_id = %s AND supplier_id IS NULL""",
            (supplier_id, actor_reference, name_id),
        )
        if result.rowcount != 1:
            raise RuntimeError("supplier name was decided meanwhile")

    # Ganti nama dan gabung (migration 0014).

    def find_supplier(self, name):
        """(supplier_id, name) of the supplier in use with this name or spelling."""
        return self.connection.execute(
            """SELECT supplier_id, name FROM (
                   SELECT s.supplier_id, s.name, 0 AS rank FROM suppliers s
                   WHERE s.merged_into_supplier_id IS NULL
                     AND supplier_name_key(s.name) = supplier_name_key(%s)
                   UNION ALL
                   SELECT s.supplier_id, s.name, 1 FROM supplier_names n JOIN suppliers s USING (supplier_id)
                   WHERE s.merged_into_supplier_id IS NULL AND n.name_key = supplier_name_key(%s)
               ) found ORDER BY rank LIMIT 1""",
            (name, name),
        ).fetchone()

    def rename_supplier(self, supplier_id, new_name, actor_reference):
        old = self.supplier(supplier_id)
        if old is None:
            raise RuntimeError("supplier is no longer in use")
        renamed = self.connection.execute(
            """UPDATE suppliers SET name = supplier_name_clean(%s)
               WHERE supplier_id = %s AND merged_into_supplier_id IS NULL RETURNING name""",
            (new_name, supplier_id),
        ).fetchone()[0]
        # The new name, written on a later delivery note, counts here too.
        self._spelling(new_name, supplier_id, actor_reference)
        self.connection.execute(
            """INSERT INTO supplier_events (supplier_id, action, old_name, new_name, actor_reference)
               VALUES (%s, 'rename', %s, %s, %s)""",
            (supplier_id, old, renamed, actor_reference),
        )
        return renamed

    def merge_suppliers(self, source_id, target_id, actor_reference):
        """Every spelling of source now counts for target; source leaves the list."""
        source, target = self.supplier(source_id), self.supplier(target_id)
        if source is None or target is None or source_id == target_id:
            raise RuntimeError("both suppliers must be different and in use")
        self.connection.execute(
            "UPDATE supplier_names SET supplier_id = %s WHERE supplier_id = %s", (target_id, source_id))
        self.connection.execute(
            """UPDATE suppliers SET merged_into_supplier_id = %s, merged_at = clock_timestamp()
               WHERE supplier_id = %s""",
            (target_id, source_id),
        )
        self.connection.execute(
            """INSERT INTO supplier_events (supplier_id, action, old_name, merged_into_supplier_id, actor_reference)
               VALUES (%s, 'merge', %s, %s, %s)""",
            (source_id, source, target_id, actor_reference),
        )

    # Sisa bahan (migration 0015, docs/business/sisa_bahan.md).

    def active_materials(self):
        """(material_id, name, unit, stock) of every active material, by name."""
        return self.connection.execute(
            "SELECT material_id, name, unit, stock_qty FROM material_stock WHERE is_active "
            "ORDER BY lower(name), unit"
        ).fetchall()

    def last_count_message_id(self, owner_id):
        return self.connection.execute(
            "SELECT COALESCE(max(message_id), 0) FROM stock_count_confirmations WHERE owner_id = %s",
            (owner_id,),
        ).fetchone()[0]

    def supersede_count_drafts(self, owner_id):
        self.connection.execute(
            "UPDATE stock_count_confirmations SET state = 'superseded' WHERE owner_id = %s AND state = 'pending'",
            (owner_id,),
        )

    def add_count_draft(self, row):
        self.connection.execute(
            """INSERT INTO stock_count_confirmations
               (token, owner_id, chat_id, message_id, snapshot, created_at, expires_at, state)
               VALUES (%s,%s,%s,%s,%s,%s,%s,'pending')""",
            (row["token"], row["owner_id"], row["chat_id"], row["message_id"],
             Jsonb(row["snapshot"]), row["created_at"], row["expires_at"]),
        )

    def count_draft(self, token):
        return self._one("SELECT * FROM stock_count_confirmations WHERE token = %s FOR UPDATE", (token,))

    def count_draft_by_message(self, owner_id, message_id):
        return self._one("SELECT * FROM stock_count_confirmations WHERE owner_id = %s AND chat_id = %s "
                         "AND message_id = %s FOR UPDATE", (owner_id, owner_id, message_id))

    def cancel_count_draft(self, token):
        self.connection.execute(
            "UPDATE stock_count_confirmations SET state = 'superseded' WHERE token = %s AND state = 'pending'",
            (token,),
        )

    def finish_count_draft(self, token):
        """A `catat stok` preview, saved: closed and marked so Simpan or Batal pressed again says so.

        Its lines are product movements, not a stock count, so it has no count_id and is closed as
        superseded (0015 keeps 'consumed' for counts) with `saved` in its snapshot."""
        result = self.connection.execute(
            """UPDATE stock_count_confirmations SET state = 'superseded',
                      snapshot = snapshot || '{"saved": true}'::jsonb
               WHERE token = %s AND state = 'pending' AND expires_at > clock_timestamp()""",
            (token,),
        )
        if result.rowcount != 1:
            raise RuntimeError("confirmation expired during persistence")

    def lock_stock(self, material_ids):
        """{material_id (str): stock} of the active materials among these, locked."""
        rows = self.connection.execute(
            "SELECT material_id, stock_qty FROM material_stock "
            "WHERE material_id = ANY(%s::uuid[]) AND is_active ORDER BY material_id FOR UPDATE",
            (list(material_ids),),
        ).fetchall()
        return {str(material_id): stock for material_id, stock in rows}

    def post_count(self, row, actor_reference):
        """The count, one line per material, a movement for each difference, new stock."""
        now = self.clock()
        count_id = uuid4()
        self.connection.execute(
            """INSERT INTO stock_counts (count_id, counted_at, source_reference, created_by_actor_reference)
               VALUES (%s, %s, %s, %s)""",
            (count_id, now, f"telegram-form:{row['chat_id']}:{row['message_id']}", actor_reference),
        )
        for line in row["snapshot"]["lines"]:
            system, counted = Decimal(line["system"]), Decimal(line["counted"])
            if "product_id" in line:  # stok barang jadi (0024)
                if counted != system:
                    self.add_product_stock(line["product_id"], "COUNT", int(counted - system), None,
                                           actor_reference, count_id)
                continue
            line_id = uuid4()
            self.connection.execute(
                """INSERT INTO stock_count_lines
                   (count_line_id, count_id, material_id, unit, system_qty, counted_qty)
                   VALUES (%s, %s, %s, %s, %s, %s)""",
                (line_id, count_id, line["material_id"], line["unit"], system, counted),
            )
            if counted == system:
                continue
            self.connection.execute(
                """INSERT INTO inventory_movements
                   (movement_id, material_id, movement_type, quantity_delta, unit,
                    source_count_line_id, occurred_at, posting_actor_reference,
                    balance_before, balance_after)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (uuid4(), line["material_id"], "USAGE" if counted < system else "COUNT_SURPLUS",
                 counted - system, line["unit"], line_id, now, actor_reference, system, counted),
            )
            self.connection.execute(
                "UPDATE material_stock SET stock_qty = %s, updated_at = %s WHERE material_id = %s",
                (counted, now, line["material_id"]),
            )
        return count_id

    def consume_count(self, token, count_id):
        result = self.connection.execute(
            """UPDATE stock_count_confirmations SET state = 'consumed', count_id = %s
               WHERE token = %s AND state = 'pending' AND expires_at > clock_timestamp()""",
            (count_id, token),
        )
        if result.rowcount != 1:
            raise RuntimeError("confirmation expired during persistence")

    def consume(self, token, receipt_id):
        result = self.connection.execute(
            """UPDATE goods_receipt_confirmations SET state = 'consumed', receipt_id = %s
               WHERE token = %s AND state = 'pending' AND expires_at > clock_timestamp()""",
            (receipt_id, token),
        )
        if result.rowcount != 1:
            raise RuntimeError("confirmation expired during persistence")

    # Stok menipis (migration 0017, docs/business/stok_menipis.md).

    def usual_suppliers(self):
        """{material_id: supplier}: the supplier that delivered each material most often (live posted delivery
        notes, at least USUAL_TIMES), the latest first on a tie. Read from the records; nothing is stored."""
        return dict(self.connection.execute(
            f"""SELECT DISTINCT ON (i.material_id) i.material_id, r.supplier_name
               FROM material_receipt_items i JOIN material_receipts r USING (receipt_id)
               WHERE r.status = 'POSTED' AND i.material_id IS NOT NULL
                 AND btrim(COALESCE(r.supplier_name, '')) <> ''{self._live()}
               GROUP BY i.material_id, r.supplier_name HAVING count(DISTINCT r.receipt_id) >= %s
               ORDER BY i.material_id, count(DISTINCT r.receipt_id) DESC, max(r.received_at) DESC""",
            (self.USUAL_TIMES,)).fetchall())

    def plan_materials(self):
        """(material_id, name, unit, stock) of every active material (🗺️ Rencana pesanan, O9)."""
        return self.connection.execute(
            "SELECT material_id, name, unit, stock_qty FROM material_stock WHERE is_active").fetchall()

    def plan_order_lines(self):
        """(order number, customer, product_id, ordered pieces, delivered pieces) of every live order line whose
        order is not cancelled and not fully sent, oldest order first (🗺️ Rencana pesanan, O9)."""
        return self.connection.execute(
            """SELECT o.order_number, c.name, l.product_id, sum(l.quantity)::integer,
                      COALESCE((SELECT sum(n.quantity) FROM sales_note_lines n JOIN sales_notes s USING (note_id)
                                WHERE s.order_id = o.order_id AND n.product_id = l.product_id), 0)::integer
               FROM sales_orders o JOIN customers c USING (customer_id)
               JOIN sales_order_lines l ON l.order_id = o.order_id
               WHERE o.cancelled_at IS NULL
               GROUP BY o.order_id, o.order_number, o.order_date, c.name, l.product_id
               ORDER BY o.order_date, o.order_number""").fetchall()

    def minimums(self):
        """(material_id, name, unit, stock, minimum) of every active material with a minimum."""
        return self.connection.execute(
            "SELECT m.material_id, m.name, m.unit, m.stock_qty, n.min_qty "
            "FROM material_minimums n JOIN material_stock m ON m.material_id = n.material_id "
            "WHERE m.is_active ORDER BY lower(m.name), m.unit"
        ).fetchall()

    def set_minimum(self, material_id, quantity, actor_reference):
        self.connection.execute(
            "INSERT INTO material_minimums (material_id, min_qty, updated_at, updated_by_actor_reference) "
            "VALUES (%s, %s, clock_timestamp(), %s) ON CONFLICT (material_id) DO UPDATE "
            "SET min_qty = EXCLUDED.min_qty, updated_at = EXCLUDED.updated_at, "
            "updated_by_actor_reference = EXCLUDED.updated_by_actor_reference",
            (material_id, quantity, actor_reference),
        )

    def clear_minimum(self, material_id):
        """True if a minimum was removed."""
        return self.connection.execute(
            "DELETE FROM material_minimums WHERE material_id = %s", (material_id,)).rowcount == 1

    # Produk dan resep (rencana No 7, migration 0022, docs/business/produk_resep.md).

    def costs_ready(self):
        """Whether migration 0023 (HPP) is applied."""
        return self.connection.execute("SELECT to_regclass('cost_rates') IS NOT NULL").fetchone()[0]

    def products(self):
        """(product_id, name, size, sale_price, joining, buy_price) of every active product, by name."""
        extra = "joining, buy_price" if self.costs_ready() else "NULL, NULL"
        return self.connection.execute(
            f"SELECT product_id, name, size, sale_price, {extra} FROM products WHERE is_active ORDER BY lower(name)"
        ).fetchall()

    def product_lines(self):
        """(product_id, line_number, material name, unit, out_count, qty_per_piece) of the active products."""
        return self.connection.execute(
            "SELECT l.product_id, l.line_number, m.name, m.unit, l.out_count, l.qty_per_piece "
            "FROM product_materials l JOIN products p USING (product_id) "
            "JOIN material_stock m ON m.material_id = l.material_id "
            "WHERE p.is_active ORDER BY l.product_id, l.line_number"
        ).fetchall()

    def product_work(self):
        """(product_id, line_number, rate name, rate_id, pieces_per_day) of the active products."""
        if not self.costs_ready():
            return []
        return self.connection.execute(
            "SELECT w.product_id, w.line_number, c.name, c.rate_id, w.pieces_per_day "
            "FROM product_work w JOIN products p USING (product_id) JOIN cost_rates c USING (rate_id) "
            "WHERE p.is_active ORDER BY w.product_id, w.line_number"
        ).fetchall()

    def product_by_name(self, name):
        """(product_id, name) of the active product with this name (case and spacing ignored), locked."""
        return self.connection.execute(
            "SELECT product_id, name FROM products WHERE is_active "
            "AND lower(regexp_replace(btrim(name), '[[:space:]]+', ' ', 'g')) = "
            "lower(regexp_replace(btrim(%s), '[[:space:]]+', ' ', 'g')) FOR UPDATE",
            (name,),
        ).fetchone()

    def save_product(self, product_id, name, size, sale_price, lines, actor_reference,
                     joining=None, buy_price=None, work=(), sale_unit=None, buy_unit=None, bundle=None):
        """Add a product (product_id None) or replace one; lines: (material_id, out_count, qty_per_piece);
        work: (rate_id, pieces_per_day). joining, buy_price and work need migration 0023."""
        if product_id is None:
            product_id = uuid4()
            self.connection.execute(
                "INSERT INTO products (product_id, name, size, sale_price, is_active, updated_at, "
                "updated_by_actor_reference) VALUES (%s, %s, %s, %s, TRUE, clock_timestamp(), %s)",
                (product_id, name, size, sale_price, actor_reference),
            )
        else:
            self.connection.execute(
                "UPDATE products SET name = %s, size = %s, sale_price = %s, updated_at = clock_timestamp(), "
                "updated_by_actor_reference = %s WHERE product_id = %s AND is_active",
                (name, size, sale_price, actor_reference, product_id),
            )
            self.connection.execute("DELETE FROM product_materials WHERE product_id = %s", (product_id,))
        for number, (material_id, out_count, qty) in enumerate(lines, 1):
            self.connection.execute(
                "INSERT INTO product_materials (product_id, line_number, material_id, out_count, qty_per_piece) "
                "VALUES (%s, %s, %s, %s, %s)",
                (product_id, number, material_id, out_count, qty),
            )
        if self.units_ready():
            self.connection.execute(
                "UPDATE products SET sale_unit = %s, buy_unit = %s, pieces_per_bundle = %s WHERE product_id = %s",
                (sale_unit, buy_unit, bundle, product_id))
        if self.costs_ready():
            self.connection.execute("UPDATE products SET joining = %s, buy_price = %s WHERE product_id = %s",
                                    (joining, buy_price, product_id))
            self.connection.execute("DELETE FROM product_work WHERE product_id = %s", (product_id,))
            for number, (rate_id, pieces) in enumerate(work, 1):
                self.connection.execute(
                    "INSERT INTO product_work (product_id, line_number, rate_id, pieces_per_day) "
                    "VALUES (%s, %s, %s, %s)",
                    (product_id, number, rate_id, pieces),
                )
        return product_id

    # Stok barang jadi (rencana No 10a, migration 0024, docs/business/stok_barang.md).

    def product_stock_ready(self):
        """Whether migration 0024 (stok barang jadi) is applied."""
        return self.connection.execute(
            "SELECT to_regclass('product_stock_movements') IS NOT NULL").fetchone()[0]

    def units_ready(self):
        """Whether migration 0026 (satuan kodi dan ikat) is applied."""
        return self.connection.execute(
            "SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = current_schema() "
            "AND table_name = 'products' AND column_name = 'pieces_per_bundle')").fetchone()[0]

    def product_units(self):
        """{product_id: (sale_unit, buy_unit, pieces_per_bundle)} of the active products; {} before 0026."""
        if not self.units_ready():
            return {}
        return {row[0]: row[1:] for row in self.connection.execute(
            "SELECT product_id, sale_unit, buy_unit, pieces_per_bundle FROM products WHERE is_active").fetchall()}

    def product_stock(self):
        """(product_id, name, size, stock_qty, pieces_per_bundle) of every active product, by name."""
        bundle = "pieces_per_bundle" if self.units_ready() else "NULL"
        return self.connection.execute(
            f"SELECT product_id, name, size, stock_qty, {bundle} FROM products WHERE is_active ORDER BY lower(name)"
        ).fetchall()

    def lock_product_stock(self, product_ids):
        """{product_id (str): stock} of the active products among these, locked."""
        rows = self.connection.execute(
            "SELECT product_id, stock_qty FROM products "
            "WHERE product_id = ANY(%s::uuid[]) AND is_active ORDER BY product_id FOR UPDATE",
            (list(product_ids),),
        ).fetchall()
        return {str(product_id): stock for product_id, stock in rows}

    def add_product_stock(self, product_id, kind, delta, unit_price, actor_reference, count_id=None,
                          sales_note_id=None, price_unit=None):
        """One movement and the new stock of a product; returns (before, after)."""
        before = self.connection.execute(
            "SELECT stock_qty FROM products WHERE product_id = %s FOR UPDATE", (product_id,)).fetchone()[0]
        after = before + delta
        if price_unit is not None:  # 0026: (unit, pieces in it)
            self.connection.execute(
                """INSERT INTO product_stock_movements (movement_id, product_id, kind, quantity_delta, balance_after,
                       unit_price, price_unit, price_unit_size, occurred_at, posting_actor_reference)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, clock_timestamp(), %s)""",
                (uuid4(), product_id, kind, delta, after, unit_price, price_unit[0], price_unit[1], actor_reference),
            )
        elif sales_note_id is None:
            self.connection.execute(
                """INSERT INTO product_stock_movements (movement_id, product_id, kind, quantity_delta, balance_after,
                       unit_price, count_id, occurred_at, posting_actor_reference)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, clock_timestamp(), %s)""",
                (uuid4(), product_id, kind, delta, after, unit_price, count_id, actor_reference),
            )
        else:  # 0025
            self.connection.execute(
                """INSERT INTO product_stock_movements (movement_id, product_id, kind, quantity_delta, balance_after,
                       sales_note_id, occurred_at, posting_actor_reference)
                   VALUES (%s, %s, 'SALE', %s, %s, %s, clock_timestamp(), %s)""",
                (uuid4(), product_id, delta, after, sales_note_id, actor_reference),
            )
        self.connection.execute("UPDATE products SET stock_qty = %s WHERE product_id = %s", (after, product_id))
        return before, after

    # Hapus / ubah catatan produksi dan beli jadi (rencana M1b, migration 0033).

    def stock_cancel_ready(self):
        """Whether migration 0033 (cancel a production or purchase record) is applied."""
        return self.connection.execute(
            "SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = current_schema() "
            "AND table_name = 'product_stock_movements' AND column_name = 'cancels_movement_id')").fetchone()[0]

    def _stock_record_select(self):
        bundle = "p.pieces_per_bundle" if self.units_ready() else "NULL"
        unit = "m.price_unit, m.price_unit_size" if self.units_ready() else "NULL, NULL"
        cancelled = ("EXISTS (SELECT 1 FROM product_stock_movements c WHERE c.cancels_movement_id = m.movement_id)"
                     if self.stock_cancel_ready() else "FALSE")
        return (f"SELECT m.movement_id, m.kind, m.product_id, p.name, m.quantity_delta, m.unit_price, {unit}, "
                f"m.occurred_at, {bundle}, {cancelled} "
                "FROM product_stock_movements m JOIN products p USING (product_id) ")

    def stock_records(self, kind, limit):
        """Live (not cancelled) PRODUCTION or PURCHASE movements, newest first:
        (movement_id, kind, product_id, name, quantity, unit_price, price_unit, price_unit_size,
        occurred_at, pieces_per_bundle, cancelled)."""
        live = ("AND NOT EXISTS (SELECT 1 FROM product_stock_movements c WHERE c.cancels_movement_id = m.movement_id) "
                if self.stock_cancel_ready() else "")
        return self.connection.execute(
            self._stock_record_select() + "WHERE m.kind = %s " + live + "ORDER BY m.occurred_at DESC, m.movement_id LIMIT %s",
            (kind, limit),
        ).fetchall()

    def stock_record(self, movement_id):
        """One movement as in stock_records (cancelled or not), or None."""
        return self.connection.execute(
            self._stock_record_select() + "WHERE m.movement_id = %s", (movement_id,)).fetchone()

    def cancel_stock_record(self, movement_id, actor_reference):
        """Take a PRODUCTION or PURCHASE movement back with a CANCEL movement.

        Returns ("done", before, after), ("cancelled",), ("missing",) or ("short", stock) when the
        product's stock is now below the quantity (already sold or counted lower)."""
        row = self.connection.execute(
            "SELECT product_id, kind, quantity_delta FROM product_stock_movements WHERE movement_id = %s",
            (movement_id,)).fetchone()
        if row is None or row[1] not in ("PRODUCTION", "PURCHASE"):
            return ("missing",)
        product_id, _, quantity = row
        before = self.connection.execute(
            "SELECT stock_qty FROM products WHERE product_id = %s FOR UPDATE", (product_id,)).fetchone()[0]
        # Rechecked under the product's lock: two presses cannot both cancel.
        if self.connection.execute("SELECT 1 FROM product_stock_movements WHERE cancels_movement_id = %s",
                                   (movement_id,)).fetchone() is not None:
            return ("cancelled",)
        if before < quantity:
            return ("short", before)
        after = before - quantity
        self.connection.execute(
            """INSERT INTO product_stock_movements (movement_id, product_id, kind, quantity_delta, balance_after,
                   cancels_movement_id, occurred_at, posting_actor_reference)
               VALUES (%s, %s, 'CANCEL', %s, %s, %s, clock_timestamp(), %s)""",
            (uuid4(), product_id, -quantity, after, movement_id, actor_reference),
        )
        self.connection.execute("UPDATE products SET stock_qty = %s WHERE product_id = %s", (after, product_id))
        return ("done", before, after)

    # Penjualan (rencana No 10b, migration 0025, docs/business/penjualan.md).

    def sales_ready(self):
        """Whether migration 0025 (penjualan) is applied."""
        return self.connection.execute("SELECT to_regclass('sales_orders') IS NOT NULL").fetchone()[0]

    def customers(self):
        """(customer_id, name, city) of every customer not removed (0032), by name."""
        shown = " WHERE hidden_at IS NULL" if self.customer_hiding_ready() else ""
        return self.connection.execute(
            f"SELECT customer_id, name, city FROM customers{shown} ORDER BY lower(name), lower(city)").fetchall()

    def customer_hiding_ready(self):
        """Whether migration 0032 (hapus pelanggan) is applied."""
        return self.connection.execute(
            """SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = current_schema()
                   AND table_name = 'customers' AND column_name = 'hidden_at')""").fetchone()[0]

    def customer_has_orders(self, customer_id):
        """Whether any order (also a cancelled one) was made for this customer."""
        return self.connection.execute("SELECT EXISTS (SELECT 1 FROM sales_orders WHERE customer_id = %s)",
                                       (customer_id,)).fetchone()[0]

    def hide_customer(self, customer_id, actor_reference):
        """Remove a customer from every list (0032). Returns None when done, "gone" when the customer is
        unknown or already removed, "orders" when the customer has an order (also a cancelled one).
        The customer row is locked first: an order being added for it meanwhile waits, then is seen."""
        with self.connection.transaction():
            row = self.connection.execute(
                "SELECT customer_id FROM customers WHERE customer_id = %s AND hidden_at IS NULL FOR UPDATE",
                (customer_id,)).fetchone()
            if row is None:
                return "gone"
            if self.customer_has_orders(customer_id):
                return "orders"
            self.connection.execute("UPDATE customers SET hidden_at = clock_timestamp() WHERE customer_id = %s",
                                    (customer_id,))
            self._change("customer", customer_id, "hidden", None, "dihapus", actor_reference)
        return None

    def add_sales_order(self, customer_id, order_date, tempo_days, direct, note, lines, actor_reference):
        """A new order; lines: (product_id, pieces, price per unit) or, with 0026, (product_id, pieces,
        price per unit, unit, unit_size, units). Returns (order_id, order_number)."""
        order_id = uuid4()
        number = self.connection.execute(
            """INSERT INTO sales_orders (order_id, customer_id, order_date, tempo_days, direct, note, created_at,
                   created_by_actor_reference)
               VALUES (%s, %s, %s, %s, %s, %s, clock_timestamp(), %s) RETURNING order_number""",
            (order_id, customer_id, order_date, tempo_days, direct, note, actor_reference),
        ).fetchone()[0]
        units = self.units_ready()
        for line_number, line in enumerate(lines, 1):
            if units:
                product_id, quantity, price, unit, size, count = (tuple(line) + ("pcs", 1, line[1]))[:6]
                self.connection.execute(
                    "INSERT INTO sales_order_lines (order_id, line_number, product_id, quantity, unit_price, unit, "
                    "unit_size, unit_quantity) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                    (order_id, line_number, product_id, quantity, price, unit, size, count),
                )
            else:
                product_id, quantity, price = line[:3]
                self.connection.execute(
                    "INSERT INTO sales_order_lines (order_id, line_number, product_id, quantity, unit_price) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (order_id, line_number, product_id, quantity, price),
                )
        return order_id, number

    def sales_order(self, order_number):
        """The order with this number, locked: dict with customer name and city; None if there is none."""
        return self._one(
            """SELECT o.order_id, o.order_number, o.customer_id, c.name AS customer, c.city, o.order_date,
                      o.tempo_days, o.direct, o.note, o.cancelled_at
               FROM sales_orders o JOIN customers c USING (customer_id)
               WHERE o.order_number = %s FOR UPDATE OF o""",
            (order_number,),
        )

    def sales_order_lines(self, order_id):
        """(product_id, product name, pieces, price per unit, delivered pieces, unit, unit_size, units)
        of an order, in order."""
        units = "l.unit, l.unit_size, l.unit_quantity" if self.units_ready() else "'pcs', 1, l.quantity"
        return self.connection.execute(
            f"""SELECT l.product_id, p.name, l.quantity, l.unit_price,
                      COALESCE((SELECT sum(n.quantity) FROM sales_note_lines n JOIN sales_notes s USING (note_id)
                                WHERE s.order_id = l.order_id AND n.product_id = l.product_id), 0)::integer,
                      {units}
               FROM sales_order_lines l JOIN products p USING (product_id)
               WHERE l.order_id = %s ORDER BY l.line_number""",
            (order_id,),
        ).fetchall()

    def sales_notes_of(self, order_id):
        """(note_number, mode, day, pieces) of an order's notes, oldest first; the day is the note's own
        day with 0027, before that the day it was made in WIB."""
        day = "s.note_date" if self.corrections_ready() else "(s.created_at AT TIME ZONE 'Asia/Jakarta')::date"
        return self.connection.execute(
            f"""SELECT s.note_number, s.mode, {day}, sum(n.quantity)::integer
               FROM sales_notes s JOIN sales_note_lines n USING (note_id)
               WHERE s.order_id = %s GROUP BY 1, 2, 3 ORDER BY 1""",
            (order_id,),
        ).fetchall()

    def payment_cancel_ready(self):
        """Whether migration 0035 (hapus pembayaran) is applied."""
        return self.connection.execute(
            "SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'sales_payments' "
            "AND column_name = 'cancelled_at')").fetchone()[0]

    def _live_payment(self, alias="p"):
        """The SQL that leaves out cancelled payments (0035); empty before the migration."""
        return f" AND {alias}.cancelled_at IS NULL" if self.payment_cancel_ready() else ""

    def sales_payments_of(self, order_id):
        """(amount, method, paid_on) of an order's live payments, oldest first."""
        return self.connection.execute(
            "SELECT amount, method, paid_on FROM sales_payments p WHERE order_id = %s"
            f"{self._live_payment()} ORDER BY created_at",
            (order_id,),
        ).fetchall()

    USUAL_TIMES = 2  # R1e-1 (Ingatan M3): "biasanya" only for a choice made at least twice.

    def usual_payment_methods(self):
        """{customer_id: method}: the way each customer pays most often (live payments on live orders, at least
        USUAL_TIMES), the latest first on a tie. Read from the records; nothing is stored (R1e-1)."""
        return dict(self.connection.execute(
            f"""SELECT DISTINCT ON (o.customer_id) o.customer_id, p.method
               FROM sales_payments p JOIN sales_orders o USING (order_id)
               WHERE o.cancelled_at IS NULL{self._live_payment()}
               GROUP BY o.customer_id, p.method HAVING count(*) >= %s
               ORDER BY o.customer_id, count(*) DESC, max(p.paid_on) DESC""",
            (self.USUAL_TIMES,)).fetchall())

    def recent_sales_payments(self, limit):
        """Live payments on live orders, newest first: (payment_id, order_number, customer, amount, method,
        paid_on)."""
        return self.connection.execute(
            f"""SELECT p.payment_id, o.order_number, c.name, p.amount, p.method, p.paid_on
               FROM sales_payments p JOIN sales_orders o USING (order_id) JOIN customers c USING (customer_id)
               WHERE o.cancelled_at IS NULL{self._live_payment()}
               ORDER BY p.paid_on DESC, p.created_at DESC LIMIT %s""",
            (limit,),
        ).fetchall()

    def sales_payment(self, payment_id):
        """One payment, locked, as a dict with its order and customer; None if there is none."""
        return self._one(
            """SELECT p.payment_id, p.order_id, o.order_number, c.name AS customer, c.city, p.amount, p.method,
                      p.paid_on, p.cancelled_at IS NOT NULL AS cancelled, o.cancelled_at IS NOT NULL AS order_cancelled
               FROM sales_payments p JOIN sales_orders o USING (order_id) JOIN customers c USING (customer_id)
               WHERE p.payment_id = %s FOR UPDATE OF p""",
            (payment_id,),
        )

    def cancel_sales_payment(self, payment_id, actor_reference):
        """Mark a live payment cancelled; False if it already is."""
        return self.connection.execute(
            "UPDATE sales_payments SET cancelled_at = clock_timestamp(), cancelled_by_actor_reference = %s "
            "WHERE payment_id = %s AND cancelled_at IS NULL RETURNING 1",
            (actor_reference, payment_id),
        ).fetchone() is not None

    SUMMARY_FIELDS = ("number", "customer", "city", "customer_id", "order_date", "tempo_days", "direct",
                      "total", "paid", "ordered", "delivered")

    def sales_summaries(self, customer_id=None, limit=2000):
        """One dict per order that is not cancelled, newest first: SUMMARY_FIELDS. limit None: all of them
        (piutang and the report's totals must not miss an old unpaid order)."""
        amount = "round(unit_quantity * unit_price)" if self.units_ready() else "quantity * unit_price"
        live = self._live_payment()
        rows = self.connection.execute(
            f"""SELECT o.order_number, c.name, c.city, o.customer_id, o.order_date, o.tempo_days, o.direct,
                      (SELECT COALESCE(sum({amount}), 0) FROM sales_order_lines l
                       WHERE l.order_id = o.order_id),
                      (SELECT COALESCE(sum(amount), 0) FROM sales_payments p WHERE p.order_id = o.order_id{live}),
                      (SELECT COALESCE(sum(quantity), 0) FROM sales_order_lines l
                       WHERE l.order_id = o.order_id)::integer,
                      (SELECT COALESCE(sum(n.quantity), 0) FROM sales_note_lines n JOIN sales_notes s USING (note_id)
                       WHERE s.order_id = o.order_id)::integer
               FROM sales_orders o JOIN customers c USING (customer_id)
               WHERE o.cancelled_at IS NULL AND (%s::text IS NULL OR o.customer_id = %s)
               ORDER BY o.order_date DESC, o.order_number DESC LIMIT %s""",
            (customer_id, customer_id, limit),
        ).fetchall()
        return [dict(zip(self.SUMMARY_FIELDS, row)) for row in rows]

    def add_sales_note(self, order_id, mode, lines, actor_reference, day=None):
        """A note handing over goods; lines: (product_id, quantity). Takes the stock. `day`: the day the
        goods went (0027; today when None). Returns (note_number, [(product_id, before, after)])."""
        note_id = uuid4()
        if day is not None and self.corrections_ready():
            number = self.connection.execute(
                "INSERT INTO sales_notes (note_id, order_id, mode, note_date, created_at, created_by_actor_reference) "
                "VALUES (%s, %s, %s, %s, clock_timestamp(), %s) RETURNING note_number",
                (note_id, order_id, mode, day, actor_reference),
            ).fetchone()[0]
        else:
            number = self.connection.execute(
                "INSERT INTO sales_notes (note_id, order_id, mode, created_at, created_by_actor_reference) "
                "VALUES (%s, %s, %s, clock_timestamp(), %s) RETURNING note_number",
                (note_id, order_id, mode, actor_reference),
            ).fetchone()[0]
        stock = []
        for product_id, quantity in lines:
            self.connection.execute(
                "INSERT INTO sales_note_lines (note_id, product_id, quantity) VALUES (%s, %s, %s)",
                (note_id, product_id, quantity),
            )
            before, after = self.add_product_stock(product_id, "SALE", -quantity, None, actor_reference,
                                                   sales_note_id=note_id)
            stock.append((product_id, before, after))
        return number, stock

    def add_sales_payment(self, order_id, amount, method, paid_on, actor_reference):
        self.connection.execute(
            "INSERT INTO sales_payments (payment_id, order_id, amount, method, paid_on, created_at, "
            "created_by_actor_reference) VALUES (%s, %s, %s, %s, %s, clock_timestamp(), %s)",
            (uuid4(), order_id, amount, method, paid_on, actor_reference),
        )

    # Laporan penjualan dan piutang (rencana No 10c, docs/business/laporan_penjualan.md).

    REPORT_FIELDS = ("number", "order_date", "direct", "customer_id", "customer", "city", "product_id",
                     "product", "pieces", "amount")

    def sales_report_lines(self, start, end):
        """One dict (REPORT_FIELDS) per line of the orders, not cancelled, whose day is in [start, end)."""
        amount = "round(l.unit_quantity * l.unit_price)" if self.units_ready() else "l.quantity * l.unit_price"
        rows = self.connection.execute(
            f"""SELECT o.order_number, o.order_date, o.direct, o.customer_id, c.name, c.city, l.product_id,
                      p.name, l.quantity, {amount}
               FROM sales_orders o JOIN customers c USING (customer_id)
               JOIN sales_order_lines l USING (order_id) JOIN products p USING (product_id)
               WHERE o.cancelled_at IS NULL AND o.order_date >= %s AND o.order_date < %s
               ORDER BY o.order_date, o.order_number, l.line_number""",
            (start, end),
        ).fetchall()
        return [dict(zip(self.REPORT_FIELDS, row)) for row in rows]

    def sales_payments_between(self, start, end):
        """(method, total, count) of the payments, on orders not cancelled, whose day is in [start, end)."""
        return self.connection.execute(
            f"""SELECT p.method, sum(p.amount), count(*)::integer
               FROM sales_payments p JOIN sales_orders o USING (order_id)
               WHERE o.cancelled_at IS NULL AND p.paid_on >= %s AND p.paid_on < %s{self._live_payment()}
               GROUP BY p.method ORDER BY p.method""",
            (start, end),
        ).fetchall()

    def sales_handed_between(self, start, end):
        """(notes, pieces) handed over in [start, end), by the note's day (its WIB save day before 0027)."""
        day = "s.note_date" if self.corrections_ready() else "(s.created_at AT TIME ZONE 'Asia/Jakarta')::date"
        return self.connection.execute(
            f"""SELECT count(DISTINCT s.note_id)::integer, COALESCE(sum(n.quantity), 0)::integer
               FROM sales_notes s JOIN sales_note_lines n USING (note_id)
               WHERE {day} >= %s AND {day} < %s""",
            (start, end),
        ).fetchone()

    # Ubah pelanggan dan tanggal (rencana No 10b-5, migration 0027).

    def corrections_ready(self):
        """Whether migration 0027 (ubah pelanggan dan tanggal) is applied."""
        return self.connection.execute("SELECT to_regclass('sales_changes') IS NOT NULL").fetchone()[0]

    CUSTOMER_FIELDS = ("name", "address", "city", "phone", "notes")

    def customer(self, customer_id):
        """A customer's data, locked: dict with CUSTOMER_FIELDS; None if there is none."""
        return self._one(
            "SELECT customer_id, name, address, city, phone, notes FROM customers WHERE customer_id = %s FOR UPDATE",
            (customer_id,),
        )

    def update_customer(self, customer_id, changes, actor_reference):
        """Change a customer's fields; changes: {field: (old, new)}. Each change is logged.

        Returns None, or (name, city) of another customer with the same name and town, in which case
        nothing is changed. The check runs after the UPDATE: its lock waits for a registration in
        progress (which locks customers in SHARE ROW EXCLUSIVE mode), so a customer saved meanwhile is
        seen."""
        if set(changes) - set(self.CUSTOMER_FIELDS):
            raise ValueError("unknown customer field")
        norm = "lower(regexp_replace(btrim({}), '[[:space:]]+', ' ', 'g'))"
        try:
            with self.connection.transaction():
                for field, (old, new) in changes.items():
                    self.connection.execute(
                        sql.SQL("UPDATE customers SET {} = %s WHERE customer_id = %s").format(sql.Identifier(field)),
                        (new, customer_id),
                    )
                    self._change("customer", customer_id, field, old, new, actor_reference)
                twin = self.connection.execute(
                    f"""SELECT o.name, o.city FROM customers o JOIN customers c ON c.customer_id = %s
                       WHERE o.customer_id <> c.customer_id AND {norm.format('o.name')} = {norm.format('c.name')}
                         AND {norm.format('o.city')} = {norm.format('c.city')} LIMIT 1""",
                    (customer_id,),
                ).fetchone()
                if twin is not None:
                    raise _Twin(twin)
        except _Twin as found:
            return found.args[0]
        return None

    def _change(self, kind, target, field, old, new, actor_reference):
        self.connection.execute(
            "INSERT INTO sales_changes (change_id, kind, target, field, old_value, new_value, changed_at, "
            "changed_by_actor_reference) VALUES (%s, %s, %s, %s, %s, %s, clock_timestamp(), %s)",
            (uuid4(), kind, str(target), field, None if old is None else str(old),
             None if new is None else str(new), actor_reference),
        )

    def sales_note(self, note_number):
        """The note with this number, locked: dict (note_id, order_id, order_number, mode, note_date);
        None if there is none."""
        return self._one(
            """SELECT s.note_id, s.order_id, o.order_number, s.mode, s.note_date
               FROM sales_notes s JOIN sales_orders o USING (order_id)
               WHERE s.note_number = %s FOR UPDATE OF s""",
            (note_number,),
        )

    def sales_payment_rows(self, order_id):
        """(payment_id, amount, method, paid_on) of an order's payments, oldest first, locked."""
        return self.connection.execute(
            "SELECT payment_id, amount, method, paid_on FROM sales_payments p WHERE order_id = %s"
            f"{self._live_payment()} ORDER BY created_at FOR UPDATE",
            (order_id,),
        ).fetchall()

    def set_order_date(self, order_id, old, new, actor_reference):
        self.connection.execute("UPDATE sales_orders SET order_date = %s WHERE order_id = %s", (new, order_id))
        self._change("order_date", order_id, "date", old, new, actor_reference)

    def set_note_date(self, note_id, old, new, actor_reference):
        self.connection.execute("UPDATE sales_notes SET note_date = %s WHERE note_id = %s", (new, note_id))
        self._change("note_date", note_id, "date", old, new, actor_reference)

    def set_payment_date(self, payment_id, old, new, actor_reference):
        self.connection.execute("UPDATE sales_payments SET paid_on = %s WHERE payment_id = %s", (new, payment_id))
        self._change("payment_date", payment_id, "date", old, new, actor_reference)

    def cancel_sales_order(self, order_id, actor_reference):
        self.connection.execute(
            "UPDATE sales_orders SET cancelled_at = clock_timestamp(), cancelled_by_actor_reference = %s "
            "WHERE order_id = %s AND cancelled_at IS NULL",
            (actor_reference, order_id),
        )

    def set_buy_price(self, product_id, price, unit=None):
        """The ready-made buy price of a product (0023), from its newest purchase; per `unit` with 0026."""
        self.connection.execute("UPDATE products SET buy_price = %s WHERE product_id = %s", (price, product_id))
        if unit is not None and self.units_ready():
            self.connection.execute("UPDATE products SET buy_unit = %s WHERE product_id = %s", (unit, product_id))

    def cost_rates(self):
        """(rate_id, name, amount, per_month, days_per_month) of every cost, by name; [] before 0023."""
        if not self.costs_ready():
            return []
        return self.connection.execute(
            "SELECT rate_id, name, amount, per_month, days_per_month FROM cost_rates ORDER BY lower(name)"
        ).fetchall()

    def set_cost_rate(self, rate_id, name, amount, per_month, days, actor_reference):
        """Add a cost (rate_id None) or change one."""
        if rate_id is None:
            self.connection.execute(
                "INSERT INTO cost_rates (rate_id, name, amount, per_month, days_per_month, updated_at, "
                "updated_by_actor_reference) VALUES (%s, %s, %s, %s, %s, clock_timestamp(), %s)",
                (uuid4(), name, amount, per_month, days, actor_reference),
            )
        else:
            self.connection.execute(
                "UPDATE cost_rates SET name = %s, amount = %s, per_month = %s, days_per_month = %s, "
                "updated_at = clock_timestamp(), updated_by_actor_reference = %s WHERE rate_id = %s",
                (name, amount, per_month, days, actor_reference, rate_id),
            )

    def remove_cost_rate(self, rate_id):
        """Remove a cost; work lines of removed products that used it go with it."""
        self.connection.execute("DELETE FROM cost_rates WHERE rate_id = %s", (rate_id,))

    def remove_product(self, product_id, actor_reference):
        """Make a product inactive; its recipe stays as history."""
        self.connection.execute(
            "UPDATE products SET is_active = FALSE, updated_at = clock_timestamp(), "
            "updated_by_actor_reference = %s WHERE product_id = %s AND is_active",
            (actor_reference, product_id),
        )

    # PO pembelian (rencana 8b, migration 0018, docs/business/laporan_pembelian.md).

    def last_order_message_id(self, owner_id):
        return self.connection.execute(
            "SELECT COALESCE(max(message_id), 0) FROM purchase_order_confirmations WHERE owner_id = %s",
            (owner_id,),
        ).fetchone()[0]

    def supersede_order_drafts(self, owner_id):
        self.connection.execute(
            "UPDATE purchase_order_confirmations SET state = 'superseded' WHERE owner_id = %s AND state = 'pending'",
            (owner_id,),
        )

    def add_order_draft(self, row):
        self.connection.execute(
            """INSERT INTO purchase_order_confirmations
               (token, owner_id, chat_id, message_id, snapshot, created_at, expires_at, state)
               VALUES (%s,%s,%s,%s,%s,%s,%s,'pending')""",
            (row["token"], row["owner_id"], row["chat_id"], row["message_id"],
             Jsonb(row["snapshot"]), row["created_at"], row["expires_at"]),
        )

    def order_draft(self, token):
        return self._one("SELECT * FROM purchase_order_confirmations WHERE token = %s FOR UPDATE", (token,))

    def order_draft_by_message(self, owner_id, message_id):
        return self._one("SELECT * FROM purchase_order_confirmations WHERE owner_id = %s AND chat_id = %s "
                         "AND message_id = %s FOR UPDATE", (owner_id, owner_id, message_id))

    def cancel_order_draft(self, token):
        self.connection.execute(
            "UPDATE purchase_order_confirmations SET state = 'superseded' WHERE token = %s AND state = 'pending'",
            (token,),
        )

    def _live_order(self, alias="o"):
        """SQL keeping only POs that were not cancelled (migration 0019, once applied)."""
        if self._order_cancellations is None:
            self._order_cancellations = self.connection.execute(
                "SELECT to_regclass('purchase_order_cancellations') IS NOT NULL").fetchone()[0]
        if not self._order_cancellations:
            return ""
        return (f" AND NOT EXISTS (SELECT 1 FROM purchase_order_cancellations x "
                f"WHERE x.order_id = {alias}.order_id)")

    def supplier_order_prices(self, supplier):
        """(material name, unit price) of this supplier's priced PO lines, newest first."""
        return self.connection.execute(
            f"""SELECT l.material_name, l.unit_price
               FROM purchase_orders o JOIN purchase_order_lines l USING (order_id)
               WHERE lower(btrim(o.supplier_name)) = lower(btrim(%s)) AND l.unit_price IS NOT NULL{self._live_order()}
               ORDER BY COALESCE(o.order_date, (o.recorded_at AT TIME ZONE 'Asia/Jakarta')::date) DESC,
                        o.recorded_at DESC, l.line_number
               LIMIT 500""",
            (" ".join(supplier.split()),),
        ).fetchall()

    def same_day_orders(self, supplier, order_date):
        if order_date is None:
            return 0
        return self.connection.execute(
            "SELECT count(*) FROM purchase_orders o WHERE lower(btrim(o.supplier_name)) = lower(btrim(%s)) "
            "AND o.order_date = %s" + self._live_order(),
            (" ".join(supplier.split()), order_date),
        ).fetchone()[0]

    def post_order(self, row, actor_reference):
        snapshot = row["snapshot"]
        order_id = uuid4()
        self.connection.execute(
            """INSERT INTO purchase_orders (order_id, supplier_name, order_date, document_number, dp_requested,
                                            recorded_at, source_reference, created_by_actor_reference)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            (order_id, snapshot["supplier"], snapshot["order_date"], snapshot["document_number"],
             snapshot["dp_requested"], self.clock(), f"telegram-form:{row['chat_id']}:{row['message_id']}",
             actor_reference),
        )
        for number, item in enumerate(snapshot["items"], 1):
            self.connection.execute(
                """INSERT INTO purchase_order_lines (order_id, line_number, category, width_mm, length_mm,
                                                     grammage, material_name, quantity, unit_price)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (order_id, number, item["category"], item["width"], item["length"], item["grammage"],
                 item["name"], Decimal(item["qty"]), None if item["price"] is None else Decimal(item["price"])),
            )
        return order_id

    def consume_order(self, token, order_id):
        result = self.connection.execute(
            """UPDATE purchase_order_confirmations SET state = 'consumed', order_id = %s
               WHERE token = %s AND state = 'pending' AND expires_at > clock_timestamp()""",
            (order_id, token),
        )
        if result.rowcount != 1:
            raise RuntimeError("confirmation expired during persistence")

    def order_prices(self):
        """(material name, supplier, unit price, day) of every priced PO line, newest first."""
        return self.connection.execute(
            f"""SELECT l.material_name, o.supplier_name, l.unit_price,
                      COALESCE(o.order_date, (o.recorded_at AT TIME ZONE 'Asia/Jakarta')::date)
               FROM purchase_orders o JOIN purchase_order_lines l USING (order_id)
               WHERE l.unit_price IS NOT NULL{self._live_order()}
               ORDER BY 4 DESC, o.recorded_at DESC, l.line_number
               LIMIT 5000"""
        ).fetchall()

    # Koreksi PO (migration 0019).

    def order_cancellations_ready(self):
        return bool(self._live_order())

    def recent_orders(self, limit, prefix=None):
        """(order_id, supplier, number, order date, saved at, lines, value, all priced) of the newest live POs.

        prefix: only POs whose No. catatan (hex digits, no hyphens) starts with it.
        """
        where, parameters = "TRUE", []
        if prefix is not None:
            where, parameters = "replace(o.order_id::text, '-', '') LIKE %s", [prefix + "%"]
        return self.connection.execute(
            f"""SELECT o.order_id, o.supplier_name, o.document_number, o.order_date, o.recorded_at,
                      count(l.line_number), COALESCE(sum(l.quantity * l.unit_price), 0),
                      bool_and(l.unit_price IS NOT NULL)
               FROM purchase_orders o JOIN purchase_order_lines l USING (order_id)
               WHERE {where}{self._live_order()}
               GROUP BY o.order_id ORDER BY o.recorded_at DESC, o.order_id LIMIT %s""",
            parameters + [limit],
        ).fetchall()

    def order(self, order_id):
        """The PO with its lines and cancellation time, or None.

        No row lock (it would need UPDATE): the capability lock serializes
        writes, and the cancellation's primary key refuses a second one.
        """
        head = self._one(
            "SELECT order_id, supplier_name, document_number, order_date, recorded_at, dp_requested "
            "FROM purchase_orders WHERE order_id = %s", (order_id,))
        if head is None:
            return None
        head["lines"] = self.connection.execute(
            "SELECT line_number, material_name, quantity, unit_price FROM purchase_order_lines "
            "WHERE order_id = %s ORDER BY line_number", (order_id,)).fetchall()
        head["cancelled_at"] = None
        if self._live_order():
            row = self.connection.execute(
                "SELECT cancelled_at FROM purchase_order_cancellations WHERE order_id = %s",
                (order_id,)).fetchone()
            head["cancelled_at"] = row[0] if row else None
        return head

    def cancel_order(self, order_id, actor_reference):
        self.connection.execute(
            "INSERT INTO purchase_order_cancellations (order_id, cancelled_at, cancelled_by_actor_reference) "
            "VALUES (%s, %s, %s)", (order_id, self.clock(), actor_reference))

    # Surat jalan ke PO (rencana 8d, migration 0021).

    def order_matching_ready(self):
        """Migrations 0019-0021 applied and their grants given."""
        return self.connection.execute(
            # A list of privileges is true when any one is held: each is checked alone.
            """SELECT COALESCE(has_table_privilege(current_user, to_regclass('purchase_order_receipts'),
                                                   'SELECT'), FALSE)
                  AND COALESCE(has_table_privilege(current_user, to_regclass('purchase_order_receipts'),
                                                   'INSERT'), FALSE)
                  AND COALESCE(has_table_privilege(current_user, to_regclass('purchase_order_closures'),
                                                   'SELECT'), FALSE)
                  AND COALESCE(has_table_privilege(current_user, to_regclass('purchase_order_cancellations'),
                                                   'SELECT'), FALSE)""").fetchone()[0]

    def open_order_lines(self, tolerance, supplier=None, by_supplier_list=False):
        """Every line of the live, not closed POs that still wait for goods, oldest PO first,
        with the sheets received so far.

        A PO waits while one of its lines has nothing received or is more
        than `tolerance` sheets short (core/app/order_receipts.py). supplier:
        only this supplier's POs (any spelling on the supplier list with
        by_supplier_list); None for every supplier.
        """
        where, parameters = "TRUE", {"tolerance": tolerance}
        if supplier is not None:
            where = f"{_loose('o.supplier_name')} = {_loose('%(supplier)s')}"
            if by_supplier_list:
                where = f"""({where} OR EXISTS (
                    SELECT 1 FROM supplier_names a JOIN supplier_names b ON a.supplier_id = b.supplier_id
                    WHERE a.name_key = supplier_name_key(o.supplier_name)
                      AND b.name_key = supplier_name_key(%(supplier)s)))"""
            parameters["supplier"] = supplier
        with self.connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                f"""WITH lines AS (
                   SELECT o.order_id, o.supplier_name, o.document_number, o.order_date, o.recorded_at,
                          l.line_number, l.category, l.width_mm AS width, l.length_mm AS length, l.grammage,
                          l.material_name, l.quantity, l.unit_price,
                          COALESCE((SELECT sum(i.total_qty)
                                    FROM purchase_order_receipts p
                                    JOIN material_receipt_items i USING (receipt_item_id)
                                    JOIN material_receipts r ON r.receipt_id = i.receipt_id
                                    WHERE p.order_id = l.order_id AND p.line_number = l.line_number
                                      AND r.status = 'POSTED'{self._live()}), 0) AS received
                   FROM purchase_orders o JOIN purchase_order_lines l USING (order_id)
                   WHERE {where}{self._live_order()}
                     AND NOT EXISTS (SELECT 1 FROM purchase_order_closures c WHERE c.order_id = o.order_id)
                   )
                   -- No row limit: complete POs are left out here, not cut off.
                   SELECT * FROM lines WHERE order_id IN (
                       SELECT order_id FROM lines
                       WHERE received <= 0 OR quantity - received > %(tolerance)s)
                   ORDER BY COALESCE(order_date, (recorded_at AT TIME ZONE 'Asia/Jakarta')::date),
                            recorded_at, order_id, line_number""",
                parameters)
            return cursor.fetchall()

    # Ekspor terpadu (rencana 8f, docs/business/ekspor_excel.md).

    def orders_ready(self):
        return self.connection.execute("SELECT to_regclass('purchase_orders') IS NOT NULL").fetchone()[0]

    def export_orders(self, start, end, limit):
        """PO lines (dicts) whose PO day (written date, else the WIB day it was saved) is in
        [start, end), oldest first; start None for every PO. Each has the sheets received
        on live delivery notes (8d), and whether its PO was cancelled (0019) or closed (0020)."""
        received = cancelled = closed = "FALSE"
        if self.order_matching_ready():
            received = f"""COALESCE((SELECT sum(i.total_qty) FROM purchase_order_receipts p
                              JOIN material_receipt_items i USING (receipt_item_id)
                              JOIN material_receipts r ON r.receipt_id = i.receipt_id
                              WHERE p.order_id = l.order_id AND p.line_number = l.line_number
                                AND r.status = 'POSTED'{self._live()}), 0)"""
            closed = "EXISTS (SELECT 1 FROM purchase_order_closures c WHERE c.order_id = o.order_id)"
        else:
            received = "0"
        if self._live_order():
            cancelled = "EXISTS (SELECT 1 FROM purchase_order_cancellations x WHERE x.order_id = o.order_id)"
        day = "COALESCE(o.order_date, (o.recorded_at AT TIME ZONE 'Asia/Jakarta')::date)"
        where, parameters = "TRUE", {"limit": limit}
        if start is not None:
            where, parameters = f"{day} >= %(start)s AND {day} < %(end)s", dict(parameters, start=start, end=end)
        with self.connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                f"""SELECT o.order_id, {day} AS day, o.supplier_name, o.document_number, o.dp_requested,
                          l.line_number, l.category, l.width_mm AS width, l.length_mm AS length, l.grammage,
                          l.material_name, l.quantity, l.unit_price, {received} AS received,
                          {cancelled} AS cancelled, {closed} AS closed
                   FROM purchase_orders o JOIN purchase_order_lines l USING (order_id)
                   WHERE {where}
                   ORDER BY 2, o.recorded_at, o.order_id, l.line_number LIMIT %(limit)s""",
                parameters)
            return cursor.fetchall()

    # Keuangan: dompet dan catatan uang (rencana K1-a, migration 0028, docs/business/keuangan.md).

    def finance_ready(self):
        """Whether migration 0028 (keuangan) is applied."""
        return self.connection.execute("SELECT to_regclass('finance_entries') IS NOT NULL").fetchone()[0]

    def finance_wallets(self, include_closed=False):
        """(wallet_id, name, kind, opening balance, opened on, sales method), in the order made.
        Personal wallets (kind pribadi, never made by the bot since the business-only decision) are left out;
        so are closed wallets (0034) unless include_closed (names of old entries)."""
        closed = "" if include_closed or not self.finance_wallet_changes_ready() else " AND closed_at IS NULL"
        return self.connection.execute(
            "SELECT wallet_id, name, kind, opening_balance, opened_on, sales_method FROM finance_wallets "
            f"WHERE kind IN ('usaha', 'campuran'){closed} ORDER BY wallet_id").fetchall()

    def finance_wallet_changes_ready(self):
        """Whether migration 0034 (ubah nama dan hapus dompet) is applied."""
        return self.connection.execute("SELECT to_regclass('finance_wallet_changes') IS NOT NULL").fetchone()[0]

    def rename_finance_wallet(self, wallet_id, new_name, actor_reference):
        """Rename an open wallet and keep the change; False if it is closed or gone."""
        row = self.connection.execute(
            "SELECT name FROM finance_wallets WHERE wallet_id = %s AND closed_at IS NULL FOR UPDATE",
            (wallet_id,)).fetchone()
        if row is None:
            return False
        self.connection.execute("UPDATE finance_wallets SET name = %s WHERE wallet_id = %s", (new_name, wallet_id))
        self.connection.execute(
            "INSERT INTO finance_wallet_changes (wallet_id, change, old_name, new_name, changed_at, "
            "changed_by_actor_reference) VALUES (%s, 'rename', %s, %s, clock_timestamp(), %s)",
            (wallet_id, row[0], new_name, actor_reference))
        return True

    def close_finance_wallet(self, wallet_id, actor_reference):
        """Close an open wallet that takes no sales payments, keeping the change; False otherwise."""
        row = self.connection.execute(
            "UPDATE finance_wallets SET closed_at = clock_timestamp(), closed_by_actor_reference = %s "
            "WHERE wallet_id = %s AND closed_at IS NULL AND sales_method IS NULL RETURNING name",
            (actor_reference, wallet_id)).fetchone()
        if row is None:
            return False
        self.connection.execute(
            "INSERT INTO finance_wallet_changes (wallet_id, change, old_name, changed_at, changed_by_actor_reference) "
            "VALUES (%s, 'close', %s, clock_timestamp(), %s)", (wallet_id, row[0], actor_reference))
        return True

    def finance_balances(self):
        """{wallet_id: balance}: opening, live entries, and sales payments of live orders going to
        the wallet's method, paid on or after the day it was opened."""
        return dict(self.connection.execute(
            """SELECT w.wallet_id, w.opening_balance
                 + COALESCE((SELECT sum(CASE WHEN e.kind = 'IN' THEN e.amount ELSE -e.amount END)
                             FROM finance_entries e
                             WHERE e.wallet_id = w.wallet_id AND e.cancelled_at IS NULL), 0)
                 + COALESCE((SELECT sum(e.amount) FROM finance_entries e
                             WHERE e.to_wallet_id = w.wallet_id AND e.cancelled_at IS NULL), 0)
                 + COALESCE((SELECT sum(p.amount) FROM sales_payments p JOIN sales_orders o USING (order_id)
                             WHERE p.method = w.sales_method AND o.cancelled_at IS NULL
                               AND p.paid_on >= w.opened_on{live}), 0)
               FROM finance_wallets w""".replace("{live}", self._live_payment())).fetchall())

    def finance_expenses_between(self, start, end):
        """Sum of live OUT entries of usaha categories except bahan baku (bought through purchases),
        modal, lain-lain and angsuran pokok (a loan paid back, 0037), dated [start, end)."""
        return self.connection.execute(
            """SELECT COALESCE(sum(e.amount), 0) FROM finance_entries e
               JOIN finance_categories c USING (category_id)
               WHERE e.cancelled_at IS NULL AND e.kind = 'OUT' AND c.side = 'usaha'
                 AND c.name NOT IN ('bahan baku', 'modal', 'lain-lain', 'angsuran pokok')
                 AND e.entry_date >= %s AND e.entry_date < %s""",
            (start, end),
        ).fetchone()[0]

    def finance_uncategorized_between(self, start, end):
        """Sum of live OUT entries of usaha category lain-lain: kept on record, not counted in profit."""
        return self.connection.execute(
            """SELECT COALESCE(sum(e.amount), 0) FROM finance_entries e
               JOIN finance_categories c USING (category_id)
               WHERE e.cancelled_at IS NULL AND e.kind = 'OUT' AND c.side = 'usaha'
                 AND c.name = 'lain-lain'
                 AND e.entry_date >= %s AND e.entry_date < %s""",
            (start, end),
        ).fetchone()[0]

    def product_purchases_between(self, start, end):
        """Cost of ready-made products bought (stock movements of kind PURCHASE), WIB days [start, end)."""
        return self.connection.execute(
            """SELECT COALESCE(sum(m.quantity_delta * m.unit_price), 0) FROM product_stock_movements m
               WHERE m.kind = 'PURCHASE' AND m.unit_price IS NOT NULL
                 AND m.occurred_at >= (%s::date)::timestamp AT TIME ZONE 'Asia/Jakarta'
                 AND m.occurred_at < (%s::date)::timestamp AT TIME ZONE 'Asia/Jakarta'"""
            # A purchase cancelled with hapus beli jadi (0033) was never bought.
            + (" AND NOT EXISTS (SELECT 1 FROM product_stock_movements c WHERE c.cancels_movement_id = m.movement_id)"
               if self.stock_cancel_ready() else ""),
            (start, end),
        ).fetchone()[0]

    def finance_totals(self, start, end):
        """(wallet_id, side, kind, sum) of live IN / OUT entries dated in [start, end)."""
        return self.connection.execute(
            """SELECT e.wallet_id, c.side, e.kind, sum(e.amount) FROM finance_entries e
               JOIN finance_categories c USING (category_id)
               WHERE e.cancelled_at IS NULL AND e.kind IN ('IN', 'OUT')
                 AND e.entry_date >= %s AND e.entry_date < %s
               GROUP BY 1, 2, 3""", (start, end)).fetchall()

    def finance_usaha_totals(self, start, end):
        """(category, kind, sum) of live usaha IN / OUT entries dated in [start, end)."""
        return self.connection.execute(
            """SELECT c.name, e.kind, sum(e.amount) FROM finance_entries e
               JOIN finance_categories c USING (category_id)
               WHERE e.cancelled_at IS NULL AND e.kind IN ('IN', 'OUT') AND c.side = 'usaha'
                 AND e.entry_date >= %s AND e.entry_date < %s
               GROUP BY 1, 2""", (start, end)).fetchall()

    def finance_sales_totals(self, start, end):
        """(method, sum) of sales payments of live orders paid in [start, end) and on or after the
        day the wallet taking that method was opened."""
        return self.connection.execute(
            """SELECT p.method, sum(p.amount) FROM sales_payments p
               JOIN sales_orders o USING (order_id) JOIN finance_wallets w ON w.sales_method = p.method
               WHERE o.cancelled_at IS NULL AND p.paid_on >= %s AND p.paid_on < %s AND p.paid_on >= w.opened_on
               {live} GROUP BY 1""".replace("{live}", self._live_payment()), (start, end)).fetchall()

    def add_finance_wallet(self, name, kind, opening, opened_on, actor_reference):
        return self.connection.execute(
            """INSERT INTO finance_wallets (name, kind, opening_balance, opened_on, created_at,
                   created_by_actor_reference)
               VALUES (%s, %s, %s, %s, clock_timestamp(), %s) RETURNING wallet_id""",
            (name, kind, opening, opened_on, actor_reference)).fetchone()[0]

    def set_finance_sales_wallet(self, method, wallet_id):
        """Sales payments of this method go to this wallet from now on (one wallet per method)."""
        self.connection.execute("UPDATE finance_wallets SET sales_method = NULL WHERE sales_method = %s", (method,))
        self.connection.execute("UPDATE finance_wallets SET sales_method = %s WHERE wallet_id = %s",
                                (method, wallet_id))

    def finance_categories(self):
        """(category_id, name, side) of the business categories, by name."""
        return self.connection.execute(
            "SELECT category_id, name, side FROM finance_categories WHERE side = 'usaha' "
            "ORDER BY lower(name)").fetchall()

    def add_finance_category(self, name, side):
        return self.connection.execute(
            "INSERT INTO finance_categories (name, side) VALUES (%s, %s) RETURNING category_id",
            (name, side)).fetchone()[0]

    def add_finance_entry(self, kind, amount, entry_date, wallet_id, to_wallet_id, category_id, note,
                          actor_reference, source="manual"):
        """A new entry; returns its number (K-<n>)."""
        return self.connection.execute(
            """INSERT INTO finance_entries (entry_id, kind, amount, entry_date, wallet_id, to_wallet_id,
                   category_id, note, source, created_at, created_by_actor_reference)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, clock_timestamp(), %s) RETURNING entry_number""",
            (uuid4(), kind, amount, entry_date, wallet_id, to_wallet_id, category_id, note, source,
             actor_reference)).fetchone()[0]

    def finance_entries(self, wallet_ids, limit):
        """Live entries touching these wallets, newest first: (number, kind, amount, date, wallet_id,
        to_wallet_id, side, category, note)."""
        return self.connection.execute(
            """SELECT e.entry_number, e.kind, e.amount, e.entry_date, e.wallet_id, e.to_wallet_id, c.side,
                      c.name, e.note
               FROM finance_entries e LEFT JOIN finance_categories c USING (category_id)
               WHERE e.cancelled_at IS NULL AND e.wallet_id = ANY(%s)
                 AND (e.to_wallet_id IS NULL OR e.to_wallet_id = ANY(%s))
                 AND (c.side IS NULL OR c.side = 'usaha')
               ORDER BY e.entry_date DESC, e.entry_number DESC LIMIT %s""",
            (list(wallet_ids), list(wallet_ids), limit)).fetchall()

    def finance_entry(self, number):
        """A business entry by its number, locked (dict), else None. Entries with a personal category
        (kept from before the business-only decision) are not business entries: they read as None."""
        return self._one(
            """SELECT e.entry_id, e.amount, e.entry_date, e.wallet_id, e.to_wallet_id, e.source, c.side,
                      e.cancelled_at IS NOT NULL AS cancelled, e.kind, e.note, c.name AS category
               FROM finance_entries e LEFT JOIN finance_categories c USING (category_id)
               WHERE e.entry_number = %s AND (c.side IS NULL OR c.side = 'usaha')
               FOR UPDATE OF e""", (number,))

    def finance_category_habits(self, limit=5000):
        """(kind, note, category) of live business entries with a description and a category other than
        lain-lain, newest first: what Ingatan M3c reads the usual category from. Nothing is stored."""
        return self.connection.execute(
            """SELECT e.kind, e.note, c.name FROM finance_entries e JOIN finance_categories c USING (category_id)
               WHERE e.cancelled_at IS NULL AND c.side = 'usaha' AND c.name <> 'lain-lain'
                 AND e.note IS NOT NULL
               ORDER BY e.entry_date DESC, e.entry_number DESC LIMIT %s""", (limit,)).fetchall()

    def finance_uncategorized_imports(self, limit):
        """Live imported entries still in lain-lain, newest first: (number, kind, amount, date, note, total)."""
        return self.connection.execute(
            """SELECT e.entry_number, e.kind, e.amount, e.entry_date, e.note, count(*) OVER ()
               FROM finance_entries e JOIN finance_categories c USING (category_id)
               WHERE e.cancelled_at IS NULL AND e.source = 'import' AND c.side = 'usaha' AND c.name = 'lain-lain'
               ORDER BY e.entry_date DESC, e.entry_number DESC LIMIT %s""", (limit,)).fetchall()

    def set_finance_entry_category(self, number, category_id, actor_reference):
        """Owner 2026-12-12: the category of a live imported entry changes in place. The database trigger
        (0030) allows nothing else to change. True when the entry was changed."""
        return self.connection.execute(
            """UPDATE finance_entries SET category_id = %s, category_changed_at = clock_timestamp(),
                   category_changed_by_actor_reference = %s
               WHERE entry_number = %s AND cancelled_at IS NULL AND source = 'import'""",
            (category_id, actor_reference, number)).rowcount == 1

    def cancel_finance_entry(self, entry_id, actor_reference):
        self.connection.execute(
            """UPDATE finance_entries SET cancelled_at = clock_timestamp(), cancelled_by_actor_reference = %s
               WHERE entry_id = %s AND cancelled_at IS NULL""", (actor_reference, entry_id))

    # Pengetahuan (Masukan I4, migration 0042, docs/business/baca_dokumen.md).

    def knowledge_ready(self):
        """Whether migration 0042 (pengetahuan) is applied."""
        return self.connection.execute("SELECT to_regclass('knowledge_documents') IS NOT NULL").fetchone()[0]

    def add_knowledge(self, title, kind, file_name, parts, actor_reference):
        """Keep a document and its parts (texts, in order); its number."""
        number = self.connection.execute(
            """INSERT INTO knowledge_documents (title, kind, file_name, characters, parts, created_at,
                                                created_by_actor_reference)
               VALUES (%s, %s, %s, %s, %s, clock_timestamp(), %s) RETURNING number""",
            (title, kind, file_name, sum(len(part) for part in parts), len(parts), actor_reference)).fetchone()[0]
        with self.connection.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO knowledge_parts (document_number, position, body) VALUES (%s, %s, %s)",
                [(number, position, body) for position, body in enumerate(parts, 1)])
        return number

    _KNOWLEDGE = """SELECT number, title, kind, file_name, characters, parts, created_at
                    FROM knowledge_documents WHERE hidden_at IS NULL"""

    def knowledge_documents(self, limit=200):
        """The shown documents, newest first: dicts of number, title, kind, file_name, characters, parts,
        created_at."""
        with self.connection.cursor(row_factory=dict_row) as cursor:
            return cursor.execute(self._KNOWLEDGE + " ORDER BY number DESC LIMIT %s", (limit,)).fetchall()

    def knowledge_document(self, number):
        """One shown document (dict as in knowledge_documents) with "first" (its first part), or None."""
        with self.connection.cursor(row_factory=dict_row) as cursor:
            found = cursor.execute(self._KNOWLEDGE + " AND number = %s", (number,)).fetchone()
            if found is not None:
                found["first"] = cursor.execute(
                    "SELECT body FROM knowledge_parts WHERE document_number = %s ORDER BY position LIMIT 1",
                    (number,)).fetchone()["body"]
            return found

    def knowledge_parts(self, number, limit=5):
        """The first parts of one shown document, in order (dicts as search_knowledge gives)."""
        with self.connection.cursor(row_factory=dict_row) as cursor:
            return cursor.execute(
                """SELECT d.number, d.title, p.position, p.body
                   FROM knowledge_parts p JOIN knowledge_documents d ON d.number = p.document_number
                   WHERE d.hidden_at IS NULL AND d.number = %s ORDER BY p.position LIMIT %s""",
                (number, limit)).fetchall()

    def search_knowledge(self, words, limit=5):
        """The parts that best match any of `words` (letters and digits only), in shown documents: dicts of
        number, title, position, body."""
        # A word matches its longer forms too ("kardus" finds "kardusnya"); only letters and digits reach SQL.
        query = " | ".join(word + ":*" for word in words if re.fullmatch(r"[0-9a-zà-ÿ]{1,40}", word))
        if not query:
            return []
        with self.connection.cursor(row_factory=dict_row) as cursor:
            return cursor.execute(
                """SELECT d.number, d.title, p.position, p.body
                   FROM knowledge_parts p JOIN knowledge_documents d ON d.number = p.document_number
                   WHERE d.hidden_at IS NULL AND p.words @@ to_tsquery('simple', %(query)s)
                   ORDER BY ts_rank(p.words, to_tsquery('simple', %(query)s)) DESC, d.number DESC, p.position
                   LIMIT %(limit)s""", {"query": query, "limit": limit}).fetchall()

    def hide_knowledge(self, number, actor_reference):
        """Hide a document; True when it was shown."""
        return self.connection.execute(
            "UPDATE knowledge_documents SET hidden_at = clock_timestamp(), hidden_by_actor_reference = %s "
            "WHERE number = %s AND hidden_at IS NULL", (actor_reference, number)).rowcount == 1

    def knowledge_summary_ready(self):
        """Whether migration 0043 (ringkasan pengetahuan) is applied."""
        return self.connection.execute(
            """SELECT EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid = to_regclass('knowledge_documents')
                              AND attname = 'summary' AND NOT attisdropped)""").fetchone()[0]

    def knowledge_summary(self, number):
        """The kept summary of a shown document, or None (also before migration 0043)."""
        if not self.knowledge_summary_ready():
            return None
        found = self.connection.execute(
            "SELECT summary FROM knowledge_documents WHERE number = %s AND hidden_at IS NULL", (number,)).fetchone()
        return found[0] if found else None

    def set_knowledge_summary(self, number, summary):
        """Keep a document's summary once; True when it was kept."""
        return self.connection.execute(
            "UPDATE knowledge_documents SET summary = %s, summarized_at = clock_timestamp() "
            "WHERE number = %s AND summary IS NULL", (summary, number)).rowcount == 1

    # Kampanye (Creative Agent CR1, migration 0041, docs/business/creative_agent.md).

    def campaign_ready(self):
        """Whether migration 0041 (kampanye) is applied."""
        return self.connection.execute("SELECT to_regclass('campaign_plans') IS NOT NULL").fetchone()[0]

    def campaign_products(self, day):
        """Every active product for a plan: dicts of product_id, name, size, stock, sold (30 days to `day`),
        drafts, drafted_week, used_recently (as the Monday ideas, KT2)."""
        with self.connection.cursor(row_factory=dict_row) as cursor:
            return cursor.execute(
                """SELECT p.product_id, p.name, p.size, p.stock_qty AS stock, s.sold, d.drafts,
                          COALESCE(d.last >= %(day)s::date - 6, FALSE) AS drafted_week,
                          COALESCE(d.used >= %(day)s::date - 13, FALSE) AS used_recently
                   FROM products p
                   CROSS JOIN LATERAL (
                       SELECT COALESCE(sum(l.quantity), 0) AS sold
                       FROM sales_order_lines l JOIN sales_orders o ON o.order_id = l.order_id
                       WHERE l.product_id = p.product_id AND o.cancelled_at IS NULL
                         AND o.order_date > %(day)s::date - 30 AND o.order_date <= %(day)s::date) s
                   CROSS JOIN LATERAL (
                       SELECT count(*) AS drafts, max(c.created_at) AS last, max(c.used_at) AS used
                       FROM content_drafts c WHERE c.product_id = p.product_id) d
                   WHERE p.is_active ORDER BY lower(p.name)""", {"day": day}).fetchall()

    def add_campaign_plan(self, scope, period_start, period_end, note, summary, written_by, items,
                          actor_reference):
        """Keep a plan and its items (dicts of position, week_start, product_id, product_name, channel, moment,
        theme, hook, visual); the plan's number."""
        number = self.connection.execute(
            """INSERT INTO campaign_plans (scope, period_start, period_end, note, summary, written_by, created_at,
                                           created_by_actor_reference)
               VALUES (%s, %s, %s, %s, %s, %s, clock_timestamp(), %s) RETURNING number""",
            (scope, period_start, period_end, note, summary, written_by, actor_reference)).fetchone()[0]
        for item in items:
            self.connection.execute(
                """INSERT INTO campaign_items (plan_number, position, week_start, product_id, product_name, channel,
                                               moment, theme, hook, visual)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (number, item["position"], item["week_start"], item["product_id"], item["product_name"][:80],
                 item["channel"], item["moment"], item["theme"], item["hook"], item["visual"]))
        return number

    _PLANS = """SELECT number, scope, period_start, period_end, note, summary, written_by, created_at
                FROM campaign_plans"""
    _ITEMS = """SELECT plan_number, position, week_start, product_id, product_name, channel, moment, theme, hook,
                       visual, done_at FROM campaign_items"""

    def campaign_plans(self, limit=10):
        """The newest plans: dicts of number, scope, period_start, period_end, note, summary, written_by,
        created_at."""
        with self.connection.cursor(row_factory=dict_row) as cursor:
            return cursor.execute(self._PLANS + " ORDER BY number DESC LIMIT %s", (limit,)).fetchall()

    def campaign_plan(self, number):
        """One plan (dict as in campaign_plans) with "items" (dicts as in campaign_item), or None."""
        with self.connection.cursor(row_factory=dict_row) as cursor:
            plan = cursor.execute(self._PLANS + " WHERE number = %s", (number,)).fetchone()
            if plan is not None:
                plan["items"] = cursor.execute(self._ITEMS + " WHERE plan_number = %s ORDER BY position",
                                               (number,)).fetchall()
            return plan

    def campaign_item(self, number, position):
        """One item: dict of plan_number, position, week_start, product_id, product_name, channel, moment,
        theme, hook, visual, done_at; or None."""
        with self.connection.cursor(row_factory=dict_row) as cursor:
            return cursor.execute(self._ITEMS + " WHERE plan_number = %s AND position = %s",
                                  (number, position)).fetchone()

    def campaign_items(self, limit=200):
        """The items of the newest plans, newest plan first."""
        with self.connection.cursor(row_factory=dict_row) as cursor:
            return cursor.execute(self._ITEMS + " ORDER BY plan_number DESC, position LIMIT %s",
                                  (limit,)).fetchall()

    def mark_campaign_item(self, number, position, actor_reference):
        """The item was turned into content; True when it was not marked before."""
        return self.connection.execute(
            "UPDATE campaign_items SET done_at = clock_timestamp(), done_by_actor_reference = %s "
            "WHERE plan_number = %s AND position = %s AND done_at IS NULL",
            (actor_reference, number, position)).rowcount == 1

    # Gambar produk (rencana AS, migration 0040, docs/business/aset_digital.md).

    def images_ready(self):
        """Whether migration 0040 (gambar produk) is applied."""
        return self.connection.execute("SELECT to_regclass('product_images') IS NOT NULL").fetchone()[0]

    def catalog_style_ready(self):
        """Whether migration 0044 (style katalog) is applied."""
        return self.connection.execute(
            """SELECT COALESCE(bool_or(pg_get_constraintdef(oid) LIKE '%katalog%'), FALSE) FROM pg_constraint
               WHERE conrelid = to_regclass('product_images') AND conname = 'product_images_style_check'"""
        ).fetchone()[0]

    _IMAGES = """SELECT number, product_id, product_name, style, words, original_path, square_path, tall_path,
                        draft_number, created_at FROM product_images"""

    def product_images(self, limit=200):
        """The newest made pictures: dicts of number, product_id, product_name, style, words, original_path,
        square_path, tall_path, draft_number, created_at."""
        with self.connection.cursor(row_factory=dict_row) as cursor:
            return cursor.execute(self._IMAGES + " ORDER BY number DESC LIMIT %s", (limit,)).fetchall()

    def product_image(self, number):
        """One made picture by its number (dict as in product_images), or None."""
        with self.connection.cursor(row_factory=dict_row) as cursor:
            return cursor.execute(self._IMAGES + " WHERE number = %s", (number,)).fetchone()

    def latest_product_photo(self, product_id):
        """The newest original photo path of a product, or None (AS2: a picture from a draft)."""
        found = self.connection.execute(
            "SELECT original_path FROM product_images WHERE product_id = %s ORDER BY number DESC LIMIT 1",
            (product_id,)).fetchone()
        return found[0] if found else None

    def add_product_image(self, product_id, product_name, style, words, original_path, square_path, tall_path,
                          draft_number, actor_reference):
        """Keep a made picture; its number."""
        return self.connection.execute(
            """INSERT INTO product_images (product_id, product_name, style, words, original_path, square_path,
                                           tall_path, draft_number, created_at, created_by_actor_reference)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, clock_timestamp(), %s) RETURNING number""",
            (product_id, product_name[:80], style, words, original_path, square_path, tall_path, draft_number,
             actor_reference)).fetchone()[0]

    # Pembuat Konten (rencana KT, migration 0039, docs/business/pembuat_konten.md).

    def content_ready(self):
        """Whether migration 0039 (Pembuat Konten) is applied."""
        return self.connection.execute("SELECT to_regclass('content_drafts') IS NOT NULL").fetchone()[0]

    _CONTENT = """SELECT number, product_id, product_name, channel, style, note, draft, written_by, created_at,
                         used_at FROM content_drafts"""

    def content_drafts(self, limit=10):
        """The newest drafts: dicts of number, product_name, channel, style, note, draft, written_by,
        created_at, used_at."""
        with self.connection.cursor(row_factory=dict_row) as cursor:
            return cursor.execute(self._CONTENT + " ORDER BY number DESC LIMIT %s", (limit,)).fetchall()

    def content_draft(self, number):
        """One draft by its number (dict as in content_drafts), or None."""
        with self.connection.cursor(row_factory=dict_row) as cursor:
            return cursor.execute(self._CONTENT + " WHERE number = %s", (number,)).fetchone()

    def search_content_drafts(self, words, limit=10):
        """The newest drafts whose product, note or text holds `words` (case ignored), as in content_drafts."""
        pattern = "%" + words.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        with self.connection.cursor(row_factory=dict_row) as cursor:
            return cursor.execute(
                self._CONTENT + " WHERE product_name ILIKE %s OR note ILIKE %s OR draft ILIKE %s"
                " ORDER BY number DESC LIMIT %s", (pattern, pattern, pattern, limit)).fetchall()

    def mark_content_used(self, number, actor_reference):
        """KT3: the draft was posted; True when it was not marked before."""
        return self.connection.execute(
            "UPDATE content_drafts SET used_at = clock_timestamp(), used_by_actor_reference = %s "
            "WHERE number = %s AND used_at IS NULL", (actor_reference, number)).rowcount == 1

    def add_content_draft(self, product_id, product_name, channel, style, note, draft, written_by,
                          actor_reference):
        """Keep a new draft; its number."""
        return self.connection.execute(
            """INSERT INTO content_drafts (product_id, product_name, channel, style, note, draft, written_by,
                                           created_at, created_by_actor_reference)
               VALUES (%s, %s, %s, %s, %s, %s, %s, clock_timestamp(), %s) RETURNING number""",
            (product_id, product_name[:80], channel, style, note, draft, written_by, actor_reference)).fetchone()[0]

    # Utang: utang supplier dan pinjaman bank (rencana K6, migration 0037).

    # Saran bulanan (rencana K5b, migration 0038, docs/business/keuangan.md "K5").

    def advice_ready(self):
        """Whether migration 0038 (saran bulanan) is applied."""
        return self.connection.execute("SELECT to_regclass('advice_reports') IS NOT NULL").fetchone()[0]

    def advice_reports(self, limit=12):
        """The newest saved monthly reports: dicts of month, report, with_ai, created_at, sent_at."""
        with self.connection.cursor(row_factory=dict_row) as cursor:
            return cursor.execute(
                """SELECT month, report, with_ai, created_at, sent_at FROM advice_reports
                   ORDER BY month DESC LIMIT %s""", (limit,)).fetchall()

    def add_advice_report(self, month, report, with_ai, actor_reference):
        """True when the report of `month` was added; False when that month already had one."""
        return self.connection.execute(
            """INSERT INTO advice_reports (month, report, with_ai, created_at, created_by_actor_reference)
               VALUES (%s, %s, %s, clock_timestamp(), %s) ON CONFLICT (month) DO NOTHING""",
            (month, report, with_ai, actor_reference)).rowcount == 1

    def mark_advice_sent(self, month):
        """The report of `month` was sent to the Owner."""
        self.connection.execute("UPDATE advice_reports SET sent_at = clock_timestamp() "
                                "WHERE month = %s AND sent_at IS NULL", (month,))

    def debts_ready(self):
        """Whether migration 0037 (utang) is applied."""
        return self.connection.execute("SELECT to_regclass('debt_entries') IS NOT NULL").fetchone()[0]

    def debts(self):
        """Live debts, oldest first: dicts of debt_id, name, kind, principal, installment, installments,
        due_day, due_date, started_on."""
        cursor = self.connection.execute(
            """SELECT debt_id, name, kind, principal, installment, installments, due_day, due_date, started_on
               FROM debts WHERE cancelled_at IS NULL ORDER BY debt_id""")
        names = [column.name for column in cursor.description]
        return [dict(zip(names, row)) for row in cursor.fetchall()]

    def debt_entries(self):
        """Live entries of live debts, oldest first: dicts of entry_id, debt_id, kind, entry_date, amount,
        principal_part, interest_part, regular, wallet_id, due_date."""
        cursor = self.connection.execute(
            """SELECT e.entry_id, e.debt_id, e.kind, e.entry_date, e.amount, e.principal_part, e.interest_part,
                      e.regular, e.wallet_id, e.due_date
               FROM debt_entries e JOIN debts d USING (debt_id)
               WHERE e.cancelled_at IS NULL AND d.cancelled_at IS NULL ORDER BY e.entry_date, e.entry_id""")
        names = [column.name for column in cursor.description]
        return [dict(zip(names, row)) for row in cursor.fetchall()]

    def add_debt(self, name, kind, principal, installment, installments, due_day, due_date, started_on,
                 actor_reference):
        return self.connection.execute(
            """INSERT INTO debts (name, kind, principal, installment, installments, due_day, due_date, started_on,
                   created_at, created_by_actor_reference)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, clock_timestamp(), %s) RETURNING debt_id""",
            (name, kind, principal, installment, installments, due_day, due_date, started_on,
             actor_reference)).fetchone()[0]

    def add_debt_entry(self, debt_id, kind, entry_date, amount, principal_part, interest_part, regular, wallet_id,
                       principal_entry, interest_entry, due_date, actor_reference):
        """A new debt entry; returns its number (U-<n>)."""
        return self.connection.execute(
            """INSERT INTO debt_entries (debt_id, kind, entry_date, amount, principal_part, interest_part, regular,
                   wallet_id, principal_entry, interest_entry, due_date, created_at, created_by_actor_reference)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, clock_timestamp(), %s) RETURNING entry_id""",
            (debt_id, kind, entry_date, amount, principal_part, interest_part, regular, wallet_id, principal_entry,
             interest_entry, due_date, actor_reference)).fetchone()[0]

    def debt_entry(self, number):
        """A debt entry by its number, locked (dict), else None."""
        return self._one(
            """SELECT e.entry_id, e.debt_id, d.name, e.kind, e.entry_date, e.amount, e.principal_entry,
                      e.interest_entry, e.cancelled_at IS NOT NULL OR d.cancelled_at IS NOT NULL AS cancelled
               FROM debt_entries e JOIN debts d USING (debt_id) WHERE e.entry_id = %s FOR UPDATE OF e""",
            (number,))

    def cancel_debt_entry(self, number, actor_reference):
        self.connection.execute(
            """UPDATE debt_entries SET cancelled_at = clock_timestamp(), cancelled_by_actor_reference = %s
               WHERE entry_id = %s AND cancelled_at IS NULL""", (actor_reference, number))

    def cancel_debt(self, debt_id, actor_reference):
        self.connection.execute(
            """UPDATE debts SET cancelled_at = clock_timestamp(), cancelled_by_actor_reference = %s
               WHERE debt_id = %s AND cancelled_at IS NULL""", (actor_reference, debt_id))

    def debt_entry_of(self, finance_number):
        """The number of the live debt entry a money record belongs to (a debt payment), else None."""
        if not self.debts_ready():
            return None
        row = self.connection.execute(
            """SELECT entry_id FROM debt_entries
               WHERE cancelled_at IS NULL AND %s IN (principal_entry, interest_entry)""",
            (finance_number,)).fetchone()
        return None if row is None else row[0]

    # Keuangan: impor e-Statement BCA (rencana K1-b, migration 0029).

    def finance_import_ready(self):
        """Whether migration 0029 (impor e-Statement) is applied."""
        return self.connection.execute("SELECT to_regclass('finance_imports') IS NOT NULL").fetchone()[0]

    def finance_imports(self):
        """Live imports: (wallet_id, period, account tail, entry count, closing balance), by period."""
        return self.connection.execute(
            """SELECT wallet_id, period, account_tail, entry_count, closing_balance FROM finance_imports
               WHERE cancelled_at IS NULL ORDER BY period, wallet_id""").fetchall()

    def finance_balance_before(self, wallet_id, day):
        """The wallet's balance at the end of the day before `day`: opening, live entries dated
        before it, and sales payments counted for the wallet paid before it."""
        return self.connection.execute(
            """SELECT w.opening_balance
                 + COALESCE((SELECT sum(CASE WHEN e.kind = 'IN' THEN e.amount ELSE -e.amount END)
                             FROM finance_entries e
                             WHERE e.wallet_id = w.wallet_id AND e.cancelled_at IS NULL
                               AND e.entry_date < %(day)s), 0)
                 + COALESCE((SELECT sum(e.amount) FROM finance_entries e
                             WHERE e.to_wallet_id = w.wallet_id AND e.cancelled_at IS NULL
                               AND e.entry_date < %(day)s), 0)
                 + COALESCE((SELECT sum(p.amount) FROM sales_payments p JOIN sales_orders o USING (order_id)
                             WHERE p.method = w.sales_method AND o.cancelled_at IS NULL
                               AND p.paid_on >= w.opened_on AND p.paid_on < %(day)s{live}), 0)
               FROM finance_wallets w WHERE w.wallet_id = %(wallet)s""".replace("{live}", self._live_payment()),
            {"day": day, "wallet": wallet_id}).fetchone()[0]

    def finance_typed_count(self, wallet_id, start, end):
        """How many live typed (not imported) entries touch the wallet in [start, end)."""
        return self.connection.execute(
            """SELECT count(*) FROM finance_entries
               WHERE cancelled_at IS NULL AND source = 'manual' AND (wallet_id = %s OR to_wallet_id = %s)
                 AND entry_date >= %s AND entry_date < %s""", (wallet_id, wallet_id, start, end)).fetchone()[0]

    def finance_same_entries(self, kind, amount, day):
        """Numbers of live entries (typed or imported) with this kind, amount and date: a possible double
        when a transfer receipt is recorded (bukti transfer, Owner 2026-12-14)."""
        return [row[0] for row in self.connection.execute(
            """SELECT entry_number FROM finance_entries
               WHERE cancelled_at IS NULL AND kind = %s AND amount = %s AND entry_date = %s
               ORDER BY entry_number""", (kind, amount, day)).fetchall()]

    def finance_sales_payments(self, start, end):
        """(paid on, amount, method) of sales payments of live orders paid in [start, end)."""
        return self.connection.execute(
            f"""SELECT p.paid_on, p.amount, p.method FROM sales_payments p JOIN sales_orders o USING (order_id)
               WHERE o.cancelled_at IS NULL AND p.paid_on >= %s AND p.paid_on < %s{self._live_payment()}
               ORDER BY p.paid_on""", (start, end)).fetchall()

    def add_finance_import(self, wallet_id, period, account_tail, opening, closing, credit, debit, count,
                           actor_reference):
        return self.connection.execute(
            """INSERT INTO finance_imports (wallet_id, period, account_tail, opening_balance, closing_balance,
                   credit_total, debit_total, entry_count, created_at, created_by_actor_reference)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, clock_timestamp(), %s) RETURNING import_id""",
            (wallet_id, period, account_tail, opening, closing, credit, debit, count,
             actor_reference)).fetchone()[0]

    def add_finance_import_entries(self, import_id, wallet_id, entries, actor_reference):
        """The import's entries ((kind, amount, day, category_id, note), in statement order);
        returns their numbers."""
        numbers = []
        for kind, amount, day, category_id, note in entries:
            numbers.append(self.connection.execute(
                """INSERT INTO finance_entries (entry_id, kind, amount, entry_date, wallet_id, category_id,
                       note, source, import_id, created_at, created_by_actor_reference)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, 'import', %s, clock_timestamp(), %s)
                   RETURNING entry_number""",
                (uuid4(), kind, amount, day, wallet_id, category_id, note, import_id,
                 actor_reference)).fetchone()[0])
        return numbers

    def cancel_finance_import(self, wallet_id, period, actor_reference):
        """Marks the live import of this wallet and month, and its live entries, cancelled; returns
        how many entries."""
        row = self.connection.execute(
            """UPDATE finance_imports SET cancelled_at = clock_timestamp(), cancelled_by_actor_reference = %s
               WHERE wallet_id = %s AND period = %s AND cancelled_at IS NULL RETURNING import_id""",
            (actor_reference, wallet_id, period)).fetchone()
        if row is None:
            return 0
        return self.connection.execute(
            """UPDATE finance_entries SET cancelled_at = clock_timestamp(), cancelled_by_actor_reference = %s
               WHERE import_id = %s AND cancelled_at IS NULL""", (actor_reference, row[0])).rowcount


    # Memori pilihan (migration 0031, rencana M2).

    def choice_memory_ready(self):
        return self.connection.execute("SELECT to_regclass('choice_memories') IS NOT NULL").fetchone()[0]

    def choice_memories(self):
        """Every memory: (memory_id, read_text, read_key, chosen_text, kind, created_at, use_count)."""
        return self.connection.execute(
            "SELECT memory_id, read_text, read_key, chosen_text, kind, created_at, use_count "
            "FROM choice_memories ORDER BY lower(read_text), kind").fetchall()

    def choice_memories_by_key(self, read_key):
        return self.connection.execute(
            "SELECT memory_id, read_text, read_key, chosen_text, kind, created_at, use_count "
            "FROM choice_memories WHERE read_key = %s ORDER BY kind FOR UPDATE", (read_key,)).fetchall()

    def add_choice_memory(self, read_text, read_key, chosen_text, kind, actor_reference):
        """Store a choice; an older one for the same word and kind is replaced. Returns the old meaning or None."""
        old = self.connection.execute(
            "DELETE FROM choice_memories WHERE kind = %s AND read_key = %s RETURNING chosen_text",
            (kind, read_key)).fetchone()
        self.connection.execute(
            "INSERT INTO choice_memories (read_text, read_key, chosen_text, kind, created_at, "
            "created_by_actor_reference) VALUES (%s, %s, %s, %s, %s, %s)",
            (read_text, read_key, chosen_text, kind, self.clock(), actor_reference))
        return None if old is None else old[0]

    def forget_choice_memory(self, memory_id):
        self.connection.execute("DELETE FROM choice_memories WHERE memory_id = %s", (memory_id,))

    def use_choice_memories(self, memory_ids):
        self.connection.execute(
            "UPDATE choice_memories SET use_count = use_count + 1, last_used_at = %s WHERE memory_id = ANY(%s)",
            (self.clock(), list(memory_ids)))
