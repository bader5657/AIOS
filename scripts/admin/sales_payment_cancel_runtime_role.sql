-- Hapus pembayaran (migration 0035) for the goods-receipt runtime role: a payment is only marked
-- cancelled, never deleted or changed otherwise.
GRANT UPDATE (cancelled_at, cancelled_by_actor_reference) ON sales_payments TO aios_goods_receipt_runtime;
