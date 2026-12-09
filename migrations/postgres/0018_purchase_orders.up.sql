-- PO pembelian (rencana No 8 tahap 2, langkah 8b,
-- docs/business/laporan_pembelian.md). Requires 0003. Apply with a
-- schema-admin role only.
--
-- Owner decisions 2026-12-09: a PO photo is read by AI, checked in a
-- preview and saved with Simpan by the Owner or an Admin. A material is its
-- category (EF / SF), sheet size and grammage. Prices are per supplier and
-- include PPN. The DP asked for is recorded; a DP that is not 50% is only a
-- warning. A PO never changes stock. Only the form's fields are stored:
-- never phone numbers, addresses or bank accounts from the paper.

CREATE TABLE purchase_orders (
    order_id UUID NOT NULL PRIMARY KEY,
    supplier_name TEXT NOT NULL CHECK (btrim(supplier_name) <> '' AND char_length(supplier_name) <= 128),
    order_date DATE NULL,
    document_number TEXT NULL
        CHECK (document_number IS NULL OR (btrim(document_number) <> '' AND char_length(document_number) <= 64)),
    dp_requested NUMERIC(20,0) NULL CHECK (dp_requested IS NULL OR dp_requested > 0),
    recorded_at TIMESTAMPTZ NOT NULL,
    source_reference TEXT NOT NULL CHECK (btrim(source_reference) <> '' AND char_length(source_reference) <= 128),
    created_by_actor_reference TEXT NOT NULL
        CHECK (btrim(created_by_actor_reference) <> '' AND char_length(created_by_actor_reference) <= 128)
);
CREATE INDEX purchase_orders_supplier ON purchase_orders (lower(btrim(supplier_name)), order_date);

CREATE TABLE purchase_order_lines (
    order_id UUID NOT NULL REFERENCES purchase_orders (order_id),
    line_number INTEGER NOT NULL CHECK (line_number BETWEEN 1 AND 20),
    category TEXT NOT NULL CHECK (category IN ('EF', 'SF')),
    width_mm INTEGER NOT NULL CHECK (width_mm BETWEEN 10 AND 99999),
    length_mm INTEGER NOT NULL CHECK (length_mm BETWEEN 10 AND 99999),
    grammage TEXT NOT NULL CHECK (grammage ~ '^[A-Z]{1,3}[0-9]{2,3}(/[A-Z]{1,3}[0-9]{2,3}){1,4}$'),
    material_name TEXT NOT NULL CHECK (btrim(material_name) <> '' AND char_length(material_name) <= 80),
    quantity NUMERIC(20,0) NOT NULL CHECK (quantity > 0),
    unit_price NUMERIC(20,0) NULL CHECK (unit_price IS NULL OR unit_price > 0),
    PRIMARY KEY (order_id, line_number)
);
CREATE INDEX purchase_order_lines_material ON purchase_order_lines (category, grammage);

CREATE TABLE purchase_order_confirmations (
    token TEXT PRIMARY KEY CHECK (token ~ '^[0-9a-f]{48}$'),
    owner_id BIGINT NOT NULL CHECK (owner_id > 0),
    chat_id BIGINT NOT NULL CHECK (chat_id = owner_id),
    message_id BIGINT NOT NULL CHECK (message_id > 0),
    snapshot JSONB NOT NULL CHECK (jsonb_typeof(snapshot) = 'object'),
    created_at TIMESTAMPTZ NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL CHECK (expires_at = created_at + INTERVAL '10 minutes'),
    state TEXT NOT NULL CHECK (state IN ('pending', 'superseded', 'consumed')),
    order_id UUID UNIQUE REFERENCES purchase_orders (order_id),
    UNIQUE (owner_id, chat_id, message_id),
    CHECK ((state = 'consumed') = (order_id IS NOT NULL))
);
COMMENT ON COLUMN purchase_order_confirmations.owner_id IS
    'Telegram user ID of the person who made the draft (Owner or Admin)';
CREATE UNIQUE INDEX purchase_order_one_pending
    ON purchase_order_confirmations (owner_id, chat_id) WHERE state = 'pending';

REVOKE ALL ON purchase_orders, purchase_order_lines, purchase_order_confirmations FROM PUBLIC;
