-- Undo 0015. Only possible before any count was saved: usage movements
-- would otherwise lose their source. Stock levels are not changed back.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM stock_counts) THEN
        RAISE EXCEPTION 'stock counts were saved; 0015 cannot be undone';
    END IF;
END
$$;
ALTER TABLE inventory_movements
    DROP CONSTRAINT inventory_movements_quantity_sign,
    DROP CONSTRAINT inventory_movements_source_matches_type,
    DROP CONSTRAINT inventory_movements_type_valid,
    ADD CONSTRAINT inventory_movements_type_valid CHECK (movement_type IN ('RECEIPT')),
    ADD CONSTRAINT inventory_movements_quantity_positive CHECK (quantity_delta > 0),
    DROP COLUMN source_count_line_id,
    ALTER COLUMN source_receipt_item_id SET NOT NULL;
DROP TABLE stock_count_confirmations;
DROP TABLE stock_count_lines;
DROP TABLE stock_counts;
