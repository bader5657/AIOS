-- Memori pilihan (migration 0031) for the goods-receipt runtime role.
-- A memory is added (after the Owner presses Ya), counted when used, and
-- removed with `lupa <kata>`; it is never rewritten in place (a new choice
-- for the same word removes the old one and adds the new one). Only the use
-- count and the last-used time change. The bot refuses to run if the role
-- has more than this (TRUNCATE, or UPDATE of any other column).
GRANT SELECT, INSERT, DELETE ON choice_memories TO aios_goods_receipt_runtime;
GRANT UPDATE (use_count, last_used_at) ON choice_memories TO aios_goods_receipt_runtime;
