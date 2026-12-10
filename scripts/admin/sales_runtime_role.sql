-- Pesanan, nota penjualan dan pembayaran (migration 0025) for the
-- goods-receipt runtime role. Orders, notes and payments are add-only; an
-- order is only ever marked cancelled. Customers are read, never changed
-- here (customer registration has its own role).
GRANT SELECT ON customers TO aios_goods_receipt_runtime;
GRANT SELECT, INSERT ON sales_orders TO aios_goods_receipt_runtime;
GRANT UPDATE (cancelled_at, cancelled_by_actor_reference) ON sales_orders TO aios_goods_receipt_runtime;
GRANT SELECT, INSERT ON sales_order_lines, sales_notes, sales_note_lines, sales_payments
    TO aios_goods_receipt_runtime;
