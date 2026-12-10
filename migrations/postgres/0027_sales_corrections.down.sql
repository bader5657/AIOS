-- Undo 0027: the change log goes; a note's day is again when it was made.
DROP TABLE sales_changes;
ALTER TABLE sales_notes DROP COLUMN note_date;
