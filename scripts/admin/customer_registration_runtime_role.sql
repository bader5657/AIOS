-- Customer Registration runtime role. ADMINISTRATIVE script, not a migration.
--
-- Run as the schema administrator, after migrations 0006, 0007 and 0008 are
-- applied, in ONE transaction so any failure leaves nothing behind:
--
--   psql -X -1 -v ON_ERROR_STOP=1 -d aios \
--        -f scripts/admin/customer_registration_runtime_role.sql
--
-- This file contains NO password and no secret. The role is created NOLOGIN,
-- so it cannot connect until an administrator sets a password interactively
-- (client-side hashed, never written to a log or command line) and enables login:
--
--   \password aios_customer_runtime
--   ALTER ROLE aios_customer_runtime LOGIN;
--
-- The script is idempotent and convergent: on every run it removes ALL existing
-- privileges of the role on the four Customer Registration tables and grants
-- exactly the contract in docs/business/minimum_business_authorization_p1.md,
-- then verifies the result and aborts (rolling back) if the role would be
-- overprivileged. It never changes an existing password or LOGIN setting.

DO $prerequisites$
BEGIN
    IF to_regclass('public.customers') IS NULL
       OR to_regclass('public.business_owner') IS NULL
       OR to_regclass('public.customer_confirmations') IS NULL
       OR to_regclass('public.customer_registration_audit') IS NULL THEN
        RAISE EXCEPTION 'migrations 0006 and 0007 must be applied before this script';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
         WHERE table_schema = 'public' AND table_name = 'customers' AND column_name = 'phone'
    ) THEN
        RAISE EXCEPTION 'migration 0008 (customers.phone) must be applied before this script';
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'aios_customer_runtime') THEN
        CREATE ROLE aios_customer_runtime NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
            NOREPLICATION NOBYPASSRLS NOINHERIT;
    ELSE
        -- Never touch LOGIN or the password of an existing role.
        ALTER ROLE aios_customer_runtime NOSUPERUSER NOCREATEDB NOCREATEROLE
            NOREPLICATION NOBYPASSRLS NOINHERIT;
    END IF;
END
$prerequisites$;

-- Fixed, administrator-controlled search_path containing only the application schema.
ALTER ROLE aios_customer_runtime SET search_path = public;

-- Converge: drop any previous table/column privileges, then grant the contract.
REVOKE ALL ON public.customers, public.business_owner,
              public.customer_confirmations, public.customer_registration_audit
    FROM aios_customer_runtime;
REVOKE ALL (singleton, telegram_user_id, active, verification_evidence,
            approval_reference, enrolled_by, enrolled_at, last_draft_message_id)
    ON public.business_owner FROM aios_customer_runtime;
REVOKE CREATE ON SCHEMA public FROM aios_customer_runtime;

GRANT USAGE ON SCHEMA public TO aios_customer_runtime;
GRANT SELECT, INSERT, UPDATE ON public.customers TO aios_customer_runtime;
GRANT SELECT, UPDATE (last_draft_message_id) ON public.business_owner TO aios_customer_runtime;
GRANT SELECT, INSERT, UPDATE ON public.customer_confirmations TO aios_customer_runtime;
GRANT SELECT, INSERT ON public.customer_registration_audit TO aios_customer_runtime;

-- Fail-closed verification. Any RAISE aborts the single transaction.
DO $verify$
DECLARE
    runtime_role CONSTANT name := 'aios_customer_runtime';
    tbl text;
    col text;
BEGIN
    IF EXISTS (
        SELECT 1 FROM pg_roles r
         WHERE r.rolname = runtime_role
           AND (r.rolsuper OR r.rolcreaterole OR r.rolcreatedb OR r.rolreplication OR r.rolbypassrls)
    ) THEN
        RAISE EXCEPTION 'runtime role has an administrative attribute';
    END IF;

    IF has_schema_privilege(runtime_role, 'public', 'CREATE') THEN
        RAISE EXCEPTION 'runtime role (directly or through PUBLIC) can CREATE in schema public';
    END IF;

    FOREACH tbl IN ARRAY ARRAY['customers', 'business_owner', 'customer_confirmations',
                               'customer_registration_audit'] LOOP
        IF EXISTS (
            SELECT 1 FROM pg_class c
             WHERE c.oid = ('public.' || tbl)::regclass
               AND pg_has_role(runtime_role, c.relowner, 'MEMBER')
        ) THEN
            RAISE EXCEPTION 'runtime role is a member of the owner of %', tbl;
        END IF;
        IF has_table_privilege(runtime_role, 'public.' || tbl, 'DELETE, TRUNCATE, REFERENCES, TRIGGER') THEN
            RAISE EXCEPTION 'runtime role has DELETE/TRUNCATE/REFERENCES/TRIGGER on %', tbl;
        END IF;
    END LOOP;

    -- Required privileges.
    IF NOT (has_table_privilege(runtime_role, 'public.customers', 'SELECT')
            AND has_table_privilege(runtime_role, 'public.customers', 'INSERT')
            AND has_table_privilege(runtime_role, 'public.customers', 'UPDATE')
            AND has_table_privilege(runtime_role, 'public.customer_confirmations', 'SELECT')
            AND has_table_privilege(runtime_role, 'public.customer_confirmations', 'INSERT')
            AND has_table_privilege(runtime_role, 'public.customer_confirmations', 'UPDATE')
            AND has_table_privilege(runtime_role, 'public.customer_registration_audit', 'SELECT')
            AND has_table_privilege(runtime_role, 'public.customer_registration_audit', 'INSERT')
            AND has_table_privilege(runtime_role, 'public.business_owner', 'SELECT')
            AND has_column_privilege(runtime_role, 'public.business_owner', 'last_draft_message_id', 'UPDATE')
            AND has_schema_privilege(runtime_role, 'public', 'USAGE')) THEN
        RAISE EXCEPTION 'runtime role is missing a required privilege';
    END IF;

    -- Forbidden: enrollment is administrator-only; audit is append-only.
    IF has_table_privilege(runtime_role, 'public.business_owner', 'INSERT, UPDATE') THEN
        RAISE EXCEPTION 'runtime role has table-wide INSERT/UPDATE on business_owner';
    END IF;
    FOREACH col IN ARRAY ARRAY['singleton', 'telegram_user_id', 'active', 'verification_evidence',
                               'approval_reference', 'enrolled_by', 'enrolled_at'] LOOP
        IF has_column_privilege(runtime_role, 'public.business_owner', col, 'INSERT, UPDATE') THEN
            RAISE EXCEPTION 'runtime role can write business_owner.%', col;
        END IF;
    END LOOP;
    IF has_table_privilege(runtime_role, 'public.customer_registration_audit', 'UPDATE') THEN
        RAISE EXCEPTION 'runtime role can UPDATE the append-only audit table';
    END IF;
END
$verify$;
