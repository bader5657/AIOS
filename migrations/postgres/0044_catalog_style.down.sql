-- Reverses 0044_catalog_style.up.sql. Fails while a "katalog" picture is kept; Owner approval only.
ALTER TABLE product_images DROP CONSTRAINT product_images_style_check;
ALTER TABLE product_images ADD CONSTRAINT product_images_style_check
    CHECK (style IN ('polos', 'bingkai', 'label'));
