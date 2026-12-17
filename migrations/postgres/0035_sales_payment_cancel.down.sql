-- Undo 0035: refused while a payment is cancelled (it would count as paid again). The bot refuses to
-- start while its role may still cancel payments without 0035, so that right goes too.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM sales_payments WHERE cancelled_at IS NOT NULL) THEN
        RAISE EXCEPTION 'ada pembayaran yang sudah dibatalkan; 0035 tidak bisa dilepas';
    END IF;
END
$$;
DROP TRIGGER sales_payments_cancel_once ON sales_payments;
DROP FUNCTION sales_payments_cancel_once();
ALTER TABLE sales_payments DROP CONSTRAINT sales_payments_cancelled;
ALTER TABLE sales_payments DROP COLUMN cancelled_by_actor_reference;
ALTER TABLE sales_payments DROP COLUMN cancelled_at;
