-- Saran bulanan (rencana K5b, docs/business/keuangan.md "K5"). Requires 0028 (keuangan).
-- Apply with a schema-admin role only; grants: scripts/admin/advice_reports_runtime_role.sql.
--
-- Owner 2026-12-20: "sekalian buat juga melaporkan saran setiap bulan, ingat hanya saran". Once a month the
-- bot writes the advice for the month just ended (numbers computed by AIOS code, advice by the local AI)
-- and sends it to the Owner. It is kept so the web shows it again and it is made only once per month.
-- Add-only: a report is never rewritten; only the moment it was sent is filled in.

CREATE TABLE advice_reports (
    month DATE PRIMARY KEY CHECK (EXTRACT(DAY FROM month) = 1),
    report TEXT NOT NULL CHECK (btrim(report) <> '' AND char_length(report) <= 8000),
    -- FALSE: the local AI could not answer, so the report holds the numbers only.
    with_ai BOOLEAN NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    created_by_actor_reference TEXT NOT NULL
        CHECK (btrim(created_by_actor_reference) <> '' AND char_length(created_by_actor_reference) <= 128),
    sent_at TIMESTAMPTZ
);

REVOKE ALL ON advice_reports FROM PUBLIC;
