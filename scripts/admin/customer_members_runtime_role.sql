-- Customer registration for Admin / Karyawan: extra least privileges for
-- aios_customer_runtime. Run as the schema administrator after migration
-- 0012 (and after scripts/admin/customer_registration_runtime_role.sql,
-- which never touches these two tables). No password or secret here.
-- Read-only on business_members (only the Owner manages people); no DELETE.
GRANT SELECT ON business_members TO aios_customer_runtime;
GRANT SELECT, INSERT, UPDATE ON customer_draft_cursors TO aios_customer_runtime;
