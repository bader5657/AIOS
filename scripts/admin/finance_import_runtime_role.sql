-- Keuangan: impor e-Statement BCA (migration 0029) for the goods-receipt
-- runtime role. Imports are added and only ever marked cancelled; their
-- entries are ordinary finance entries (grants of 0028).
GRANT SELECT, INSERT ON finance_imports TO aios_goods_receipt_runtime;
GRANT UPDATE (cancelled_at, cancelled_by_actor_reference) ON finance_imports TO aios_goods_receipt_runtime;
