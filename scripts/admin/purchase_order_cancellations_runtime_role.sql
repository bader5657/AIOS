-- Koreksi PO (migration 0019) for the goods-receipt runtime role.
-- A cancellation can only be added; POs are never changed.
GRANT SELECT, INSERT ON purchase_order_cancellations TO aios_goods_receipt_runtime;
