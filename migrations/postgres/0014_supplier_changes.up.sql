-- Ganti nama dan gabung supplier (docs/business/daftar_supplier.md, tahap 4b).
-- Requires 0013. Apply with a schema-admin role only.
--
-- A merged supplier stays as a row pointing at the one it was merged into;
-- all its spellings are moved there, so its delivery notes count once.
-- Nothing is deleted. Every rename and merge is kept in supplier_events.
ALTER TABLE suppliers
    ADD COLUMN merged_into_supplier_id BIGINT NULL REFERENCES suppliers (supplier_id),
    ADD COLUMN merged_at TIMESTAMPTZ NULL,
    ADD CONSTRAINT suppliers_merged_consistent CHECK (
        (merged_into_supplier_id IS NULL) = (merged_at IS NULL)
        AND merged_into_supplier_id IS DISTINCT FROM supplier_id);

-- Only suppliers still in use need different names.
DROP INDEX suppliers_name_unique;
CREATE UNIQUE INDEX suppliers_name_unique ON suppliers (supplier_name_key(name))
    WHERE merged_into_supplier_id IS NULL;

CREATE TABLE supplier_events (
    event_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    supplier_id BIGINT NOT NULL REFERENCES suppliers (supplier_id),
    action TEXT NOT NULL CHECK (action IN ('rename', 'merge')),
    old_name TEXT NOT NULL,
    new_name TEXT NULL,
    merged_into_supplier_id BIGINT NULL REFERENCES suppliers (supplier_id),
    actor_reference TEXT NOT NULL CHECK (btrim(actor_reference) <> '' AND char_length(actor_reference) <= 128),
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CHECK ((action = 'rename') = (new_name IS NOT NULL)),
    CHECK ((action = 'merge') = (merged_into_supplier_id IS NOT NULL))
);
CREATE FUNCTION reject_supplier_event_mutation() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'supplier events are append-only';
END;
$$;
CREATE TRIGGER supplier_events_immutable
BEFORE UPDATE OR DELETE OR TRUNCATE ON supplier_events
FOR EACH STATEMENT EXECUTE FUNCTION reject_supplier_event_mutation();

REVOKE ALL ON supplier_events FROM PUBLIC;
