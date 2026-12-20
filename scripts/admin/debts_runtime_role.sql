-- Utang (migration 0037, rencana K6) for the goods-receipt runtime role: debts and their entries are
-- added and only ever marked cancelled. Their payments are money records (granted with 0028).
GRANT SELECT, INSERT ON debts, debt_entries TO aios_goods_receipt_runtime;
GRANT UPDATE (cancelled_at, cancelled_by_actor_reference) ON debts, debt_entries TO aios_goods_receipt_runtime;
