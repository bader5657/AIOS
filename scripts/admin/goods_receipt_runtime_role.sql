-- Least privileges for the goods-receipt ("barang masuk") runtime role.
-- Run as the schema administrator after migration 0009. The role itself is
-- created separately with a generated password (see the activation runbook);
-- no password appears in this file.
-- No DELETE/TRUNCATE anywhere; no UPDATE on receipts, items or movements, so
-- posted history cannot be rewritten by the bot.
GRANT USAGE ON SCHEMA public TO aios_goods_receipt_runtime;
GRANT SELECT ON business_owner TO aios_goods_receipt_runtime;
GRANT SELECT, INSERT ON material_stock TO aios_goods_receipt_runtime;
GRANT UPDATE (stock_qty, updated_at) ON material_stock TO aios_goods_receipt_runtime;
GRANT SELECT, INSERT ON material_receipts TO aios_goods_receipt_runtime;
GRANT SELECT, INSERT ON material_receipt_items TO aios_goods_receipt_runtime;
GRANT SELECT, INSERT ON inventory_movements TO aios_goods_receipt_runtime;
GRANT SELECT, INSERT, UPDATE ON goods_receipt_confirmations TO aios_goods_receipt_runtime;
