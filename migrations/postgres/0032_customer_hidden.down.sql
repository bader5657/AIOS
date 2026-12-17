-- Undo 0032: removed customers show again; the log of removals goes.
DELETE FROM sales_changes WHERE field = 'hidden';
ALTER TABLE sales_changes DROP CONSTRAINT sales_changes_field_check;
ALTER TABLE sales_changes ADD CONSTRAINT sales_changes_field_check
    CHECK (field IN ('name', 'address', 'city', 'phone', 'notes', 'date'));
ALTER TABLE customers DROP COLUMN hidden_at;
