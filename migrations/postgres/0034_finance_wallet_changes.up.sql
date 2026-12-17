-- Keuangan: ubah nama dan hapus dompet lewat menu (rencana M1b-4, docs/business/menu_tombol.md).
-- Requires 0028. Apply with a schema-admin role only; grants: scripts/admin/finance_wallet_changes_runtime_role.sql.
--
-- Owner 2026-12-17: "Semua menu beri input update delete". A wallet is renamed, or closed when nothing
-- is left in it. A closed wallet is kept with its entries (history and reports stay right); it is only
-- no longer offered. Every change is kept in finance_wallet_changes.

ALTER TABLE finance_wallets
    ADD COLUMN closed_at TIMESTAMPTZ,
    ADD COLUMN closed_by_actor_reference TEXT
        CHECK (closed_by_actor_reference IS NULL
               OR (btrim(closed_by_actor_reference) <> '' AND char_length(closed_by_actor_reference) <= 128)),
    ADD CONSTRAINT finance_wallets_closed CHECK ((closed_at IS NULL) = (closed_by_actor_reference IS NULL)),
    -- A wallet that receives sales payments is never closed.
    ADD CONSTRAINT finance_wallets_closed_sales CHECK (closed_at IS NULL OR sales_method IS NULL);

CREATE TABLE finance_wallet_changes (
    change_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    wallet_id SMALLINT NOT NULL REFERENCES finance_wallets (wallet_id),
    change TEXT NOT NULL CHECK (change IN ('rename', 'close')),
    old_name TEXT NOT NULL,
    new_name TEXT,
    changed_at TIMESTAMPTZ NOT NULL,
    changed_by_actor_reference TEXT NOT NULL
        CHECK (btrim(changed_by_actor_reference) <> '' AND char_length(changed_by_actor_reference) <= 128),
    CHECK ((change = 'rename') = (new_name IS NOT NULL))
);
CREATE INDEX finance_wallet_changes_wallet ON finance_wallet_changes (wallet_id);

REVOKE ALL ON finance_wallet_changes FROM PUBLIC;
