-- Koreksi barang masuk (migration 0016) for the goods-receipt runtime role.
-- A cancellation can only be added; delivery notes are never changed.
-- Stock moves through the existing INSERT on inventory_movements and
-- UPDATE (stock_qty, updated_at) on material_stock.
GRANT SELECT, INSERT ON receipt_cancellations TO aios_goods_receipt_runtime;
