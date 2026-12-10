-- Stok barang jadi (rencana No 10a, docs/business/stok_barang.md). Requires
-- 0015 and 0022. Apply with a schema-admin role only.
--
-- Owner decisions 2026-12-10: there are two stocks, materials (sheets, glue,
-- ...; unchanged, counted with sisa bahan) and finished products ready to
-- sell. Product stock grows from production (finished in 1-3 days, recorded
-- by the Owner, an Admin or a Karyawan) and from products bought ready-made;
-- it falls when an order is sent (10b); a count corrects it, with materials,
-- in one form. Materials are never taken from stock by a recipe.

ALTER TABLE products
    ADD COLUMN stock_qty INTEGER NOT NULL DEFAULT 0 CHECK (stock_qty >= 0);

-- Every change of a product's stock, add-only. A count line points at the
-- material count (stock_counts) it was saved with.
CREATE TABLE product_stock_movements (
    movement_id UUID NOT NULL PRIMARY KEY,
    product_id UUID NOT NULL REFERENCES products (product_id),
    kind TEXT NOT NULL CHECK (kind IN ('PRODUCTION', 'PURCHASE', 'COUNT')),
    quantity_delta INTEGER NOT NULL CHECK (quantity_delta <> 0 AND quantity_delta BETWEEN -10000000 AND 10000000),
    balance_after INTEGER NOT NULL CHECK (balance_after >= 0),
    unit_price NUMERIC(14,0) CHECK (unit_price IS NULL OR unit_price > 0),
    count_id UUID REFERENCES stock_counts (count_id),
    occurred_at TIMESTAMPTZ NOT NULL,
    posting_actor_reference TEXT NOT NULL
        CHECK (btrim(posting_actor_reference) <> '' AND char_length(posting_actor_reference) <= 128),
    CHECK (kind = 'COUNT' OR quantity_delta > 0),
    CHECK ((kind = 'COUNT') = (count_id IS NOT NULL)),
    CHECK (kind = 'PURCHASE' OR unit_price IS NULL),
    UNIQUE (count_id, product_id)
);
CREATE INDEX product_stock_movements_product ON product_stock_movements (product_id, occurred_at);

REVOKE ALL ON product_stock_movements FROM PUBLIC;
