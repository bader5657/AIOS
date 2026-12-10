-- HPP perkiraan (migration 0023) for the goods-receipt runtime role.
-- A cost rate is a setting: added, changed and removed. A product's work
-- lines are replaced with its recipe (deleted and added again), never
-- rewritten in place.
GRANT SELECT, INSERT, UPDATE, DELETE ON cost_rates TO aios_goods_receipt_runtime;
GRANT SELECT, INSERT, DELETE ON product_work TO aios_goods_receipt_runtime;
