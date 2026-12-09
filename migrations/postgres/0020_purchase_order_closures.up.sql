-- PO lama sudah diterima (rencana No 8, before 8d,
-- docs/business/laporan_pembelian.md). Requires 0019. Apply with a
-- schema-admin role only.
--
-- Owner 2026-12-09: the goods of every old PO (the Excel workbook imported
-- in 8c, July 2025 to October 2026) have all arrived. Those POs are closed
-- here so that 8d never matches a new surat jalan to them (8d takes the
-- oldest open PO first) and never shows them as sisa pesanan. A closed PO
-- still counts for prices, history and reports; it is never rewritten.
-- Closures are added by scripts/admin/close_old_purchase_orders.py.

CREATE TABLE purchase_order_closures (
    order_id UUID NOT NULL PRIMARY KEY REFERENCES purchase_orders (order_id),
    reason TEXT NOT NULL CHECK (reason IN ('received_before_tracking')),
    closed_at TIMESTAMPTZ NOT NULL,
    closed_by_actor_reference TEXT NOT NULL
        CHECK (btrim(closed_by_actor_reference) <> '' AND char_length(closed_by_actor_reference) <= 128)
);

REVOKE ALL ON purchase_order_closures FROM PUBLIC;
