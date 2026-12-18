-- Undo 0036 (akun dan sesi web). Everyone signs in through the bot's `web` link again.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'aios_goods_receipt_runtime') THEN
        REVOKE ALL ON web_accounts, web_sessions FROM aios_goods_receipt_runtime;
    END IF;
END $$;
DROP TABLE web_sessions;
DROP TABLE web_accounts;
