-- Undo 0030: category changes of imported entries are kept as they are; only the rule and the audit columns go.
REVOKE UPDATE (category_id, category_changed_at, category_changed_by_actor_reference)
    ON finance_entries FROM aios_goods_receipt_runtime;
DROP TRIGGER finance_entries_guard ON finance_entries;
DROP FUNCTION finance_entries_guard();
ALTER TABLE finance_entries DROP CONSTRAINT finance_entries_category_changed;
ALTER TABLE finance_entries DROP COLUMN category_changed_by_actor_reference;
ALTER TABLE finance_entries DROP COLUMN category_changed_at;
