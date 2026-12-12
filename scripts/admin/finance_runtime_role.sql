-- Keuangan: dompet dan catatan uang (migration 0028) for the goods-receipt
-- runtime role. Wallets are added and given their sales-payment method;
-- categories are added; entries are add-only and only ever marked
-- cancelled. The category of an imported entry can also change (0030, the
-- database trigger keeps the rest fixed). Sales payments are read (granted with 0025).
GRANT SELECT, INSERT ON finance_wallets, finance_categories, finance_entries TO aios_goods_receipt_runtime;
GRANT UPDATE (sales_method) ON finance_wallets TO aios_goods_receipt_runtime;
GRANT UPDATE (cancelled_at, cancelled_by_actor_reference) ON finance_entries TO aios_goods_receipt_runtime;
GRANT UPDATE (category_id, category_changed_at, category_changed_by_actor_reference) ON finance_entries TO aios_goods_receipt_runtime;
