-- Stok barang jadi (migration 0024) for the goods-receipt runtime role.
-- Movements are add-only; the stock itself is products.stock_qty, which the
-- role already updates (products_runtime_role.sql).
GRANT SELECT, INSERT ON product_stock_movements TO aios_goods_receipt_runtime;
