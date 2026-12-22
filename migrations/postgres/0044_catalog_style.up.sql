-- Katalog produk AS5 (docs/business/aset_digital.md).
-- Apply with a schema-admin role only; no new grants (product_images keeps its rights from 0040).
--
-- Owner 2026-12-22: a social media catalog picture per product (photo, size P × L × T and supporting lines,
-- no name and no price) is kept with the other product pictures, under the new style "katalog".

ALTER TABLE product_images DROP CONSTRAINT product_images_style_check;
ALTER TABLE product_images ADD CONSTRAINT product_images_style_check
    CHECK (style IN ('polos', 'bingkai', 'label', 'katalog'));
