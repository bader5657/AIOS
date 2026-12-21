-- Digital Asset Generator AS1 and AS3 (docs/business/aset_digital.md). Requires 0022 (products), 0039.
-- Apply with a schema-admin role only; grants: scripts/admin/product_images_runtime_role.sql.
--
-- A product photo made ready to post, in two sizes at once (square; tall for Story, Reels, TikTok, YouTube
-- Shorts). The files are on disk (/opt/aios/data/documents/images); this table keeps who made them, from
-- which original photo, and where they are. Add-only: a row is never rewritten or removed.

CREATE TABLE product_images (
    image_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    number INTEGER GENERATED ALWAYS AS IDENTITY UNIQUE,
    product_id UUID REFERENCES products (product_id),
    product_name TEXT NOT NULL CHECK (btrim(product_name) <> '' AND char_length(product_name) <= 80),
    style TEXT NOT NULL CHECK (style IN ('polos', 'bingkai', 'label')),
    words TEXT CHECK (words IS NULL OR (btrim(words) <> '' AND char_length(words) <= 300)),
    original_path TEXT NOT NULL CHECK (original_path LIKE '/opt/aios/data/documents/%'
                                       AND char_length(original_path) <= 300),
    square_path TEXT NOT NULL CHECK (square_path LIKE '/opt/aios/data/documents/%'
                                     AND char_length(square_path) <= 300),
    tall_path TEXT NOT NULL CHECK (tall_path LIKE '/opt/aios/data/documents/%' AND char_length(tall_path) <= 300),
    draft_number INTEGER REFERENCES content_drafts (number),
    created_at TIMESTAMPTZ NOT NULL,
    created_by_actor_reference TEXT NOT NULL
        CHECK (btrim(created_by_actor_reference) <> '' AND char_length(created_by_actor_reference) <= 128)
);

CREATE INDEX product_images_product ON product_images (product_id, created_at DESC);

REVOKE ALL ON product_images FROM PUBLIC;
