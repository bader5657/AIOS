-- Creative Agent CR1 (docs/business/creative_agent.md). Requires 0022 (products).
-- Apply with a schema-admin role only; grants: scripts/admin/campaign_plans_runtime_role.sql.
--
-- Owner 2026-12-21: CR1–CR3 "Setuju dibuat". A campaign plan for a month or a week: per week, which product
-- (kardus + size, never its name in content), on which channel, with a theme, an opening line and a visual idea.
-- Add-only: a plan is never rewritten; only the moment an item was turned into content is filled in.

CREATE TABLE campaign_plans (
    plan_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    number INTEGER GENERATED ALWAYS AS IDENTITY UNIQUE,
    scope TEXT NOT NULL CHECK (scope IN ('bulan', 'minggu')),
    period_start DATE NOT NULL,
    period_end DATE NOT NULL CHECK (period_end >= period_start AND period_end - period_start <= 45),
    note TEXT CHECK (note IS NULL OR (btrim(note) <> '' AND char_length(note) <= 300)),
    summary TEXT CHECK (summary IS NULL OR (btrim(summary) <> '' AND char_length(summary) <= 800)),
    written_by TEXT NOT NULL CHECK (written_by IN ('claude', 'lokal')),
    created_at TIMESTAMPTZ NOT NULL,
    created_by_actor_reference TEXT NOT NULL
        CHECK (btrim(created_by_actor_reference) <> '' AND char_length(created_by_actor_reference) <= 128)
);

CREATE TABLE campaign_items (
    item_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    plan_number INTEGER NOT NULL REFERENCES campaign_plans (number),
    position SMALLINT NOT NULL CHECK (position BETWEEN 1 AND 20),
    week_start DATE NOT NULL,
    product_id UUID REFERENCES products (product_id),
    product_name TEXT NOT NULL CHECK (btrim(product_name) <> '' AND char_length(product_name) <= 80),
    channel TEXT NOT NULL CHECK (channel IN ('instagram', 'facebook', 'tiktok', 'youtube')),
    moment TEXT CHECK (moment IS NULL OR (btrim(moment) <> '' AND char_length(moment) <= 120)),
    theme TEXT NOT NULL CHECK (btrim(theme) <> '' AND char_length(theme) <= 200),
    hook TEXT CHECK (hook IS NULL OR (btrim(hook) <> '' AND char_length(hook) <= 200)),
    visual TEXT CHECK (visual IS NULL OR (btrim(visual) <> '' AND char_length(visual) <= 400)),
    done_at TIMESTAMPTZ,
    done_by_actor_reference TEXT
        CHECK (done_by_actor_reference IS NULL OR (btrim(done_by_actor_reference) <> ''
               AND char_length(done_by_actor_reference) <= 128)),
    CHECK ((done_at IS NULL) = (done_by_actor_reference IS NULL)),
    UNIQUE (plan_number, position)
);

CREATE INDEX campaign_items_week ON campaign_items (week_start);

REVOKE ALL ON campaign_plans FROM PUBLIC;
REVOKE ALL ON campaign_items FROM PUBLIC;
