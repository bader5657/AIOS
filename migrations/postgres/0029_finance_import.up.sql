-- Keuangan: impor rekening koran BCA (migration 0029, rencana K1-b,
-- docs/business/keuangan.md). Requires 0028. Apply with a schema-admin role only.
--
-- Owner decisions 2026-12-11: every mutation of the e-Statement is kept as it
-- is; nothing is saved unless the statement adds up (saldo awal + masuk -
-- keluar = saldo akhir, and each printed balance matches). An import waits as
-- "pending" until the Owner saves it or cancels it. Only the masked lines are
-- kept. Everything stays on this server.

CREATE TABLE finance_statements (
    statement_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    wallet_id SMALLINT NOT NULL REFERENCES finance_wallets (wallet_id),
    period_start DATE NOT NULL,
    period_end DATE NOT NULL CHECK (period_end >= period_start),
    opening_balance NUMERIC(14,0) NOT NULL,
    closing_balance NUMERIC(14,0) NOT NULL,
    total_in NUMERIC(14,0) NOT NULL CHECK (total_in >= 0),
    total_out NUMERIC(14,0) NOT NULL CHECK (total_out >= 0),
    line_count INTEGER NOT NULL CHECK (line_count > 0),
    -- The masked mutations, kept until the import is saved or cancelled.
    lines JSONB NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'saved', 'cancelled')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    created_by_actor_reference TEXT NOT NULL
        CHECK (btrim(created_by_actor_reference) <> '' AND char_length(created_by_actor_reference) <= 128),
    saved_at TIMESTAMPTZ,
    saved_by_actor_reference TEXT
        CHECK (saved_by_actor_reference IS NULL OR char_length(saved_by_actor_reference) <= 128),
    CHECK ((status = 'saved') = (saved_at IS NOT NULL)),
    CHECK ((status = 'saved') = (saved_by_actor_reference IS NOT NULL))
);
-- One live import per wallet and period at a time.
CREATE UNIQUE INDEX finance_statements_period ON finance_statements (wallet_id, period_start, period_end)
    WHERE status IN ('pending', 'saved');

ALTER TABLE finance_entries ADD COLUMN statement_id INTEGER REFERENCES finance_statements (statement_id);
ALTER TABLE finance_entries ADD CONSTRAINT finance_entries_import
    CHECK ((source = 'import') = (statement_id IS NOT NULL));

REVOKE ALL ON finance_statements FROM PUBLIC;
