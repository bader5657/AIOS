-- Undo 0013. Saved delivery notes keep their supplier names; only the
-- supplier list and the spelling links are removed.
DROP INDEX material_receipts_supplier_key;
DROP TABLE supplier_names;
DROP TABLE suppliers;
DROP FUNCTION supplier_name_key(TEXT);
DROP FUNCTION supplier_name_clean(TEXT);
