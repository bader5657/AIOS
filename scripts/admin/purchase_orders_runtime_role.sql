-- PO pembelian (migration 0018) for the goods-receipt runtime role.
-- POs and their lines can only be added; drafts are updated as before.
GRANT SELECT, INSERT ON purchase_orders TO aios_goods_receipt_runtime;
GRANT SELECT, INSERT ON purchase_order_lines TO aios_goods_receipt_runtime;
GRANT SELECT, INSERT, UPDATE ON purchase_order_confirmations TO aios_goods_receipt_runtime;
