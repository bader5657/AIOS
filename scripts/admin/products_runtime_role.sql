-- Produk dan resep (migration 0022) for the goods-receipt runtime role.
-- A product is a setting: added and changed; a removed product is only made
-- inactive (no DELETE). A recipe is replaced on a change, so its lines are
-- deleted and added again.
GRANT SELECT, INSERT, UPDATE ON products TO aios_goods_receipt_runtime;
GRANT SELECT, INSERT, DELETE ON product_materials TO aios_goods_receipt_runtime;
