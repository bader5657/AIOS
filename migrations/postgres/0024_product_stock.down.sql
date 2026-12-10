-- Undo 0024: product stock movements and the stock column go; products stay.
DROP TABLE product_stock_movements;
ALTER TABLE products DROP COLUMN stock_qty;
