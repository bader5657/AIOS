-- Sisa bahan: stock updated from a counted leftover (rencana no 5,
-- docs/business/sisa_bahan.md). Requires 0003, 0009 and 0010.
-- Apply with a schema-admin role only.
--
-- Owner decisions 2026-12-05: usage is never recorded per event. Someone
-- counts what is left; the difference to the system stock is recorded as
-- USAGE (less than the system) or COUNT_SURPLUS (more, to be checked).
-- Owner, Admin and Karyawan may report; the stock follows the count.

CREATE TABLE stock_counts (
    count_id UUID NOT NULL PRIMARY KEY,
    counted_at TIMESTAMPTZ NOT NULL,
    source_reference TEXT NOT NULL CHECK (btrim(source_reference) <> '' AND char_length(source_reference) <= 128),
    created_by_actor_reference TEXT NOT NULL
        CHECK (btrim(created_by_actor_reference) <> '' AND char_length(created_by_actor_reference) <= 128)
);

CREATE TABLE stock_count_lines (
    count_line_id UUID NOT NULL PRIMARY KEY,
    count_id UUID NOT NULL REFERENCES stock_counts (count_id),
    material_id UUID NOT NULL REFERENCES material_stock (material_id),
    unit TEXT NOT NULL CHECK (unit IN ('sheet', 'pcs', 'kg', 'roll', 'pack')),
    system_qty NUMERIC(20,6) NOT NULL CHECK (system_qty >= 0),
    counted_qty NUMERIC(20,6) NOT NULL CHECK (counted_qty >= 0),
    UNIQUE (count_id, material_id),
    CHECK (unit <> 'sheet' OR (system_qty = trunc(system_qty) AND counted_qty = trunc(counted_qty)))
);
CREATE INDEX stock_count_lines_material ON stock_count_lines (material_id);

-- A movement now comes from a receipt item or from a count line.
ALTER TABLE inventory_movements
    ALTER COLUMN source_receipt_item_id DROP NOT NULL,
    ADD COLUMN source_count_line_id UUID NULL UNIQUE REFERENCES stock_count_lines (count_line_id),
    DROP CONSTRAINT inventory_movements_type_valid,
    DROP CONSTRAINT inventory_movements_quantity_positive,
    ADD CONSTRAINT inventory_movements_type_valid
        CHECK (movement_type IN ('RECEIPT', 'USAGE', 'COUNT_SURPLUS')),
    ADD CONSTRAINT inventory_movements_source_matches_type CHECK (
        (movement_type = 'RECEIPT') = (source_receipt_item_id IS NOT NULL)
        AND (movement_type = 'RECEIPT') = (source_count_line_id IS NULL)),
    ADD CONSTRAINT inventory_movements_quantity_sign CHECK (
        CASE movement_type WHEN 'USAGE' THEN quantity_delta < 0 ELSE quantity_delta > 0 END);

CREATE TABLE stock_count_confirmations (
    token TEXT PRIMARY KEY CHECK (token ~ '^[0-9a-f]{48}$'),
    owner_id BIGINT NOT NULL CHECK (owner_id > 0),
    chat_id BIGINT NOT NULL CHECK (chat_id = owner_id),
    message_id BIGINT NOT NULL CHECK (message_id > 0),
    snapshot JSONB NOT NULL CHECK (jsonb_typeof(snapshot) = 'object'),
    created_at TIMESTAMPTZ NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL CHECK (expires_at = created_at + INTERVAL '10 minutes'),
    state TEXT NOT NULL CHECK (state IN ('pending', 'superseded', 'consumed')),
    count_id UUID UNIQUE REFERENCES stock_counts (count_id),
    UNIQUE (owner_id, chat_id, message_id),
    CHECK ((state = 'consumed') = (count_id IS NOT NULL))
);
COMMENT ON COLUMN stock_count_confirmations.owner_id IS
    'Telegram user ID of the person who made the draft (Owner, Admin or Karyawan)';
CREATE UNIQUE INDEX stock_count_one_pending
    ON stock_count_confirmations (owner_id, chat_id) WHERE state = 'pending';

REVOKE ALL ON stock_counts, stock_count_lines, stock_count_confirmations FROM PUBLIC;
