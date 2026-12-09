-- Surat jalan dicocokkan dengan PO (rencana No 8, langkah 8d,
-- docs/business/laporan_pembelian.md). Requires 0016 and 0020. Apply with
-- a schema-admin role only.
--
-- Owner decisions 2026-12-09: when a surat jalan is saved, each sheet on it
-- is matched to the oldest open PO line of the same supplier with the same
-- category, size (either way round) and grammage. A cancelled or closed PO
-- is never matched. A sheet without a PO is still saved, with a warning.
-- Production is never exact: more than ordered is Lengkap ("lebih X
-- lembar"); up to 200 sheets short is Lengkap ("kurang X lembar"); more
-- short is Sebagian. A cancelled surat jalan no longer counts for its PO.
-- One row per delivery-note line that was matched; rows are only added.

CREATE TABLE purchase_order_receipts (
    receipt_item_id UUID NOT NULL PRIMARY KEY REFERENCES material_receipt_items (receipt_item_id),
    order_id UUID NOT NULL,
    line_number INTEGER NOT NULL,
    matched_at TIMESTAMPTZ NOT NULL,
    FOREIGN KEY (order_id, line_number) REFERENCES purchase_order_lines (order_id, line_number)
);
CREATE INDEX purchase_order_receipts_line ON purchase_order_receipts (order_id, line_number);

REVOKE ALL ON purchase_order_receipts FROM PUBLIC;
