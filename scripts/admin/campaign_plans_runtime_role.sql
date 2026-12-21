-- Creative Agent CR1 (migration 0041): plans and their items are added once; only done_at is filled in.
GRANT SELECT, INSERT ON campaign_plans TO aios_goods_receipt_runtime;
GRANT SELECT, INSERT ON campaign_items TO aios_goods_receipt_runtime;
GRANT UPDATE (done_at, done_by_actor_reference) ON campaign_items TO aios_goods_receipt_runtime;
