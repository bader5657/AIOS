-- Least privileges for registering Admin / Karyawan ("sistem peran").
-- Run as the schema administrator after migration 0010. The bot uses the
-- existing goods-receipt runtime role and connection for this, so no new
-- role, password or connection string is needed.
-- No DELETE/TRUNCATE; the event log is insert-only; business_owner stays
-- read-only (the Owner is enrolled by an administrator, never by the bot).
GRANT SELECT, INSERT, UPDATE ON business_members TO aios_goods_receipt_runtime;
GRANT SELECT, INSERT ON business_member_events TO aios_goods_receipt_runtime;
