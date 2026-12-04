-- Goods receipt ("barang masuk") via Telegram, Owner decisions 2026-12-05.
-- Requires 0002-0005 (material tables) and 0007 (business_owner).
-- Apply with a schema-admin role only.

-- Prices are whole rupiah; the line total is derived from quantity x price.
ALTER TABLE material_receipt_items
    ADD COLUMN unit_price NUMERIC(18,0) NULL,
    ADD COLUMN line_total NUMERIC(18,0) NULL,
    ADD CONSTRAINT material_receipt_items_price_valid CHECK (
        (unit_price IS NULL AND line_total IS NULL)
        OR (unit_price IS NOT NULL AND line_total IS NOT NULL
            AND unit_price >= 0 AND line_total = round(total_qty * unit_price))
    );

-- One stock row per material name and unit; names compare case-insensitively.
CREATE UNIQUE INDEX material_stock_name_unit_uidx
    ON material_stock (lower(btrim(name)), unit);

CREATE TABLE goods_receipt_confirmations (
    token TEXT PRIMARY KEY CHECK (token ~ '^[0-9a-f]{48}$'),
    owner_id BIGINT NOT NULL REFERENCES business_owner(telegram_user_id),
    chat_id BIGINT NOT NULL CHECK (chat_id = owner_id),
    message_id BIGINT NOT NULL CHECK (message_id > 0),
    snapshot JSONB NOT NULL CHECK (jsonb_typeof(snapshot) = 'object'),
    created_at TIMESTAMPTZ NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL CHECK (expires_at = created_at + INTERVAL '10 minutes'),
    state TEXT NOT NULL CHECK (state IN ('pending', 'superseded', 'consumed')),
    receipt_id UUID UNIQUE REFERENCES material_receipts(receipt_id),
    UNIQUE (owner_id, chat_id, message_id),
    CHECK ((state = 'consumed') = (receipt_id IS NOT NULL))
);
CREATE UNIQUE INDEX goods_receipt_one_pending
    ON goods_receipt_confirmations (owner_id, chat_id) WHERE state = 'pending';

REVOKE ALL ON goods_receipt_confirmations FROM PUBLIC;
