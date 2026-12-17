-- Undo 0033. Refused while a cancellation exists: removing it would leave the
-- stock column out of step with the movements. Set the stock again with
-- update stok first if 0033 must really go.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM product_stock_movements WHERE kind = 'CANCEL') THEN
        RAISE EXCEPTION '0033 down refused: product stock cancellations exist';
    END IF;
END $$;
ALTER TABLE product_stock_movements
    DROP CONSTRAINT product_stock_movements_one_cancel,
    DROP CONSTRAINT product_stock_movements_cancel_check,
    DROP CONSTRAINT product_stock_movements_sign_check,
    DROP CONSTRAINT product_stock_movements_kind_check,
    DROP COLUMN cancels_movement_id,
    ADD CONSTRAINT product_stock_movements_kind_check CHECK (kind IN ('PRODUCTION', 'PURCHASE', 'COUNT', 'SALE')),
    ADD CONSTRAINT product_stock_movements_sign_check CHECK (
        CASE kind WHEN 'COUNT' THEN TRUE WHEN 'SALE' THEN quantity_delta < 0 ELSE quantity_delta > 0 END);
