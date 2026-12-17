-- Hapus pembayaran lewat menu (rencana M1b, docs/business/menu_tombol.md). Requires 0025.
-- Apply with a schema-admin role only; grants: scripts/admin/sales_payment_cancel_runtime_role.sql.
--
-- Owner 2026-12-17: "Semua menu beri input update delete". A payment recorded by mistake is cancelled,
-- never deleted: the row stays with who cancelled it and when. A cancelled payment no longer counts as
-- paid (piutang, laporan penjualan) nor goes into a wallet's balance. It is cancelled once only.

ALTER TABLE sales_payments
    ADD COLUMN cancelled_at TIMESTAMPTZ,
    ADD COLUMN cancelled_by_actor_reference TEXT
        CHECK (cancelled_by_actor_reference IS NULL
               OR (btrim(cancelled_by_actor_reference) <> '' AND char_length(cancelled_by_actor_reference) <= 128)),
    ADD CONSTRAINT sales_payments_cancelled CHECK ((cancelled_at IS NULL) = (cancelled_by_actor_reference IS NULL));

CREATE FUNCTION sales_payments_cancel_once() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.cancelled_at IS NOT NULL AND (NEW.cancelled_at IS DISTINCT FROM OLD.cancelled_at
            OR NEW.cancelled_by_actor_reference IS DISTINCT FROM OLD.cancelled_by_actor_reference) THEN
        RAISE EXCEPTION 'pembayaran yang sudah dibatalkan tidak bisa diubah lagi';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER sales_payments_cancel_once BEFORE UPDATE ON sales_payments
    FOR EACH ROW EXECUTE FUNCTION sales_payments_cancel_once();
