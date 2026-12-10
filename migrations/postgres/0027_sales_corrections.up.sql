-- Ubah pelanggan dan tanggal penjualan (rencana No 10b-5,
-- docs/business/ubah_pelanggan_tanggal.md). Requires 0025. Apply with a
-- schema-admin role only.
--
-- Found in the first real order (P-0001, 2026-12-10): a customer's data
-- could not be changed, and a sales note or payment recorded later than it
-- happened carried the day it was typed. A note now has its own day
-- (backfilled from when it was made, in WIB); orders, notes and payments
-- may have their day corrected, and every change is kept in sales_changes.

ALTER TABLE sales_notes
    ADD COLUMN note_date DATE DEFAULT ((CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Jakarta')::date);
UPDATE sales_notes SET note_date = (created_at AT TIME ZONE 'Asia/Jakarta')::date;
ALTER TABLE sales_notes ALTER COLUMN note_date SET NOT NULL;

CREATE TABLE sales_changes (
    change_id UUID NOT NULL PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('customer', 'order_date', 'note_date', 'payment_date')),
    target TEXT NOT NULL CHECK (btrim(target) <> '' AND char_length(target) <= 128),
    field TEXT NOT NULL CHECK (field IN ('name', 'address', 'city', 'phone', 'notes', 'date')),
    old_value TEXT CHECK (old_value IS NULL OR char_length(old_value) <= 2000),
    new_value TEXT CHECK (new_value IS NULL OR char_length(new_value) <= 2000),
    changed_at TIMESTAMPTZ NOT NULL,
    changed_by_actor_reference TEXT NOT NULL
        CHECK (btrim(changed_by_actor_reference) <> '' AND char_length(changed_by_actor_reference) <= 128)
);
CREATE INDEX sales_changes_target ON sales_changes (target);

REVOKE ALL ON sales_changes FROM PUBLIC;
