-- Only possible while every draft belongs to the Owner.
COMMENT ON COLUMN goods_receipt_confirmations.owner_id IS NULL;
ALTER TABLE goods_receipt_confirmations
    ADD CONSTRAINT goods_receipt_confirmations_owner_id_fkey
    FOREIGN KEY (owner_id) REFERENCES business_owner(telegram_user_id);
