-- Undo 0034: closed wallets open again (their entries were never removed); the change history goes.
-- The bot refuses to start while its role may still rename wallets without 0034, so that right goes too.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'aios_goods_receipt_runtime') THEN
        REVOKE UPDATE (name) ON finance_wallets FROM aios_goods_receipt_runtime;
    END IF;
END
$$;
DROP TABLE finance_wallet_changes;
ALTER TABLE finance_wallets DROP CONSTRAINT finance_wallets_closed_sales;
ALTER TABLE finance_wallets DROP CONSTRAINT finance_wallets_closed;
ALTER TABLE finance_wallets DROP COLUMN closed_by_actor_reference;
ALTER TABLE finance_wallets DROP COLUMN closed_at;
