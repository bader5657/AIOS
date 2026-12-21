-- Pengetahuan (Masukan I4, docs/business/baca_dokumen.md).
-- Apply with a schema-admin role only; grants: scripts/admin/knowledge_runtime_role.sql.
--
-- Owner 2026-12-21: Word, Excel, PDF and text files (journals, reading, data) are kept as knowledge the AI can
-- answer from; only the local AI on this server reads them. A document is added once, its text cut into parts
-- for searching; it is never rewritten, only hidden (the Owner's own rule: data is not deleted).

CREATE TABLE knowledge_documents (
    document_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    number INTEGER GENERATED ALWAYS AS IDENTITY UNIQUE,
    title TEXT NOT NULL CHECK (btrim(title) <> '' AND char_length(title) <= 200),
    kind TEXT NOT NULL CHECK (kind IN ('word', 'excel', 'csv', 'pdf', 'teks')),
    file_name TEXT CHECK (file_name IS NULL OR (btrim(file_name) <> '' AND char_length(file_name) <= 120)),
    characters INTEGER NOT NULL CHECK (characters BETWEEN 1 AND 2000000),
    parts SMALLINT NOT NULL CHECK (parts BETWEEN 1 AND 2000),
    created_at TIMESTAMPTZ NOT NULL,
    created_by_actor_reference TEXT NOT NULL
        CHECK (btrim(created_by_actor_reference) <> '' AND char_length(created_by_actor_reference) <= 128),
    hidden_at TIMESTAMPTZ,
    hidden_by_actor_reference TEXT
        CHECK (hidden_by_actor_reference IS NULL OR (btrim(hidden_by_actor_reference) <> ''
               AND char_length(hidden_by_actor_reference) <= 128)),
    CHECK ((hidden_at IS NULL) = (hidden_by_actor_reference IS NULL))
);

CREATE TABLE knowledge_parts (
    document_number INTEGER NOT NULL REFERENCES knowledge_documents (number),
    position SMALLINT NOT NULL CHECK (position BETWEEN 1 AND 2000),
    body TEXT NOT NULL CHECK (btrim(body) <> '' AND char_length(body) <= 2000),
    words TSVECTOR GENERATED ALWAYS AS (to_tsvector('simple', body)) STORED,
    PRIMARY KEY (document_number, position)
);

CREATE INDEX knowledge_parts_words ON knowledge_parts USING GIN (words);

REVOKE ALL ON knowledge_documents FROM PUBLIC;
REVOKE ALL ON knowledge_parts FROM PUBLIC;
