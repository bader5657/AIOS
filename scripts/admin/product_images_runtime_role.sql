-- Gambar produk (migration 0040, rencana AS) for the goods-receipt runtime role: a row is added once and
-- never rewritten or removed.
GRANT SELECT, INSERT ON product_images TO aios_goods_receipt_runtime;
