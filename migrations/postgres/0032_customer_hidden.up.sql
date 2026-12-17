-- Hapus pelanggan (Owner 2026-12-17, docs/business/orkestrator.md). Requires 0027.
-- Apply with a schema-admin role only.
--
-- A customer without any order (e.g. a test customer) may be removed by the
-- Owner. Customers are referenced by the registration audit (add-only) and by
-- orders, so the row stays and is only marked hidden: it no longer shows in
-- lists, buttons or forms. Every removal is kept in sales_changes.

ALTER TABLE customers ADD COLUMN hidden_at TIMESTAMPTZ NULL;

ALTER TABLE sales_changes DROP CONSTRAINT sales_changes_field_check;
ALTER TABLE sales_changes ADD CONSTRAINT sales_changes_field_check
    CHECK (field IN ('name', 'address', 'city', 'phone', 'notes', 'date', 'hidden'));
