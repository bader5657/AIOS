-- Stok menipis (migration 0017) for the goods-receipt runtime role.
-- A minimum is a setting: it is added, changed and removed (0 removes it).
GRANT SELECT, INSERT, UPDATE, DELETE ON material_minimums TO aios_goods_receipt_runtime;
