-- Produk dan resep bahan (rencana No 7, docs/business/produk_resep.md).
-- Requires 0003. Apply with a schema-admin role only.
--
-- Owner decisions 2026-12-10: the Owner and Admins add and change products;
-- a product may use more than one material (sheets with an out, glue, string,
-- ...); a product has a size and a sale price. A product and its recipe are
-- settings: a change replaces the recipe, a removed product is kept inactive.

CREATE TABLE products (
    product_id UUID NOT NULL PRIMARY KEY,
    name TEXT NOT NULL CHECK (btrim(name) <> '' AND char_length(name) <= 80),
    size TEXT CHECK (size IS NULL OR (btrim(size) <> '' AND char_length(size) <= 40)),
    sale_price NUMERIC(14,0) CHECK (sale_price IS NULL OR sale_price > 0),
    is_active BOOLEAN NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL,
    updated_by_actor_reference TEXT NOT NULL
        CHECK (btrim(updated_by_actor_reference) <> '' AND char_length(updated_by_actor_reference) <= 128)
);

-- One active product per name, whatever the case or spacing.
CREATE UNIQUE INDEX products_active_name ON products (lower(regexp_replace(btrim(name), '[[:space:]]+', ' ', 'g')))
    WHERE is_active;

-- One line per material: what one piece of the product uses. A sheet is
-- written with its out (1 sheet gives `out_count` pieces, so 1/out sheet
-- per piece); anything else with a quantity per piece.
CREATE TABLE product_materials (
    product_id UUID NOT NULL REFERENCES products (product_id),
    line_number SMALLINT NOT NULL CHECK (line_number BETWEEN 1 AND 20),
    material_id UUID NOT NULL REFERENCES material_stock (material_id),
    out_count SMALLINT CHECK (out_count IS NULL OR out_count BETWEEN 1 AND 99),
    qty_per_piece NUMERIC(20,6) CHECK (qty_per_piece IS NULL OR qty_per_piece > 0),
    PRIMARY KEY (product_id, line_number),
    UNIQUE (product_id, material_id),
    CHECK ((out_count IS NULL) <> (qty_per_piece IS NULL))
);

REVOKE ALL ON products FROM PUBLIC;
REVOKE ALL ON product_materials FROM PUBLIC;
