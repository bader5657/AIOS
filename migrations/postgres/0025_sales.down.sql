-- Undo 0025. Sale movements go with their notes; the stock column keeps its
-- value (set it again with update stok if a sale took it below zero).
DELETE FROM product_stock_movements WHERE kind = 'SALE';
ALTER TABLE product_stock_movements
    DROP CONSTRAINT product_stock_movements_one_sale,
    DROP CONSTRAINT product_stock_movements_sale_check,
    DROP CONSTRAINT product_stock_movements_sign_check,
    DROP CONSTRAINT product_stock_movements_kind_check,
    DROP COLUMN sales_note_id,
    ADD CONSTRAINT product_stock_movements_kind_check CHECK (kind IN ('PRODUCTION', 'PURCHASE', 'COUNT')),
    ADD CONSTRAINT product_stock_movements_check CHECK (kind = 'COUNT' OR quantity_delta > 0);
DROP TABLE sales_payments;
DROP TABLE sales_note_lines;
DROP TABLE sales_notes;
DROP TABLE sales_order_lines;
DROP TABLE sales_orders;
UPDATE products SET stock_qty = 0 WHERE stock_qty < 0;
UPDATE product_stock_movements SET balance_after = 0 WHERE balance_after < 0;
ALTER TABLE product_stock_movements ADD CONSTRAINT product_stock_movements_balance_after_check
    CHECK (balance_after >= 0);
ALTER TABLE products ADD CONSTRAINT products_stock_qty_check CHECK (stock_qty >= 0);
