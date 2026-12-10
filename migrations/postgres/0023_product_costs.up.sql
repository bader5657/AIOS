-- HPP perkiraan (rencana No 9, docs/business/hpp.md). Requires 0022. Apply
-- with a schema-admin role only.
--
-- Owner decisions 2026-12-10: the cost of a piece is its materials at their
-- last price, plus work: a daily wage (the pond operator, Rp135.000 a day he
-- comes in) divided by the pieces made in a day, and monthly costs
-- (electricity, Rp1.000.000) divided by 20 working days and the same pieces.
-- A product bought ready-made from a partner has a buy price. A product says
-- how it is joined (lem, stitching, langsung). Only the Owner sees the HPP
-- and the profit.

ALTER TABLE products
    ADD COLUMN joining TEXT CHECK (joining IN ('lem', 'stitching', 'langsung')),
    ADD COLUMN buy_price NUMERIC(14,0) CHECK (buy_price IS NULL OR buy_price > 0);

-- A cost the Owner pays: per day worked (a wage) or per month (electricity,
-- spread over `days_per_month` working days). Settings: changed and removed.
CREATE TABLE cost_rates (
    rate_id UUID NOT NULL PRIMARY KEY,
    name TEXT NOT NULL CHECK (btrim(name) <> '' AND char_length(name) <= 40),
    amount NUMERIC(14,0) NOT NULL CHECK (amount > 0),
    per_month BOOLEAN NOT NULL,
    days_per_month SMALLINT CHECK (days_per_month BETWEEN 1 AND 31),
    updated_at TIMESTAMPTZ NOT NULL,
    updated_by_actor_reference TEXT NOT NULL
        CHECK (btrim(updated_by_actor_reference) <> '' AND char_length(updated_by_actor_reference) <= 128),
    CHECK (per_month = (days_per_month IS NOT NULL))
);

CREATE UNIQUE INDEX cost_rates_name ON cost_rates (lower(regexp_replace(btrim(name), '[[:space:]]+', ' ', 'g')));

-- The daily work a product needs: which wage, and how many pieces are made
-- in a day. Replaced with the recipe when a product changes.
CREATE TABLE product_work (
    product_id UUID NOT NULL REFERENCES products (product_id),
    line_number SMALLINT NOT NULL CHECK (line_number BETWEEN 1 AND 10),
    rate_id UUID NOT NULL REFERENCES cost_rates (rate_id) ON DELETE CASCADE,
    pieces_per_day INTEGER NOT NULL CHECK (pieces_per_day BETWEEN 1 AND 10000000),
    PRIMARY KEY (product_id, line_number),
    UNIQUE (product_id, rate_id)
);

REVOKE ALL ON cost_rates FROM PUBLIC;
REVOKE ALL ON product_work FROM PUBLIC;
