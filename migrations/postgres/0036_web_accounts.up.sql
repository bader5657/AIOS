-- Akun dan sesi web AIOS (rencana W2, docs/business/web.md). Apply with a schema-admin role only;
-- grants: scripts/admin/web_accounts_runtime_role.sql.
--
-- Owner 2026-12-18: "buat tanpa telegram sama sekali ... semua running di web". The web gets its own
-- sign-in: a username and a password per person already on the business (Owner, Admin, Karyawan),
-- keyed by the same person number the bot uses, so every rule stays the same. Only a scrypt hash is
-- kept, never the password. Sessions are kept by the hash of their token, so a copy of the table
-- cannot be used to sign in.

CREATE TABLE web_accounts (
    user_id BIGINT PRIMARY KEY CHECK (user_id > 0),
    username TEXT NOT NULL UNIQUE CHECK (username ~ '^[a-z0-9._-]{3,32}$'),
    password_hash TEXT NOT NULL CHECK (password_hash LIKE 'scrypt$%' AND char_length(password_hash) <= 300),
    must_change BOOLEAN NOT NULL DEFAULT TRUE,
    failed_count INTEGER NOT NULL DEFAULT 0 CHECK (failed_count >= 0),
    locked_until TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_by_actor_reference TEXT NOT NULL
        CHECK (btrim(updated_by_actor_reference) <> '' AND char_length(updated_by_actor_reference) <= 128)
);

CREATE TABLE web_sessions (
    token_hash TEXT PRIMARY KEY CHECK (token_hash ~ '^[0-9a-f]{64}$'),
    user_id BIGINT NOT NULL REFERENCES web_accounts (user_id) ON DELETE CASCADE,
    csrf TEXT NOT NULL CHECK (char_length(csrf) BETWEEN 16 AND 64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    expires_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX web_sessions_user ON web_sessions (user_id);
CREATE INDEX web_sessions_expires ON web_sessions (expires_at);

REVOKE ALL ON web_accounts, web_sessions FROM PUBLIC;
