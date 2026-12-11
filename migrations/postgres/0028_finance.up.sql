-- Keuangan: dompet dan catatan uang (rencana K1-a, docs/business/keuangan.md).
-- Requires 0025. Apply with a schema-admin role only.
--
-- Owner decisions 2026-12-11: business and personal money are kept apart
-- even when they share one account (a mixed BCA account is a "campuran"
-- wallet; every entry says usaha or pribadi through its category). Admins
-- see and record only business wallets; personal and mixed wallets are the
-- Owner's alone. Entries are add-only; a wrong one is cancelled and typed
-- again. A wallet's balance is worked out when it is read: opening balance,
-- entries, and sales payments (tunai / transfer) of orders not cancelled,
-- paid on or after the day the wallet was opened, so a payment's day
-- changed later or a cancelled order needs nothing else. Everything stays
-- on this server.

CREATE TABLE finance_wallets (
    wallet_id SMALLINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name TEXT NOT NULL CHECK (btrim(name) <> '' AND char_length(name) <= 40),
    kind TEXT NOT NULL CHECK (kind IN ('usaha', 'pribadi', 'campuran')),
    opening_balance NUMERIC(14,0) NOT NULL,
    opened_on DATE NOT NULL,
    -- The wallet that receives sales payments of this method (at most one each).
    sales_method TEXT UNIQUE CHECK (sales_method IN ('tunai', 'transfer')),
    created_at TIMESTAMPTZ NOT NULL,
    created_by_actor_reference TEXT NOT NULL
        CHECK (btrim(created_by_actor_reference) <> '' AND char_length(created_by_actor_reference) <= 128)
);
CREATE UNIQUE INDEX finance_wallets_name ON finance_wallets (lower(name));

CREATE TABLE finance_categories (
    category_id SMALLINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name TEXT NOT NULL CHECK (btrim(name) <> '' AND char_length(name) <= 40),
    side TEXT NOT NULL CHECK (side IN ('usaha', 'pribadi')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
CREATE UNIQUE INDEX finance_categories_name ON finance_categories (side, lower(name));

INSERT INTO finance_categories (name, side) VALUES
    ('bahan baku', 'usaha'), ('gaji', 'usaha'), ('listrik', 'usaha'), ('air', 'usaha'),
    ('sewa', 'usaha'), ('ongkir', 'usaha'), ('transport', 'usaha'), ('perawatan', 'usaha'),
    ('penjualan', 'usaha'), ('modal', 'usaha'), ('lain-lain', 'usaha'),
    ('makan', 'pribadi'), ('rumah tangga', 'pribadi'), ('pendidikan', 'pribadi'),
    ('kesehatan', 'pribadi'), ('cicilan', 'pribadi'), ('hiburan', 'pribadi'), ('lain-lain', 'pribadi');

CREATE TABLE finance_entries (
    entry_id UUID NOT NULL PRIMARY KEY,
    entry_number INTEGER GENERATED ALWAYS AS IDENTITY UNIQUE,
    kind TEXT NOT NULL CHECK (kind IN ('IN', 'OUT', 'TRANSFER')),
    amount NUMERIC(14,0) NOT NULL CHECK (amount > 0),
    entry_date DATE NOT NULL,
    -- IN: the wallet the money went into; OUT and TRANSFER: the one it left.
    wallet_id SMALLINT NOT NULL REFERENCES finance_wallets (wallet_id),
    to_wallet_id SMALLINT REFERENCES finance_wallets (wallet_id),
    category_id SMALLINT REFERENCES finance_categories (category_id),
    note TEXT CHECK (note IS NULL OR (btrim(note) <> '' AND char_length(note) <= 200)),
    -- manual: typed in Telegram; import: from a bank statement (K1-b).
    source TEXT NOT NULL DEFAULT 'manual' CHECK (source IN ('manual', 'import')),
    created_at TIMESTAMPTZ NOT NULL,
    created_by_actor_reference TEXT NOT NULL
        CHECK (btrim(created_by_actor_reference) <> '' AND char_length(created_by_actor_reference) <= 128),
    cancelled_at TIMESTAMPTZ,
    cancelled_by_actor_reference TEXT
        CHECK (cancelled_by_actor_reference IS NULL OR char_length(cancelled_by_actor_reference) <= 128),
    CHECK ((cancelled_at IS NULL) = (cancelled_by_actor_reference IS NULL)),
    CHECK ((kind = 'TRANSFER') = (to_wallet_id IS NOT NULL)),
    CHECK (to_wallet_id IS NULL OR to_wallet_id <> wallet_id),
    CHECK ((kind = 'TRANSFER') = (category_id IS NULL))
);
CREATE INDEX finance_entries_wallet ON finance_entries (wallet_id);
CREATE INDEX finance_entries_to_wallet ON finance_entries (to_wallet_id);
CREATE INDEX finance_entries_date ON finance_entries (entry_date);

REVOKE ALL ON finance_wallets, finance_categories, finance_entries FROM PUBLIC;
