-- Pembuat Konten (migration 0039, rencana KT) for the goods-receipt runtime role: a draft is added once and
-- never rewritten; only the moment it was used is filled in.
GRANT SELECT, INSERT ON content_drafts TO aios_goods_receipt_runtime;
GRANT UPDATE (used_at, used_by_actor_reference) ON content_drafts TO aios_goods_receipt_runtime;
