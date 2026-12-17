-- Hapus pelanggan (migration 0032) for the goods-receipt runtime role.
-- Only the hidden mark may be set; the row itself is never deleted. Every
-- removal is added to sales_changes (already granted by
-- sales_changes_runtime_role.sql).
GRANT UPDATE (hidden_at) ON customers TO aios_goods_receipt_runtime;
