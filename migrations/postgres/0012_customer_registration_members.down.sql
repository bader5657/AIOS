-- Back to Owner-only drafts. Drafts and customers already made by Admin /
-- Karyawan stay as history: NOT VALID checks only rows written from now on.
DROP TABLE customer_draft_cursors;
COMMENT ON COLUMN customer_confirmations.owner_id IS NULL;
ALTER TABLE customer_confirmations
    ADD CONSTRAINT customer_confirmations_owner_id_fkey
    FOREIGN KEY (owner_id) REFERENCES business_owner(telegram_user_id) NOT VALID;
