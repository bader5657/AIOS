-- Keuangan: impor PDF e-Statement BCA (rencana K1-b, docs/business/keuangan.md).
-- Requires 0028. Apply with a schema-admin role only.
--
-- Owner decisions 2026-12-11: the January–November 2026 history of the one
-- BCA account (a "campuran" wallet) comes from the monthly e-Statement PDFs.
-- One import is one month of one wallet; its entries are ordinary entries
-- (source 'import') that point to it. A wrong month is cancelled whole
-- (the import and its entries are marked cancelled) and sent again. The PDF
-- itself is never stored; of the account number only the last four digits
-- are kept. The statement's own figures (in cents, as printed) are kept so
-- a month can be checked later.

CREATE TABLE finance_imports (
    import_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    wallet_id SMALLINT NOT NULL REFERENCES finance_wallets (wallet_id),
    period DATE NOT NULL CHECK (EXTRACT(DAY FROM period) = 1),
    account_tail TEXT NOT NULL CHECK (account_tail ~ '^[0-9]{0,4}$'),
    opening_balance NUMERIC(16,2) NOT NULL,
    closing_balance NUMERIC(16,2) NOT NULL,
    credit_total NUMERIC(16,2) NOT NULL CHECK (credit_total >= 0),
    debit_total NUMERIC(16,2) NOT NULL CHECK (debit_total >= 0),
    entry_count INTEGER NOT NULL CHECK (entry_count >= 0),
    created_at TIMESTAMPTZ NOT NULL,
    created_by_actor_reference TEXT NOT NULL
        CHECK (btrim(created_by_actor_reference) <> '' AND char_length(created_by_actor_reference) <= 128),
    cancelled_at TIMESTAMPTZ,
    cancelled_by_actor_reference TEXT
        CHECK (cancelled_by_actor_reference IS NULL OR char_length(cancelled_by_actor_reference) <= 128),
    CHECK ((cancelled_at IS NULL) = (cancelled_by_actor_reference IS NULL))
);
-- One live import per wallet and month.
CREATE UNIQUE INDEX finance_imports_live ON finance_imports (wallet_id, period) WHERE cancelled_at IS NULL;

ALTER TABLE finance_entries ADD COLUMN import_id INTEGER REFERENCES finance_imports (import_id);
ALTER TABLE finance_entries ADD CONSTRAINT finance_entries_import
    CHECK ((source = 'import') = (import_id IS NOT NULL));
CREATE INDEX finance_entries_import ON finance_entries (import_id);

-- Bank charges and tax on interest, read from the statement.
INSERT INTO finance_categories (name, side)
SELECT 'biaya bank', 'usaha'
WHERE NOT EXISTS (SELECT 1 FROM finance_categories WHERE side = 'usaha' AND lower(name) = 'biaya bank');

REVOKE ALL ON finance_imports FROM PUBLIC;
