-- Undo 0016. Only possible before any delivery note was cancelled: the stock
-- movements of a cancellation would otherwise lose their source.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM receipt_cancellations) THEN
        RAISE EXCEPTION 'delivery notes were cancelled; 0016 cannot be undone';
    END IF;
END
$$;
ALTER TABLE inventory_movements
    DROP CONSTRAINT inventory_movements_quantity_sign,
    DROP CONSTRAINT inventory_movements_source_matches_type,
    DROP CONSTRAINT inventory_movements_type_valid,
    ADD CONSTRAINT inventory_movements_type_valid
        CHECK (movement_type IN ('RECEIPT', 'USAGE', 'COUNT_SURPLUS')),
    ADD CONSTRAINT inventory_movements_source_matches_type CHECK (
        (movement_type = 'RECEIPT') = (source_receipt_item_id IS NOT NULL)
        AND (movement_type = 'RECEIPT') = (source_count_line_id IS NULL)),
    ADD CONSTRAINT inventory_movements_quantity_sign CHECK (
        CASE movement_type WHEN 'USAGE' THEN quantity_delta < 0 ELSE quantity_delta > 0 END),
    DROP COLUMN source_cancelled_item_id;
DROP TABLE receipt_cancellations;
