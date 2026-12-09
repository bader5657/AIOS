#!/usr/bin/env python3
"""Close old POs whose goods have all arrived (rencana No 8, before 8d).

docs/business/laporan_pembelian.md, "PO lama sudah diterima". Owner
2026-12-09: every old PO (the Excel workbook imported in 8c, July 2025 to
October 2026) has been received in full. Each live PO dated on or before
--until gets a row in purchase_order_closures (migration 0020), so 8d never
matches a new surat jalan to it and never shows it as sisa pesanan. The PO
itself is not changed: it still counts for prices, history and reports.

Usage, on the server as aiosadmin:
  python3 -I close_old_purchase_orders.py --until 2026-10-31
      dry run: lists what would be closed, changes nothing;
  ... --apply
      closes them in one transaction. Running it again adds nothing.

Cancelled POs (koreksi po) and POs without a date are left alone. Writes
through `docker exec aios-postgres psql` as the schema owner, like a
migration. Standard library only.
"""
import argparse
from datetime import date
import json
import subprocess
import sys

REASON = "received_before_tracking"
ACTOR = "owner-confirmed-old-po"
IMPORTED = "excel-import:"


def state_sql(until):
    """JSON: live POs up to the date (open or already closed), and how many newer or undated ones stay open."""
    return f"""
WITH live AS (
  SELECT o.order_id, o.order_date, o.supplier_name, o.source_reference,
         EXISTS (SELECT 1 FROM purchase_order_closures c WHERE c.order_id = o.order_id) AS closed
  FROM purchase_orders o
  WHERE NOT EXISTS (SELECT 1 FROM purchase_order_cancellations x WHERE x.order_id = o.order_id))
SELECT json_build_object(
  'old', COALESCE((SELECT json_agg(json_build_object(
                     'id', order_id, 'date', order_date, 'supplier', supplier_name,
                     'source', source_reference, 'closed', closed) ORDER BY order_date, source_reference)
                   FROM live WHERE order_date <= DATE '{until.isoformat()}'), '[]'::json),
  'newer', COALESCE((SELECT json_agg(order_date ORDER BY order_date) FROM live
                     WHERE order_date > DATE '{until.isoformat()}' AND NOT closed), '[]'::json),
  'undated', (SELECT count(*) FROM live WHERE order_date IS NULL AND NOT closed))
"""


def close_sql(orders):
    """Adds one closure per PO; a PO cancelled or closed meanwhile is skipped."""
    ids = ", ".join(f"'{order['id']}'::uuid" for order in orders)
    return f"""
INSERT INTO purchase_order_closures (order_id, reason, closed_at, closed_by_actor_reference)
SELECT o.order_id, '{REASON}', now(), '{ACTOR}'
FROM purchase_orders o
WHERE o.order_id IN ({ids})
  AND NOT EXISTS (SELECT 1 FROM purchase_order_cancellations x WHERE x.order_id = o.order_id)
ON CONFLICT (order_id) DO NOTHING;"""


def _day(value):
    return date.fromisoformat(value).strftime("%d-%m-%Y")


def summary(state, until, applied):
    to_close = [o for o in state["old"] if not o["closed"]]
    done = len(state["old"]) - len(to_close)
    imported = [o for o in to_close if o["source"].startswith(IMPORTED)]
    other = [o for o in to_close if not o["source"].startswith(IMPORTED)]
    out = [("TUTUP OK" if applied else "UJI COBA (belum disimpan)"),
           f"Sampai tanggal    : {until.strftime('%d-%m-%Y')}",
           f"Ditandai diterima : {len(to_close)} PO ({len(imported)} dari Excel, {len(other)} dari bot)"]
    if to_close:
        out.append(f"Rentang tanggal   : {_day(to_close[0]['date'])} s/d {_day(to_close[-1]['date'])}")
    if other:
        out.append("PO dari bot       : " + ", ".join(f"{_day(o['date'])} {o['supplier']}" for o in other))
    out.append(f"Sudah ditandai    : {done} (dilewati)")
    newer = state["newer"]
    out.append(f"Tetap terbuka     : {len(newer)} PO sesudah tanggal itu"
               + (" (" + ", ".join(_day(day) for day in newer) + ")" if newer else ""))
    if state["undated"]:
        out.append(f"Tanpa tanggal     : {state['undated']} PO, tetap terbuka (cek dengan koreksi po)")
    return "\n".join(out)


def psql(sql, runner=subprocess.run):
    done = runner(
        ["docker", "exec", "-i", "aios-postgres", "sh", "-c",
         'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -qAt -v ON_ERROR_STOP=1 --single-transaction'],
        input=sql, capture_output=True, text=True, timeout=300)
    if done.returncode != 0:
        raise RuntimeError("database: " + (done.stderr.strip().splitlines() or ["error"])[-1])
    return done.stdout.strip()


def main(argv=None, database=psql):
    parser = argparse.ArgumentParser(description="Close old POs whose goods have all arrived.")
    parser.add_argument("--until", required=True, help="last PO date to close, YYYY-MM-DD")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    try:
        until = date.fromisoformat(args.until)
    except ValueError:
        print("TUTUP ERROR: --until harus YYYY-MM-DD, mis. 2026-10-31", file=sys.stderr)
        return 2
    if until >= date.today():
        print("TUTUP ERROR: --until harus tanggal yang sudah lewat", file=sys.stderr)
        return 2
    try:
        state = json.loads(database(state_sql(until)))
        to_close = [o for o in state["old"] if not o["closed"]]
        if args.apply and to_close:
            database(close_sql(to_close))
    except (ValueError, KeyError, RuntimeError) as error:
        print(f"TUTUP ERROR: {error}", file=sys.stderr)
        return 1
    print(summary(state, until, args.apply))
    return 0


if __name__ == "__main__":
    sys.exit(main())
