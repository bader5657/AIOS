-- Pembuat Konten KT1 (docs/business/pembuat_konten.md). Requires 0022 (products).
-- Apply with a schema-admin role only; grants: scripts/admin/content_drafts_runtime_role.sql.
--
-- Owner 2026-12-20: "Kt 1 -3 setuju". The AI writes drafts to post on Instagram, Facebook, TikTok or YouTube;
-- they are kept so they can be found again. Never a price ("selalu tanpa harga"). Add-only: a draft is never
-- rewritten; only the moment it was used is filled in (KT3).

CREATE TABLE content_drafts (
    draft_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    number INTEGER GENERATED ALWAYS AS IDENTITY UNIQUE,
    product_id UUID REFERENCES products (product_id),
    product_name TEXT NOT NULL CHECK (btrim(product_name) <> '' AND char_length(product_name) <= 80),
    channel TEXT NOT NULL CHECK (channel IN ('instagram', 'facebook', 'tiktok', 'youtube')),
    style TEXT NOT NULL CHECK (style IN ('santai', 'resmi')),
    note TEXT CHECK (note IS NULL OR (btrim(note) <> '' AND char_length(note) <= 300)),
    draft TEXT NOT NULL CHECK (btrim(draft) <> '' AND char_length(draft) <= 8000),
    written_by TEXT NOT NULL CHECK (written_by IN ('claude', 'lokal')),
    created_at TIMESTAMPTZ NOT NULL,
    created_by_actor_reference TEXT NOT NULL
        CHECK (btrim(created_by_actor_reference) <> '' AND char_length(created_by_actor_reference) <= 128),
    used_at TIMESTAMPTZ,
    used_by_actor_reference TEXT
        CHECK (used_by_actor_reference IS NULL OR (btrim(used_by_actor_reference) <> ''
               AND char_length(used_by_actor_reference) <= 128)),
    CHECK ((used_at IS NULL) = (used_by_actor_reference IS NULL))
);

CREATE INDEX content_drafts_created ON content_drafts (created_at DESC);

REVOKE ALL ON content_drafts FROM PUBLIC;
