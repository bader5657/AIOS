-- Utang: utang supplier dan pinjaman bank (rencana K6, docs/business/keuangan.md). Requires 0028.
-- Apply with a schema-admin role only; grants: scripts/admin/debts_runtime_role.sql.
--
-- Owner 2026-12-20: "Saya hutang ada 2 ke suplier sama ke bank". A loan is recorded once with what is
-- left of it (sisa pokok, angsuran, sisa kali, tanggal bayar); a supplier debt with its amount and due day.
-- Each payment is a money record (finance_entries) from a wallet: a loan installment is split into
-- pokok (reduces the debt, not an expense) and bunga (an expense, an estimate: angsuran - pokok). A
-- supplier payment is bahan baku, as before. Everything is add-only; a wrong record is cancelled.

CREATE TABLE debts (
    debt_id SMALLINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name TEXT NOT NULL CHECK (btrim(name) <> '' AND char_length(name) <= 60),
    kind TEXT NOT NULL CHECK (kind IN ('supplier', 'pinjaman')),
    -- What was owed when it was recorded (a loan: its remaining principal).
    principal NUMERIC(14,0) NOT NULL CHECK (principal > 0),
    installment NUMERIC(14,0) CHECK (installment IS NULL OR installment > 0),
    installments INTEGER CHECK (installments IS NULL OR installments BETWEEN 1 AND 600),
    due_day SMALLINT CHECK (due_day IS NULL OR due_day BETWEEN 1 AND 31),
    due_date DATE,
    started_on DATE NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    created_by_actor_reference TEXT NOT NULL
        CHECK (btrim(created_by_actor_reference) <> '' AND char_length(created_by_actor_reference) <= 128),
    cancelled_at TIMESTAMPTZ,
    cancelled_by_actor_reference TEXT
        CHECK (cancelled_by_actor_reference IS NULL OR char_length(cancelled_by_actor_reference) <= 128),
    CHECK ((cancelled_at IS NULL) = (cancelled_by_actor_reference IS NULL)),
    CHECK ((kind = 'pinjaman') = (installment IS NOT NULL AND installments IS NOT NULL AND due_day IS NOT NULL)),
    CHECK (kind = 'supplier' OR due_date IS NULL)
);
CREATE UNIQUE INDEX debts_name ON debts (lower(name)) WHERE cancelled_at IS NULL;

CREATE TABLE debt_entries (
    entry_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    debt_id SMALLINT NOT NULL REFERENCES debts (debt_id),
    -- bayar: a payment from a wallet; tambah: more owed to a supplier.
    kind TEXT NOT NULL CHECK (kind IN ('bayar', 'tambah')),
    entry_date DATE NOT NULL,
    amount NUMERIC(14,0) NOT NULL CHECK (amount > 0),
    principal_part NUMERIC(14,0) NOT NULL CHECK (principal_part >= 0),
    interest_part NUMERIC(14,0) NOT NULL CHECK (interest_part >= 0),
    -- A regular loan installment (counts down sisa kali).
    regular BOOLEAN NOT NULL DEFAULT FALSE,
    wallet_id SMALLINT REFERENCES finance_wallets (wallet_id),
    principal_entry INTEGER REFERENCES finance_entries (entry_number),
    interest_entry INTEGER REFERENCES finance_entries (entry_number),
    due_date DATE,
    created_at TIMESTAMPTZ NOT NULL,
    created_by_actor_reference TEXT NOT NULL
        CHECK (btrim(created_by_actor_reference) <> '' AND char_length(created_by_actor_reference) <= 128),
    cancelled_at TIMESTAMPTZ,
    cancelled_by_actor_reference TEXT
        CHECK (cancelled_by_actor_reference IS NULL OR char_length(cancelled_by_actor_reference) <= 128),
    CHECK ((cancelled_at IS NULL) = (cancelled_by_actor_reference IS NULL)),
    CHECK (amount = principal_part + interest_part),
    CHECK ((kind = 'bayar') = (wallet_id IS NOT NULL)),
    CHECK (kind = 'bayar' OR (interest_part = 0 AND NOT regular AND principal_entry IS NULL
                              AND interest_entry IS NULL)),
    CHECK (kind = 'tambah' OR due_date IS NULL)
);
CREATE INDEX debt_entries_debt ON debt_entries (debt_id);
CREATE INDEX debt_entries_principal ON debt_entries (principal_entry);
CREATE INDEX debt_entries_interest ON debt_entries (interest_entry);

-- Pokok pinjaman is paid back, not spent: it is left out of biaya and laba. Bunga is a business expense.
INSERT INTO finance_categories (name, side) VALUES ('angsuran pokok', 'usaha'), ('bunga pinjaman', 'usaha')
    ON CONFLICT (side, lower(name)) DO NOTHING;

REVOKE ALL ON debts, debt_entries FROM PUBLIC;
