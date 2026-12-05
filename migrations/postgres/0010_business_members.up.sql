-- Business members: Admin and Karyawan registered by the Owner over Telegram
-- (docs/business/sistem_peran.md, Owner decisions 2026-12-05).
-- Requires 0007 (business_owner), which this migration does not change: the
-- Owner stays the single administrator-enrolled row there.
-- Apply with a schema-admin role only.

CREATE TABLE business_members (
    telegram_user_id BIGINT PRIMARY KEY CHECK (telegram_user_id > 0),
    display_name TEXT NOT NULL CHECK (length(display_name) BETWEEN 1 AND 80),
    role TEXT NULL CHECK (role IN ('admin', 'karyawan')),
    status TEXT NOT NULL CHECK (status IN ('pending', 'active', 'rejected', 'revoked')),
    requested_at TIMESTAMPTZ NOT NULL,
    decided_at TIMESTAMPTZ NULL,
    -- Counts this person's requests; buttons carry it, so a button from an
    -- earlier request never decides a later one.
    request_no INTEGER NOT NULL DEFAULT 1 CHECK (request_no > 0),
    CHECK ((status = 'pending') = (decided_at IS NULL)),
    CHECK ((status IN ('active', 'revoked')) = (role IS NOT NULL))
);
CREATE INDEX business_members_pending ON business_members (requested_at)
    WHERE status = 'pending';

-- Who asked, and who allowed, refused or revoked, and when. Append-only.
CREATE TABLE business_member_events (
    event_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    telegram_user_id BIGINT NOT NULL REFERENCES business_members(telegram_user_id),
    action TEXT NOT NULL CHECK (action IN ('request', 'approve', 'reject', 'revoke')),
    role TEXT NULL CHECK (role IN ('admin', 'karyawan')),
    actor_id BIGINT NOT NULL CHECK (actor_id > 0),
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CHECK ((action IN ('approve', 'revoke')) = (role IS NOT NULL))
);
CREATE FUNCTION reject_business_member_event_mutation() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'business member events are append-only';
END;
$$;
CREATE TRIGGER business_member_events_immutable
BEFORE UPDATE OR DELETE OR TRUNCATE ON business_member_events
FOR EACH STATEMENT EXECUTE FUNCTION reject_business_member_event_mutation();

REVOKE ALL ON business_members, business_member_events FROM PUBLIC;
