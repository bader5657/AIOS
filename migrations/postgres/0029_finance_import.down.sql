-- Undo 0029: removes every imported entry and import. Do not run without guidance.
DELETE FROM finance_entries WHERE import_id IS NOT NULL;
ALTER TABLE finance_entries DROP CONSTRAINT finance_entries_import;
ALTER TABLE finance_entries DROP COLUMN import_id;
DROP TABLE finance_imports;
DELETE FROM finance_categories c WHERE c.side = 'usaha' AND lower(c.name) = 'biaya bank'
    AND NOT EXISTS (SELECT 1 FROM finance_entries e WHERE e.category_id = c.category_id);
