-- Undo 0014. Merges already done stay done: their spellings keep pointing at
-- the supplier they were merged into; a merged supplier then shows in the
-- list again with no delivery notes. A merged supplier keeps its row, so
-- the full-name uniqueness of 0013 can only come back if no merged supplier
-- shares a name with one still in use.
DROP TABLE supplier_events;
DROP FUNCTION reject_supplier_event_mutation();
DROP INDEX suppliers_name_unique;
ALTER TABLE suppliers
    DROP CONSTRAINT suppliers_merged_consistent,
    DROP COLUMN merged_at,
    DROP COLUMN merged_into_supplier_id;
CREATE UNIQUE INDEX suppliers_name_unique ON suppliers (supplier_name_key(name));
