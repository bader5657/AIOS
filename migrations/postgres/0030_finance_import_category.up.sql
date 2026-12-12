-- Keuangan: ubah kategori catatan hasil impor (docs/business/keuangan.md, Owner 2026-12-12: pilihan B).
-- Requires 0028 and 0029. Apply with a schema-admin role only.
--
-- Owner decision 2026-12-12: the category of an imported bank entry can be changed in place, without
-- cancelling it. Nothing else about an entry changes: amount, date, wallet, kind, note and import stay.
-- Who changed the category and when is kept on the entry. Manual entries are not changed this way
-- (cancel and add again). The rule is enforced here, in the database, not only in the bot.

ALTER TABLE finance_entries
    ADD COLUMN category_changed_at TIMESTAMPTZ,
    ADD COLUMN category_changed_by_actor_reference TEXT
        CHECK (category_changed_by_actor_reference IS NULL
               OR (btrim(category_changed_by_actor_reference) <> ''
                   AND char_length(category_changed_by_actor_reference) <= 128)),
    ADD CONSTRAINT finance_entries_category_changed
        CHECK ((category_changed_at IS NULL) = (category_changed_by_actor_reference IS NULL));

CREATE FUNCTION finance_entries_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    -- Everything except the cancel fields and the category fields must stay as it was.
    IF to_jsonb(NEW) - ARRAY['cancelled_at', 'cancelled_by_actor_reference', 'category_id',
                             'category_changed_at', 'category_changed_by_actor_reference']
       IS DISTINCT FROM
       to_jsonb(OLD) - ARRAY['cancelled_at', 'cancelled_by_actor_reference', 'category_id',
                             'category_changed_at', 'category_changed_by_actor_reference'] THEN
        RAISE EXCEPTION 'catatan keuangan hanya boleh dibatalkan atau diubah kategorinya';
    END IF;
    IF NEW.category_id IS DISTINCT FROM OLD.category_id THEN
        IF OLD.source <> 'import' OR OLD.cancelled_at IS NOT NULL OR NEW.cancelled_at IS NOT NULL
           OR NEW.category_changed_at IS NULL
           OR NEW.category_changed_at IS NOT DISTINCT FROM OLD.category_changed_at
           OR NEW.category_changed_by_actor_reference IS NULL THEN
            RAISE EXCEPTION 'hanya catatan impor yang live yang bisa diubah kategorinya';
        END IF;
        IF NOT EXISTS (SELECT 1 FROM finance_categories c
                       WHERE c.category_id = NEW.category_id AND c.side = 'usaha') THEN
            RAISE EXCEPTION 'kategori catatan impor harus kategori usaha';
        END IF;
    ELSIF NEW.category_changed_at IS DISTINCT FROM OLD.category_changed_at THEN
        RAISE EXCEPTION 'waktu ubah kategori hanya diisi bersama kategori baru';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER finance_entries_guard BEFORE UPDATE ON finance_entries
    FOR EACH ROW EXECUTE FUNCTION finance_entries_guard();

GRANT UPDATE (category_id, category_changed_at, category_changed_by_actor_reference)
    ON finance_entries TO aios_goods_receipt_runtime;
