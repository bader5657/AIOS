-- Back to Owner-only drafts. Drafts already made by Admin / Karyawan stay as
-- history: NOT VALID checks only rows written from now on, so the rollback
-- works whatever members saved before.
COMMENT ON COLUMN goods_receipt_confirmations.owner_id IS NULL;
ALTER TABLE goods_receipt_confirmations
    ADD CONSTRAINT goods_receipt_confirmations_owner_id_fkey
    FOREIGN KEY (owner_id) REFERENCES business_owner(telegram_user_id) NOT VALID;
