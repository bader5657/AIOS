-- Hapus dan ubah catatan produksi / beli jadi (rencana M1b, Owner 2026-12-17,
-- docs/business/menu_tombol.md). Requires 0026. Apply with a schema-admin role only.
--
-- Movements stay add-only: a wrong PRODUCTION or PURCHASE movement is never
-- rewritten or deleted. A CANCEL movement takes its quantity back and names
-- it; a movement is cancelled at most once. Ubah is a cancel followed by the
-- right record, typed again with the usual form.

ALTER TABLE product_stock_movements
    ADD COLUMN cancels_movement_id UUID REFERENCES product_stock_movements (movement_id),
    DROP CONSTRAINT product_stock_movements_kind_check,
    DROP CONSTRAINT product_stock_movements_sign_check,
    ADD CONSTRAINT product_stock_movements_kind_check
        CHECK (kind IN ('PRODUCTION', 'PURCHASE', 'COUNT', 'SALE', 'CANCEL')),
    ADD CONSTRAINT product_stock_movements_sign_check CHECK (
        CASE kind WHEN 'COUNT' THEN TRUE WHEN 'SALE' THEN quantity_delta < 0 WHEN 'CANCEL' THEN quantity_delta < 0
                  ELSE quantity_delta > 0 END),
    ADD CONSTRAINT product_stock_movements_cancel_check CHECK ((kind = 'CANCEL') = (cancels_movement_id IS NOT NULL)),
    ADD CONSTRAINT product_stock_movements_one_cancel UNIQUE (cancels_movement_id);
