-- Surat jalan dicocokkan dengan PO (migration 0021) for the goods-receipt
-- runtime role. A match can only be added; closed POs (0020) are only read.
GRANT SELECT, INSERT ON purchase_order_receipts TO aios_goods_receipt_runtime;
GRANT SELECT ON purchase_order_closures TO aios_goods_receipt_runtime;
