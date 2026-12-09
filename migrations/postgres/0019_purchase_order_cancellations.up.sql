-- Koreksi PO: a saved PO is cancelled, then recorded again (rencana 8b,
-- docs/business/laporan_pembelian.md). Requires 0018. Apply with a
-- schema-admin role only.
--
-- Owner approved 2026-12-09, after a PO read with a wrong price was saved
-- next to the corrected one. The Owner and Admins cancel; the PO and its
-- lines are never rewritten, the cancellation is kept as its own row. A
-- cancelled PO no longer counts for prices, open orders or reports.

CREATE TABLE purchase_order_cancellations (
    order_id UUID NOT NULL PRIMARY KEY REFERENCES purchase_orders (order_id),
    cancelled_at TIMESTAMPTZ NOT NULL,
    cancelled_by_actor_reference TEXT NOT NULL
        CHECK (btrim(cancelled_by_actor_reference) <> '' AND char_length(cancelled_by_actor_reference) <= 128)
);

REVOKE ALL ON purchase_order_cancellations FROM PUBLIC;
