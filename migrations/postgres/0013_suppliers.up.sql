-- Daftar supplier (docs/business/daftar_supplier.md, rencana no 4).
-- Requires 0003 (material_receipts). Apply with a schema-admin role only.
--
-- A supplier delivery note keeps the supplier name exactly as written
-- (material_receipts is never rewritten). Every written spelling is a row in
-- supplier_names that points at one supplier, so different spellings of the
-- same supplier count once. A spelling with no supplier yet (supplier_id NULL)
-- waits for the Owner or an Admin to choose (Owner decision 2026-12-05).

-- Spaces collapsed and trimmed: the name as it is stored and shown.
CREATE FUNCTION supplier_name_clean(name TEXT) RETURNS TEXT
    LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
    RETURN btrim(regexp_replace(name, '\s+', ' ', 'g'));

-- ... and lower-cased: "PT  Maju " and "pt maju" are one name.
CREATE FUNCTION supplier_name_key(name TEXT) RETURNS TEXT
    LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
    RETURN lower(supplier_name_clean(name));

CREATE TABLE suppliers (
    supplier_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    created_by_actor_reference TEXT NOT NULL,
    CONSTRAINT suppliers_name_valid CHECK (
        name = supplier_name_clean(name)
        AND name <> '' AND char_length(name) <= 128),
    CONSTRAINT suppliers_created_by_valid CHECK (
        btrim(created_by_actor_reference) <> '' AND char_length(created_by_actor_reference) <= 128)
);
CREATE UNIQUE INDEX suppliers_name_unique ON suppliers (supplier_name_key(name));

CREATE TABLE supplier_names (
    name_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name_key TEXT NOT NULL UNIQUE,
    sample_name TEXT NOT NULL,
    supplier_id BIGINT NULL REFERENCES suppliers (supplier_id),
    created_at TIMESTAMPTZ NOT NULL,
    decided_at TIMESTAMPTZ NULL,
    decided_by_actor_reference TEXT NULL,
    CONSTRAINT supplier_names_key_matches CHECK (name_key = supplier_name_key(sample_name)),
    CONSTRAINT supplier_names_sample_valid CHECK (
        sample_name = supplier_name_clean(sample_name)
        AND sample_name <> '' AND char_length(sample_name) <= 128),
    CONSTRAINT supplier_names_decided CHECK (
        (supplier_id IS NULL) = (decided_at IS NULL)
        AND (decided_at IS NULL) = (decided_by_actor_reference IS NULL)),
    CONSTRAINT supplier_names_decided_by_valid CHECK (
        decided_by_actor_reference IS NULL
        OR (btrim(decided_by_actor_reference) <> '' AND char_length(decided_by_actor_reference) <= 128))
);
CREATE INDEX supplier_names_supplier ON supplier_names (supplier_id);
CREATE INDEX supplier_names_pending ON supplier_names (created_at) WHERE supplier_id IS NULL;
CREATE INDEX material_receipts_supplier_key ON material_receipts (supplier_name_key(supplier_name));

-- Suppliers already written on saved delivery notes. Only exactly the same
-- name (ignoring spaces and capitals) becomes one supplier; similar names are
-- left for the Owner / Admin to merge.
INSERT INTO suppliers (name, created_at, created_by_actor_reference)
SELECT (array_agg(supplier_name_clean(supplier_name)
                  ORDER BY received_at DESC, receipt_id))[1],
       min(received_at), 'migration:0013'
FROM material_receipts
GROUP BY supplier_name_key(supplier_name)
ORDER BY min(received_at);

INSERT INTO supplier_names (name_key, sample_name, supplier_id, created_at, decided_at, decided_by_actor_reference)
SELECT supplier_name_key(name), name, supplier_id, created_at, created_at, 'migration:0013'
FROM suppliers ORDER BY supplier_id;

REVOKE ALL ON suppliers, supplier_names FROM PUBLIC;
