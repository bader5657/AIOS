-- Memori pilihan Owner (rencana M2, docs/business/memori_pilihan.md).
-- Requires 0009. Apply with a schema-admin role only.
--
-- Owner decisions 2026-12-16: the bot remembers a choice only after the
-- Owner presses Ya. A memory is a word as read from a photo and the meaning
-- the Owner chose, e.g. "Batlle EF" read as "Battle EF". Kinds: ejaan
-- (spelling), supplier, pelanggan (customer), bahan (material). Money
-- amounts, account numbers, addresses and phone numbers are never part of a
-- memory: a run of five or more digits (also written 1.000.000 or
-- 0812-3456) is refused here as well as in the bot. Only the Owner adds and
-- removes (`lupa <kata>`); Admins only see the list (`ingatan`). Keuangan
-- uses this same table for sender and recipient names (kind pelanggan or
-- supplier); there is no second table. Everything stays on this server.

CREATE TABLE choice_memories (
    memory_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    -- As read, e.g. "Batlle EF"; read_key is the same text with spaces
    -- collapsed and case folded, the bot's lookup key.
    read_text TEXT NOT NULL CHECK (btrim(read_text) <> '' AND char_length(read_text) <= 60),
    read_key TEXT NOT NULL CHECK (btrim(read_key) <> '' AND char_length(read_key) <= 60),
    chosen_text TEXT NOT NULL CHECK (btrim(chosen_text) <> '' AND char_length(chosen_text) <= 60),
    kind TEXT NOT NULL CHECK (kind IN ('ejaan', 'supplier', 'pelanggan', 'bahan')),
    created_at TIMESTAMPTZ NOT NULL,
    created_by_actor_reference TEXT NOT NULL
        CHECK (btrim(created_by_actor_reference) <> '' AND char_length(created_by_actor_reference) <= 128),
    use_count INTEGER NOT NULL DEFAULT 0 CHECK (use_count >= 0),
    last_used_at TIMESTAMPTZ,
    CONSTRAINT choice_memories_no_numbers CHECK (
        read_text !~ '[0-9]([.,[:space:]-]?[0-9]){4}'
        AND chosen_text !~ '[0-9]([.,[:space:]-]?[0-9]){4}'),
    CONSTRAINT choice_memories_one_line CHECK (
        read_text !~ '[[:cntrl:]]' AND chosen_text !~ '[[:cntrl:]]')
);
-- One meaning per word and kind; a new choice replaces the old one.
CREATE UNIQUE INDEX choice_memories_key ON choice_memories (kind, read_key);
REVOKE ALL ON choice_memories FROM PUBLIC;
