-- Sisa bahan (migration 0015) for the goods-receipt runtime role.
-- Counts and their lines can only be added; drafts are updated as before.
-- Stock is changed through the existing UPDATE (stock_qty, updated_at).
GRANT SELECT, INSERT ON stock_counts TO aios_goods_receipt_runtime;
GRANT SELECT, INSERT ON stock_count_lines TO aios_goods_receipt_runtime;
GRANT SELECT, INSERT, UPDATE ON stock_count_confirmations TO aios_goods_receipt_runtime;
