DROP TABLE goods_receipt_confirmations;
DROP INDEX material_stock_name_unit_uidx;
ALTER TABLE material_receipt_items
    DROP CONSTRAINT material_receipt_items_price_valid,
    DROP COLUMN line_total,
    DROP COLUMN unit_price;
