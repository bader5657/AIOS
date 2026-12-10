-- Ubah pelanggan dan tanggal penjualan (migration 0027) for the
-- goods-receipt runtime role. Only the customer's data fields and the day
-- of an order, a note or a payment may be changed; amounts, goods and
-- stock never. Every change is added to sales_changes, which is add-only.
GRANT UPDATE (name, address, city, notes, phone) ON customers TO aios_goods_receipt_runtime;
GRANT UPDATE (order_date) ON sales_orders TO aios_goods_receipt_runtime;
GRANT UPDATE (note_date) ON sales_notes TO aios_goods_receipt_runtime;
GRANT UPDATE (paid_on) ON sales_payments TO aios_goods_receipt_runtime;
GRANT SELECT, INSERT ON sales_changes TO aios_goods_receipt_runtime;
