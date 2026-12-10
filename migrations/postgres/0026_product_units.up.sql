-- Satuan barang jadi: kodi dan ikat/coli (rencana No 10b-2,
-- docs/business/satuan_barang.md). Requires 0025. Apply with a schema-admin
-- role only.
--
-- Owner decisions 2026-12-10: stock stays in pieces (lembar); a kodi is 20
-- pieces; an ikat (= coli) holds 20, 40, 50, 100... pieces, so a product may
-- keep its usual isi and a line may give its own. A price goes with the unit
-- it is written with. Banyaknya on the nota is lembar, box or kodi; lembar and
-- box are one piece each (pcs is the unnamed piece).

ALTER TABLE products
    ADD COLUMN pieces_per_bundle INTEGER CHECK (pieces_per_bundle BETWEEN 1 AND 100000),
    ADD COLUMN sale_unit TEXT CHECK (sale_unit IN ('pcs', 'lembar', 'box', 'kodi', 'ikat')),
    ADD COLUMN buy_unit TEXT CHECK (buy_unit IN ('pcs', 'lembar', 'box', 'kodi', 'ikat')),
    ADD CONSTRAINT products_bundle_known CHECK (
        pieces_per_bundle IS NOT NULL OR (sale_unit IS DISTINCT FROM 'ikat' AND buy_unit IS DISTINCT FROM 'ikat'));

-- An order line keeps what was written: `40 kodi` at Rp30.000 a kodi is
-- 800 pieces (quantity) of 40 units (unit_quantity) of 20 (unit_size).
ALTER TABLE sales_order_lines
    ADD COLUMN unit TEXT NOT NULL DEFAULT 'pcs' CHECK (unit IN ('pcs', 'lembar', 'box', 'kodi', 'ikat')),
    ADD COLUMN unit_size INTEGER NOT NULL DEFAULT 1 CHECK (unit_size BETWEEN 1 AND 100000),
    ADD COLUMN unit_quantity NUMERIC(14,3);
UPDATE sales_order_lines SET unit_quantity = quantity;
ALTER TABLE sales_order_lines
    ALTER COLUMN unit_quantity SET NOT NULL,
    ADD CONSTRAINT sales_order_lines_units CHECK (unit_quantity > 0 AND quantity = unit_quantity * unit_size),
    ADD CONSTRAINT sales_order_lines_unit_size CHECK (unit NOT IN ('pcs', 'lembar', 'box') OR unit_size = 1),
    ADD CONSTRAINT sales_order_lines_kodi CHECK (unit <> 'kodi' OR unit_size = 20);

-- A ready-made purchase price is per the unit it was written with.
ALTER TABLE product_stock_movements
    ADD COLUMN price_unit TEXT CHECK (price_unit IN ('pcs', 'lembar', 'box', 'kodi', 'ikat')),
    ADD COLUMN price_unit_size INTEGER CHECK (price_unit_size BETWEEN 1 AND 100000),
    ADD CONSTRAINT product_stock_movements_price_unit CHECK (
        (price_unit IS NULL) = (price_unit_size IS NULL) AND (unit_price IS NOT NULL OR price_unit IS NULL));
