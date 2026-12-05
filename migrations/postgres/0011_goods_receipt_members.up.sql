-- Goods receipt for Admin / Karyawan (docs/business/sistem_peran.md, tahap 3b).
-- Requires 0009 and 0010. Apply with a schema-admin role only.
-- A draft now belongs to whoever made it: the Owner or an active member. The
-- application checks access (business_owner / business_members) in the same
-- transaction; the column keeps its name so no code or index changes.
ALTER TABLE goods_receipt_confirmations
    DROP CONSTRAINT goods_receipt_confirmations_owner_id_fkey;
COMMENT ON COLUMN goods_receipt_confirmations.owner_id IS
    'Telegram user ID of the person who made the draft (Owner, Admin or Karyawan)';
