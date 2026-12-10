-- Undo 0026. Prices go back to a price per piece, rounded to rupiah.
UPDATE product_stock_movements SET unit_price = greatest(1, round(unit_price / price_unit_size))
    WHERE price_unit_size > 1;
ALTER TABLE product_stock_movements
    DROP CONSTRAINT product_stock_movements_price_unit,
    DROP COLUMN price_unit_size,
    DROP COLUMN price_unit;
UPDATE sales_order_lines SET unit_price = round(unit_price / unit_size) WHERE unit_size <> 1;
ALTER TABLE sales_order_lines
    DROP CONSTRAINT sales_order_lines_kodi,
    DROP CONSTRAINT sales_order_lines_unit_size,
    DROP CONSTRAINT sales_order_lines_units,
    DROP COLUMN unit_quantity,
    DROP COLUMN unit_size,
    DROP COLUMN unit;
UPDATE products SET sale_price = greatest(1, round(sale_price / CASE sale_unit WHEN 'kodi' THEN 20
                                                                  WHEN 'ikat' THEN pieces_per_bundle ELSE 1 END))
    WHERE sale_unit IN ('kodi', 'ikat');
UPDATE products SET buy_price = greatest(1, round(buy_price / CASE buy_unit WHEN 'kodi' THEN 20
                                                                WHEN 'ikat' THEN pieces_per_bundle ELSE 1 END))
    WHERE buy_unit IN ('kodi', 'ikat');
ALTER TABLE products
    DROP CONSTRAINT products_bundle_known,
    DROP COLUMN buy_unit,
    DROP COLUMN sale_unit,
    DROP COLUMN pieces_per_bundle;
