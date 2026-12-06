-- Koreksi barang masuk: a saved delivery note is cancelled, then recorded
-- again with the goods form (rencana no 6b, docs/business/koreksi_stok.md).
-- Requires 0003 and 0015. Apply with a schema-admin role only.
--
-- Owner decisions 2026-12-06: the Owner and Admins cancel; the note and its
-- lines are never rewritten, the cancellation is kept as its own row. Stock
-- goes back by the note's quantities, except for a material counted with
-- sisa bahan after the note was saved: its stock already follows the count.

CREATE TABLE receipt_cancellations (
    receipt_id UUID NOT NULL PRIMARY KEY REFERENCES material_receipts (receipt_id),
    cancelled_at TIMESTAMPTZ NOT NULL,
    cancelled_by_actor_reference TEXT NOT NULL
        CHECK (btrim(cancelled_by_actor_reference) <> '' AND char_length(cancelled_by_actor_reference) <= 128)
);

-- A movement that takes a cancelled line's quantity back out of stock.
ALTER TABLE inventory_movements
    ADD COLUMN source_cancelled_item_id UUID NULL UNIQUE REFERENCES material_receipt_items (receipt_item_id),
    DROP CONSTRAINT inventory_movements_type_valid,
    DROP CONSTRAINT inventory_movements_source_matches_type,
    DROP CONSTRAINT inventory_movements_quantity_sign,
    ADD CONSTRAINT inventory_movements_type_valid
        CHECK (movement_type IN ('RECEIPT', 'USAGE', 'COUNT_SURPLUS', 'RECEIPT_CANCEL')),
    ADD CONSTRAINT inventory_movements_source_matches_type CHECK (
        (movement_type = 'RECEIPT') = (source_receipt_item_id IS NOT NULL)
        AND (movement_type IN ('USAGE', 'COUNT_SURPLUS')) = (source_count_line_id IS NOT NULL)
        AND (movement_type = 'RECEIPT_CANCEL') = (source_cancelled_item_id IS NOT NULL)),
    ADD CONSTRAINT inventory_movements_quantity_sign CHECK (
        CASE WHEN movement_type IN ('USAGE', 'RECEIPT_CANCEL') THEN quantity_delta < 0
             ELSE quantity_delta > 0 END);

REVOKE ALL ON receipt_cancellations FROM PUBLIC;
