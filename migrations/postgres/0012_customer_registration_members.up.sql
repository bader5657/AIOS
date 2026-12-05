-- Customer registration for Admin / Karyawan (docs/business/sistem_peran.md,
-- tahap 3b-2). Requires 0007 and 0010. Apply with a schema-admin role only.
-- A confirmation now belongs to whoever made it: the Owner or an active
-- member. The application checks access in the same transaction, under the
-- business_owner row lock that already serializes every customer request.
ALTER TABLE customer_confirmations
    DROP CONSTRAINT customer_confirmations_owner_id_fkey;
COMMENT ON COLUMN customer_confirmations.owner_id IS
    'Telegram user ID of the person who made the draft (Owner, Admin or Karyawan)';

-- Newest draft message per Admin / Karyawan; the Owner keeps
-- business_owner.last_draft_message_id.
CREATE TABLE customer_draft_cursors (
    telegram_user_id BIGINT PRIMARY KEY
        REFERENCES business_members(telegram_user_id),
    last_draft_message_id BIGINT NOT NULL CHECK (last_draft_message_id > 0)
);
REVOKE ALL ON customer_draft_cursors FROM PUBLIC;
