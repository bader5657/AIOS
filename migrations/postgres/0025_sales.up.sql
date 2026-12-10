-- Pesanan, nota penjualan dan pembayaran (rencana No 10b,
-- docs/business/penjualan.md). Requires 0006, 0024. Apply with a
-- schema-admin role only.
--
-- Owner decisions 2026-12-10: there are orders made first (made or sent
-- later) and direct sales. The Owner, Admins and Karyawan record orders;
-- everyone sees them; payments (DP, settling a tempo) are recorded by the
-- Owner and Admins, cash on a direct sale also by a Karyawan. A customer
-- must be in the customer list; the price comes from the product and may
-- be changed per order. Tempo: a limit of Rp20 juta per customer and at
-- most 1-2 months, both warned about, never refused. Finished-product
-- stock falls with a sales note (nota penjualan): picked up (ambil) or
-- delivered (kirim); an order may have more than one note. Stock that runs
-- short is warned about, so the product stock may go below zero until it
-- is counted again.

ALTER TABLE products DROP CONSTRAINT products_stock_qty_check;
ALTER TABLE product_stock_movements DROP CONSTRAINT product_stock_movements_balance_after_check;

CREATE TABLE sales_orders (
    order_id UUID NOT NULL PRIMARY KEY,
    order_number INTEGER GENERATED ALWAYS AS IDENTITY UNIQUE,
    customer_id TEXT NOT NULL REFERENCES customers (customer_id),
    order_date DATE NOT NULL,
    tempo_days SMALLINT NOT NULL CHECK (tempo_days BETWEEN 0 AND 365),
    direct BOOLEAN NOT NULL,
    note TEXT CHECK (note IS NULL OR (btrim(note) <> '' AND char_length(note) <= 200)),
    created_at TIMESTAMPTZ NOT NULL,
    created_by_actor_reference TEXT NOT NULL
        CHECK (btrim(created_by_actor_reference) <> '' AND char_length(created_by_actor_reference) <= 128),
    cancelled_at TIMESTAMPTZ,
    cancelled_by_actor_reference TEXT
        CHECK (cancelled_by_actor_reference IS NULL OR char_length(cancelled_by_actor_reference) <= 128),
    CHECK ((cancelled_at IS NULL) = (cancelled_by_actor_reference IS NULL)),
    CHECK (NOT direct OR tempo_days = 0)
);
CREATE INDEX sales_orders_customer ON sales_orders (customer_id);

CREATE TABLE sales_order_lines (
    order_id UUID NOT NULL REFERENCES sales_orders (order_id),
    line_number SMALLINT NOT NULL CHECK (line_number BETWEEN 1 AND 30),
    product_id UUID NOT NULL REFERENCES products (product_id),
    quantity INTEGER NOT NULL CHECK (quantity BETWEEN 1 AND 10000000),
    unit_price NUMERIC(14,0) NOT NULL CHECK (unit_price >= 0),
    PRIMARY KEY (order_id, line_number),
    UNIQUE (order_id, product_id)
);

-- Goods handed over: picked up or delivered. Each line takes from stock.
CREATE TABLE sales_notes (
    note_id UUID NOT NULL PRIMARY KEY,
    note_number INTEGER GENERATED ALWAYS AS IDENTITY UNIQUE,
    order_id UUID NOT NULL REFERENCES sales_orders (order_id),
    mode TEXT NOT NULL CHECK (mode IN ('ambil', 'kirim')),
    created_at TIMESTAMPTZ NOT NULL,
    created_by_actor_reference TEXT NOT NULL
        CHECK (btrim(created_by_actor_reference) <> '' AND char_length(created_by_actor_reference) <= 128)
);
CREATE INDEX sales_notes_order ON sales_notes (order_id);

CREATE TABLE sales_note_lines (
    note_id UUID NOT NULL REFERENCES sales_notes (note_id),
    product_id UUID NOT NULL REFERENCES products (product_id),
    quantity INTEGER NOT NULL CHECK (quantity BETWEEN 1 AND 10000000),
    PRIMARY KEY (note_id, product_id)
);

CREATE TABLE sales_payments (
    payment_id UUID NOT NULL PRIMARY KEY,
    order_id UUID NOT NULL REFERENCES sales_orders (order_id),
    amount NUMERIC(14,0) NOT NULL CHECK (amount > 0),
    method TEXT NOT NULL CHECK (method IN ('tunai', 'transfer')),
    paid_on DATE NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    created_by_actor_reference TEXT NOT NULL
        CHECK (btrim(created_by_actor_reference) <> '' AND char_length(created_by_actor_reference) <= 128)
);
CREATE INDEX sales_payments_order ON sales_payments (order_id);

-- A sale takes stock through its note.
ALTER TABLE product_stock_movements
    ADD COLUMN sales_note_id UUID REFERENCES sales_notes (note_id),
    DROP CONSTRAINT product_stock_movements_kind_check,
    DROP CONSTRAINT product_stock_movements_check,
    ADD CONSTRAINT product_stock_movements_kind_check
        CHECK (kind IN ('PRODUCTION', 'PURCHASE', 'COUNT', 'SALE')),
    ADD CONSTRAINT product_stock_movements_sign_check CHECK (
        CASE kind WHEN 'COUNT' THEN TRUE WHEN 'SALE' THEN quantity_delta < 0 ELSE quantity_delta > 0 END),
    ADD CONSTRAINT product_stock_movements_sale_check CHECK ((kind = 'SALE') = (sales_note_id IS NOT NULL)),
    ADD CONSTRAINT product_stock_movements_one_sale UNIQUE (sales_note_id, product_id);

REVOKE ALL ON sales_orders, sales_order_lines, sales_notes, sales_note_lines, sales_payments FROM PUBLIC;
