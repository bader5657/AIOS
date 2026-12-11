-- Keuangan: impor rekening koran BCA (migration 0029) for the goods-receipt
-- runtime role. Imports are added and then only given their status: saved or
-- cancelled. Nothing else changes.
GRANT SELECT, INSERT ON finance_statements TO aios_goods_receipt_runtime;
GRANT UPDATE (status, saved_at, saved_by_actor_reference) ON finance_statements TO aios_goods_receipt_runtime;
