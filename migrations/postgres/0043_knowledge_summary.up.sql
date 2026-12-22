-- Ringkasan Pengetahuan (DK4, docs/business/baca_dokumen.md).
-- Apply with a schema-admin role only; grants: scripts/admin/knowledge_runtime_role.sql.
--
-- Owner 2026-12-22 ("Untuk ct4 sampe i3-b saya ok"): the local AI on this server writes a summary of a whole
-- kept document once (after it is saved, or on `ringkas P-n`); the summary is kept with the document, so asking
-- again answers at once. The document's own text is never changed.

ALTER TABLE knowledge_documents
    ADD COLUMN summary TEXT CHECK (summary IS NULL OR (btrim(summary) <> '' AND char_length(summary) <= 3000)),
    ADD COLUMN summarized_at TIMESTAMPTZ,
    ADD CHECK ((summary IS NULL) = (summarized_at IS NULL));
