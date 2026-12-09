-- Stok menipis: a minimum per material (rencana F1,
-- docs/business/stok_menipis.md). Requires 0003. Apply with a schema-admin
-- role only.
--
-- Owner approved F1 on 2026-12-09. The Owner and Admins set a minimum per
-- material; the bot warns when the stock is at or below it, in `stok`, after
-- sisa bahan and in the daily recap. Only a warning: nothing is blocked.

CREATE TABLE material_minimums (
    material_id UUID NOT NULL PRIMARY KEY REFERENCES material_stock (material_id),
    min_qty NUMERIC(20,6) NOT NULL CHECK (min_qty > 0),
    updated_at TIMESTAMPTZ NOT NULL,
    updated_by_actor_reference TEXT NOT NULL
        CHECK (btrim(updated_by_actor_reference) <> '' AND char_length(updated_by_actor_reference) <= 128)
);

REVOKE ALL ON material_minimums FROM PUBLIC;
