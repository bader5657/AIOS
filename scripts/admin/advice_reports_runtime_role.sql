-- Saran bulanan (migration 0038, rencana K5b) for the goods-receipt runtime role: a report is added once
-- per month and never rewritten; only its sent moment is filled in.
GRANT SELECT, INSERT ON advice_reports TO aios_goods_receipt_runtime;
GRANT UPDATE (sent_at) ON advice_reports TO aios_goods_receipt_runtime;
