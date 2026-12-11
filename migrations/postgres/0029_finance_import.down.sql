-- Reverses 0029_finance_import. Only safe while no import has been saved.
ALTER TABLE finance_entries DROP CONSTRAINT finance_entries_import;
ALTER TABLE finance_entries DROP COLUMN statement_id;
DROP TABLE finance_statements;
