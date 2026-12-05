-- Daftar supplier (migration 0013) for the goods-receipt runtime role.
-- The bot reads and adds suppliers and links spellings; it never deletes.
GRANT SELECT, INSERT ON suppliers TO aios_goods_receipt_runtime;
GRANT SELECT, INSERT, UPDATE ON supplier_names TO aios_goods_receipt_runtime;
