-- Akun web (migration 0036) for the goods-receipt runtime role: accounts are added and changed,
-- never deleted by the bot; sessions are added and removed (sign out, expiry).
GRANT SELECT, INSERT, UPDATE ON web_accounts TO aios_goods_receipt_runtime;
GRANT SELECT, INSERT, DELETE ON web_sessions TO aios_goods_receipt_runtime;
