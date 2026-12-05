-- Ganti nama dan gabung supplier (migration 0014) for the goods-receipt role.
-- Only the name and the merge columns may change; nothing can be deleted.
GRANT UPDATE (name, merged_into_supplier_id, merged_at) ON suppliers TO aios_goods_receipt_runtime;
GRANT SELECT, INSERT ON supplier_events TO aios_goods_receipt_runtime;
