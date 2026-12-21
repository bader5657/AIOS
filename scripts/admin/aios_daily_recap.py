#!/usr/bin/env python3
"""AIOS daily recap: what was recorded yesterday, sent to the Owner on Telegram.

Rencana kerja D (docs/business/rekap_harian.md); Owner decision 2026-12-06:
every morning at 08:00 WIB, for the previous day (WIB):
- goods received (supplier, number, who, items) with what needs checking:
  the same delivery-note number recorded before (from any supplier), a price
  more than 20% from the material's last price, a quantity over 3x the
  largest before;
- delivery notes cancelled;
- sisa bahan reports, with usage and "selisih lebih";
- new customers;
- with AIOS_STOCK_MINIMUMS_ENABLED=1 and goods receipt on (rencana F1, docs/business/stok_menipis.md):
  materials whose stock is now at or below their minimum;
- with AIOS_PRODUCTS_ENABLED=1 (penjualan, migrations 0025 and 0026; rencana No 10c,
  docs/business/laporan_penjualan.md): orders and payments recorded, and bills past due or due
  within DUE_SOON days, with what is still owed.
- on Mondays (Chief of Staff CS2, docs/business/peta_aios.md): how far AIOS is towards the Owner's 90%,
  from the map the web page 🗺️ Peta AIOS reads; with penjualan on, also up to five content ideas for the
  week (Pembuat Konten KT2, docs/business/pembuat_konten.md; needs migration 0039).

Run as root by aios-recap.timer with runtime.env as the environment. Reads
the database read-only through `docker exec aios-postgres psql`, like the
health check. Standard library only. Prints no secrets and no IDs.
"""
from datetime import date, datetime, timedelta
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import urllib.parse
import urllib.request
from uuid import UUID
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.app import chief_of_staff, content_ideas  # noqa: E402  (standard library only, like this script)

ZONE = ZoneInfo("Asia/Jakarta")
PRICE_CHANGE = Decimal("0.20")
QUANTITY_FACTOR = 3
MESSAGE_LIMIT = 3900  # Telegram allows 4096 characters
UNIT_LABELS = {"kg": "kg", "sheet": "lembar", "pcs": "pcs", "roll": "roll", "pack": "pack"}
ROLE_NAMES = {"admin": "Admin", "karyawan": "Karyawan"}
DUE_SOON = 3
BILLS_SHOWN = 15
DAYS = ("Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu")

# Same normalization as the 6a duplicate check: case and inner spaces ignored.
NORM = "lower(regexp_replace(btrim({}), '[[:space:]]+', ' ', 'g'))"
LIVE = "NOT EXISTS (SELECT 1 FROM receipt_cancellations x WHERE x.receipt_id = {}.receipt_id)"
WHEN = "to_char({} AT TIME ZONE 'Asia/Jakarta', '{}')"


LOW = """,
  'low', COALESCE((SELECT json_agg(json_build_object('name', m.name, 'unit', m.unit,
                                                     'stock', m.stock_qty, 'minimum', n.min_qty)
                                   ORDER BY lower(m.name), m.unit)
    FROM material_minimums n JOIN material_stock m ON m.material_id = n.material_id
    WHERE m.is_active AND m.stock_qty <= n.min_qty), '[]'::json)"""


FINANCE = """,
  'finance', (SELECT json_build_object(
      'in_count', COUNT(*) FILTER (WHERE e.kind = 'IN'),
      'in_total', COALESCE(SUM(e.amount) FILTER (WHERE e.kind = 'IN'), 0),
      'out_count', COUNT(*) FILTER (WHERE e.kind = 'OUT'),
      'out_total', COALESCE(SUM(e.amount) FILTER (WHERE e.kind = 'OUT'), 0))
    FROM finance_entries e JOIN finance_categories c USING (category_id)
    WHERE e.cancelled_at IS NULL AND e.kind IN ('IN', 'OUT') AND c.side = 'usaha'
      AND e.created_at >= {lo} AND e.created_at < {hi}),
  'uncategorized', (SELECT json_build_object('count', COUNT(*))
    FROM finance_entries e JOIN finance_categories c USING (category_id)
    WHERE e.cancelled_at IS NULL AND e.source = 'import' AND c.side = 'usaha' AND c.name = 'lain-lain')"""
SALES = """,
  'orders', COALESCE((SELECT json_agg(json_build_object('number', o.order_number, 'customer', c.name,
                                                        'city', c.city, 'direct', o.direct,
                                                        'by', o.created_by_actor_reference, 'total', t.total)
                                      ORDER BY o.created_at)
    FROM sales_orders o JOIN customers c USING (customer_id)
    CROSS JOIN LATERAL (SELECT COALESCE(sum(round(l.unit_quantity * l.unit_price)), 0) AS total
                        FROM sales_order_lines l WHERE l.order_id = o.order_id) t
    WHERE o.cancelled_at IS NULL AND o.created_at >= {lo} AND o.created_at < {hi}), '[]'::json),
  'payments', COALESCE((SELECT json_agg(json_build_object('number', o.order_number, 'customer', c.name,
                                                          'amount', p.amount, 'method', p.method,
                                                          'by', p.created_by_actor_reference)
                                        ORDER BY p.created_at)
    FROM sales_payments p JOIN sales_orders o USING (order_id) JOIN customers c USING (customer_id)
    WHERE p.created_at >= {lo} AND p.created_at < {hi}), '[]'::json),
  'bills', COALESCE((SELECT json_agg(json_build_object('number', b.order_number, 'customer', b.name,
                                                       'city', b.city, 'due', to_char(b.due, 'DD-MM-YYYY'),
                                                       'late', {today} - b.due, 'owed', b.total - b.paid)
                                     ORDER BY b.due, b.order_number)
    FROM (SELECT o.order_number, c.name, c.city, o.order_date + o.tempo_days AS due,
                 (SELECT COALESCE(sum(round(l.unit_quantity * l.unit_price)), 0) FROM sales_order_lines l
                  WHERE l.order_id = o.order_id) AS total,
                 (SELECT COALESCE(sum(p.amount), 0) FROM sales_payments p WHERE p.order_id = o.order_id) AS paid
          FROM sales_orders o JOIN customers c USING (customer_id)
          WHERE o.cancelled_at IS NULL) b
    WHERE b.total > b.paid AND b.due <= {today} + {soon}), '[]'::json)"""


def recap_sql(day, minimums=False, sales=False, finance=False):
    """One read-only query returning the day's recap as a JSON object.

    minimums: also read the stock at or below its minimum (needs migration 0017).
    sales: also read orders, payments and due bills (needs migrations 0025 and 0026).
    finance: also read yesterday's business entries and the imports still uncategorized (needs 0028, 0029).
    """
    if type(day) is not date:
        raise TypeError("day must be a date")
    lo = f"((DATE '{day.isoformat()}')::timestamp AT TIME ZONE 'Asia/Jakarta')"
    hi = f"((DATE '{(day + timedelta(days=1)).isoformat()}')::timestamp AT TIME ZONE 'Asia/Jakarta')"
    earlier = "(pr.received_at, pr.receipt_id) < (r.received_at, r.receipt_id)"
    return f"""
SELECT json_build_object(
  'owner', (SELECT telegram_user_id FROM business_owner WHERE active),
  'members', COALESCE((SELECT json_agg(json_build_object('id', telegram_user_id, 'name', display_name,
                                                         'role', role))
                       FROM business_members WHERE role IS NOT NULL), '[]'::json),
  'receipts', COALESCE((SELECT json_agg(json_build_object(
      'supplier', r.supplier_name, 'number', r.document_number,
      'at', {WHEN.format('r.received_at', 'HH24:MI')}, 'by', r.created_by_actor_reference,
      'cancelled', NOT {LIVE.format('r')},
      'items', (SELECT json_agg(json_build_object('name', i.canonical_display_name, 'qty', i.total_qty,
                                                  'unit', i.unit, 'price', i.unit_price)
                                ORDER BY i.line_number)
                FROM material_receipt_items i WHERE i.receipt_id = r.receipt_id),
      'duplicates', COALESCE((SELECT json_agg(json_build_object(
              'supplier', o.supplier_name, 'at', {WHEN.format('o.received_at', 'DD-MM-YYYY')})
              ORDER BY o.received_at)
          FROM material_receipts o
          WHERE o.status = 'POSTED' AND o.receipt_id <> r.receipt_id AND {LIVE.format('o')}
            AND {NORM.format('o.document_number')} = {NORM.format('r.document_number')}), '[]'::json),
      'prices', COALESCE((SELECT json_agg(json_build_object('name', i.canonical_display_name,
                                                            'price', i.unit_price, 'last', p.last)
                                          ORDER BY i.line_number)
          FROM material_receipt_items i
          CROSS JOIN LATERAL (
              SELECT pi.unit_price AS last
              FROM material_receipt_items pi JOIN material_receipts pr ON pr.receipt_id = pi.receipt_id
              WHERE pi.material_id = i.material_id AND pi.unit_price IS NOT NULL
                AND pr.status = 'POSTED' AND {LIVE.format('pr')} AND {earlier}
              ORDER BY pr.received_at DESC, pr.receipt_id DESC, pi.line_number DESC LIMIT 1) p
          WHERE i.receipt_id = r.receipt_id AND i.unit_price IS NOT NULL AND p.last > 0
            AND abs(i.unit_price - p.last) > {PRICE_CHANGE} * p.last), '[]'::json),
      'quantities', COALESCE((SELECT json_agg(json_build_object('name', q.name, 'unit', q.unit,
                                                                'qty', q.total, 'largest', h.largest)
                                              ORDER BY q.name)
          FROM (SELECT i.material_id, min(i.canonical_display_name) AS name, min(i.unit) AS unit,
                       sum(i.total_qty) AS total
                FROM material_receipt_items i WHERE i.receipt_id = r.receipt_id
                GROUP BY i.material_id) q
          CROSS JOIN LATERAL (
              SELECT max(s.total) AS largest FROM (
                  SELECT sum(pi.total_qty) AS total
                  FROM material_receipt_items pi JOIN material_receipts pr ON pr.receipt_id = pi.receipt_id
                  WHERE pi.material_id = q.material_id AND pr.status = 'POSTED'
                    AND {LIVE.format('pr')} AND {earlier}
                  GROUP BY pi.receipt_id) s) h
          WHERE h.largest IS NOT NULL AND q.total > {QUANTITY_FACTOR} * h.largest), '[]'::json)
    ) ORDER BY r.received_at, r.receipt_id)
    FROM material_receipts r
    WHERE r.status = 'POSTED' AND r.received_at >= {lo} AND r.received_at < {hi}), '[]'::json),
  'cancellations', COALESCE((SELECT json_agg(json_build_object(
      'supplier', r.supplier_name, 'number', r.document_number,
      'recorded', {WHEN.format('r.received_at', 'DD-MM-YYYY')},
      'at', {WHEN.format('c.cancelled_at', 'HH24:MI')}, 'by', c.cancelled_by_actor_reference)
      ORDER BY c.cancelled_at)
    FROM receipt_cancellations c JOIN material_receipts r ON r.receipt_id = c.receipt_id
    WHERE c.cancelled_at >= {lo} AND c.cancelled_at < {hi}), '[]'::json),
  'counts', COALESCE((SELECT json_agg(json_build_object(
      'at', {WHEN.format('s.counted_at', 'HH24:MI')}, 'by', s.created_by_actor_reference,
      'lines', (SELECT json_agg(json_build_object('name', m.name, 'unit', l.unit,
                                                  'system', l.system_qty, 'counted', l.counted_qty)
                                ORDER BY m.name)
                FROM stock_count_lines l JOIN material_stock m ON m.material_id = l.material_id
                WHERE l.count_id = s.count_id))
      ORDER BY s.counted_at)
    FROM stock_counts s WHERE s.counted_at >= {lo} AND s.counted_at < {hi}), '[]'::json),
  'customers', COALESCE((SELECT json_agg(json_build_object('name', c.name, 'city', c.city,
                                                           'by', a.owner_id)
                                         ORDER BY c.created_at)
    FROM customers c LEFT JOIN customer_registration_audit a ON a.customer_id = c.customer_id
    WHERE c.created_at >= {lo} AND c.created_at < {hi}), '[]'::json){LOW if minimums is True else ""}{
    SALES.format(lo=lo, hi=hi, today=f"DATE '{(day + timedelta(days=1)).isoformat()}'", soon=DUE_SOON)
    if sales is True else ""}{FINANCE.format(lo=lo, hi=hi) if finance is True else ""}
)"""


def ideas_sql(day):
    """Read-only: every active product with its stock, sold in the 30 days to `day`, and its drafts (KT2)."""
    if type(day) is not date:
        raise TypeError("day must be a date")
    week = f"((DATE '{(day - timedelta(days=6)).isoformat()}')::timestamp AT TIME ZONE 'Asia/Jakarta')"
    fortnight = f"((DATE '{(day - timedelta(days=13)).isoformat()}')::timestamp AT TIME ZONE 'Asia/Jakarta')"
    return f"""
SELECT COALESCE(json_agg(json_build_object(
    'name', p.name, 'stock', p.stock_qty, 'sold', s.sold, 'drafts', d.drafts,
    'drafted_week', COALESCE(d.last >= {week}, FALSE),
    'used_recently', COALESCE(d.used >= {fortnight}, FALSE)) ORDER BY lower(p.name)), '[]'::json)
FROM products p
CROSS JOIN LATERAL (
    SELECT COALESCE(sum(l.quantity), 0) AS sold
    FROM sales_order_lines l JOIN sales_orders o ON o.order_id = l.order_id
    WHERE l.product_id = p.product_id AND o.cancelled_at IS NULL
      AND o.order_date > DATE '{day.isoformat()}' - 30 AND o.order_date <= DATE '{day.isoformat()}') s
CROSS JOIN LATERAL (
    SELECT count(*) AS drafts, max(c.created_at) AS last, max(c.used_at) AS used FROM content_drafts c
    WHERE c.product_id = p.product_id) d
WHERE p.is_active"""


def campaign_sql(day):
    """Read-only: the items of the newest campaign plan for the week starting the day after `day` (CR3)."""
    if type(day) is not date:
        raise TypeError("day must be a date")
    monday = (day + timedelta(days=1)).isoformat()
    return f"""
SELECT COALESCE(json_agg(json_build_object(
    'plan_number', i.plan_number, 'position', i.position, 'product_name', i.product_name, 'channel', i.channel,
    'theme', i.theme, 'done', i.done_at IS NOT NULL) ORDER BY i.position), '[]'::json)
FROM campaign_items i
WHERE i.week_start = DATE '{monday}'
  AND i.plan_number = (SELECT max(plan_number) FROM campaign_items WHERE week_start = DATE '{monday}')"""


def fetch_campaign(day, runner=None):
    """CR3 text for the week, or None (no plan, not installed, or the database could not answer)."""
    code, out = (runner or run)(
        "docker", "exec", "-e", "PGOPTIONS=-c default_transaction_read_only=on", "aios-postgres",
        "sh", "-c", 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -qAt -v ON_ERROR_STOP=1 -c "$1"',
        "sh", "SELECT to_regclass('campaign_items') IS NOT NULL")
    if code != 0 or out.strip() != "t":
        return None
    code, out = (runner or run)(
        "docker", "exec", "-e", "PGOPTIONS=-c default_transaction_read_only=on", "aios-postgres",
        "sh", "-c", 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -qAt -v ON_ERROR_STOP=1 -c "$1"',
        "sh", campaign_sql(day))
    if code != 0 or not out:
        print("RECAP WARNING: campaign plan could not be read", file=sys.stderr)
        return None
    return content_ideas.campaign_text(parse(out))


def fetch_ideas(day, runner=None):
    """KT2 ideas text for the week, or None (no idea, or the database could not answer)."""
    code, out = (runner or run)(
        "docker", "exec", "-e", "PGOPTIONS=-c default_transaction_read_only=on", "aios-postgres",
        "sh", "-c", 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -qAt -v ON_ERROR_STOP=1 -c "$1"',
        "sh", ideas_sql(day))
    if code != 0 or not out:
        print("RECAP WARNING: content ideas could not be read", file=sys.stderr)
        return None
    return content_ideas.weekly_text(content_ideas.ideas(parse(out)))


def run(*command):
    """(exit code, trimmed stdout); never raises for a missing tool."""
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return 127, ""
    return done.returncode, done.stdout.strip()


def fetch(day, runner=run, minimums=False, sales=False, finance=False):
    """The day's recap data, or None when the database could not answer."""
    code, out = runner(
        "docker", "exec", "-e", "PGOPTIONS=-c default_transaction_read_only=on", "aios-postgres",
        "sh", "-c", 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -qAt -v ON_ERROR_STOP=1 -c "$1"',
        "sh", recap_sql(day, minimums, sales, finance))
    if code != 0 or not out:
        return None
    return parse(out)


def parse(text):
    return json.loads(text, parse_float=Decimal)


def operator_reference(telegram_user_id):
    """Same reference the bot stores (core.app.goods_receipt.operator_reference)."""
    digest = hashlib.sha256(b"aios-business-owner:" + str(telegram_user_id).encode()).digest()
    return "operator:" + str(UUID(bytes=digest[:16], version=4))


def people(data):
    """{operator reference or Telegram user ID: shown name}."""
    names = {}
    for member in data.get("members") or ():
        shown = f"{member['name']} ({ROLE_NAMES.get(member['role'], member['role'])})"
        names[member["id"]] = names[operator_reference(member["id"])] = shown
    owner = data.get("owner")
    if owner is not None:
        names[owner] = names[operator_reference(owner)] = "Owner"
    return names


def quantity_text(value, unit):
    number = format(Decimal(value).normalize(), "f")
    whole, _, fraction = number.partition(".")
    whole = f"{int(whole):,}".replace(",", ".")
    return whole + ("," + fraction if fraction else "") + " " + UNIT_LABELS.get(unit, unit)


def rupiah(value):
    return "Rp" + f"{int(Decimal(value)):,}".replace(",", ".")


def _receipt(index, receipt, names):
    """Lines for one goods receipt, and how many checks it raised."""
    who = names.get(receipt["by"], "tidak diketahui")
    head = f"{index}. {receipt['supplier']} · {receipt['number'] or 'tanpa no.'} · {receipt['at']} oleh {who}"
    if receipt["cancelled"]:
        head += " (sudah dibatalkan)"
    lines = [head]
    for item in receipt["items"] or ():
        text = f"   - {item['name']}: {quantity_text(item['qty'], item['unit'])}"
        if item["price"] is not None:
            text += f" × {rupiah(item['price'])}"
        lines.append(text)
    if receipt["cancelled"]:
        return lines, 0
    checks = []
    if receipt["number"] is not None and receipt["duplicates"]:
        earlier = ", ".join(f"{d['supplier']} ({d['at']})" for d in receipt["duplicates"][:3])
        checks.append(f"   ⚠️ No. {receipt['number']} juga tercatat dari {earlier}")
    for price in receipt["prices"]:
        change = (Decimal(price["price"]) - Decimal(price["last"])) / Decimal(price["last"]) * 100
        word = "naik" if change > 0 else "turun"
        checks.append(f"   ⚠️ {price['name']}: harga {rupiah(price['price'])}, sebelumnya "
                      f"{rupiah(price['last'])} ({word} {abs(change):.0f}%)")
    for quantity in receipt["quantities"]:
        checks.append(f"   ⚠️ {quantity['name']}: {quantity_text(quantity['qty'], quantity['unit'])}, "
                      f"paling banyak sebelumnya {quantity_text(quantity['largest'], quantity['unit'])}")
    return lines + checks, len(checks)


def _count(count, names):
    """Lines for one sisa bahan report, and how many surpluses it has."""
    who = names.get(count["by"], "tidak diketahui")
    lines, surplus = [f"- {count['at']} oleh {who}:"], 0
    for line in count["lines"] or ():
        system, counted, unit = Decimal(line["system"]), Decimal(line["counted"]), line["unit"]
        text = f"   {line['name']}: {quantity_text(system, unit)} → {quantity_text(counted, unit)}"
        if counted < system:
            text += f" (terpakai {quantity_text(system - counted, unit)})"
        elif counted > system:
            text += f" (⚠️ selisih lebih {quantity_text(counted - system, unit)}, mohon dicek)"
            surplus += 1
        else:
            text += " (tetap)"
        lines.append(text)
    return lines, surplus


def build(day, data):
    """The recap as Telegram messages (each within MESSAGE_LIMIT). Pure; no I/O."""
    names = people(data)
    title = f"🗓️ Rekap AIOS {DAYS[day.weekday()]} {day.strftime('%d-%m-%Y')}"
    receipts, cancellations = data["receipts"], data["cancellations"]
    counts, customers = data["counts"], data["customers"]
    low = data.get("low") or []
    orders, payments, bills = data.get("orders") or [], data.get("payments") or [], data.get("bills") or []
    body, checks = [], 0
    if receipts:
        body.append(f"\n📦 Barang masuk ({len(receipts)})")
        for index, receipt in enumerate(receipts, 1):
            lines, found = _receipt(index, receipt, names)
            body += lines
            checks += found
    if cancellations:
        body.append(f"\n🗑 Surat jalan dibatalkan ({len(cancellations)})")
        for c in cancellations:
            body.append(f"- {c['number'] or 'tanpa no.'} dari {c['supplier']} (dicatat {c['recorded']}), "
                        f"dibatalkan {c['at']} oleh {names.get(c['by'], 'tidak diketahui')}")
    if counts:
        body.append(f"\n📋 Sisa bahan ({len(counts)} laporan)")
        for count in counts:
            lines, found = _count(count, names)
            body += lines
            checks += found
    if customers:
        body.append(f"\n👤 Pelanggan baru ({len(customers)})")
        for c in customers:
            body.append(f"- {c['name']}, {c['city']} (oleh {names.get(c['by'], 'tidak diketahui')})")
    if orders:
        total = sum((Decimal(o["total"]) for o in orders), Decimal(0))
        body.append(f"\n🧾 Pesanan dicatat ({len(orders)}, {rupiah(total)})")
        for o in orders:
            body.append(f"- P-{o['number']:04d} {o['customer']} ({o['city']}) {rupiah(o['total'])}"
                        + (" · jual langsung" if o["direct"] else "")
                        + f" (oleh {names.get(o['by'], 'tidak diketahui')})")
    if payments:
        total = sum((Decimal(p["amount"]) for p in payments), Decimal(0))
        body.append(f"\n💰 Pembayaran dicatat ({len(payments)}, {rupiah(total)})")
        for p in payments:
            body.append(f"- P-{p['number']:04d} {p['customer']} {rupiah(p['amount'])} {p['method']}"
                        f" (oleh {names.get(p['by'], 'tidak diketahui')})")
    stock = []
    if data.get("sales_failed"):
        stock.append("\n⚠️ Bagian penjualan (pesanan, pembayaran, tagihan jatuh tempo) gagal dibaca. "
                     "Minta pengelola server mengecek log rekap.")
    if bills:
        stock.append(f"\n💳 Tagihan jatuh tempo ({len(bills)}, belum dibayar "
                     f"{rupiah(sum((Decimal(b['owed']) for b in bills), Decimal(0)))})")
        for b in bills[:BILLS_SHOWN]:
            when = (f"⚠️ lewat {b['late']} hari" if b["late"] > 0 else "hari ini" if b["late"] == 0 else
                    f"{-b['late']} hari lagi")
            stock.append(f"- P-{b['number']:04d} {b['customer']} ({b['city']}) {rupiah(b['owed'])} · "
                         f"jatuh tempo {b['due']} ({when})")
        if len(bills) > BILLS_SHOWN:
            stock.append(f"... dan {len(bills) - BILLS_SHOWN} lainnya. Ketik piutang di bot.")
    if low:
        stock.append(f"\n📉 Stok menipis ({len(low)} bahan, di bawah atau sama dengan batas)")
        for item in low:
            stock.append(f"- {item['name']}: stok {quantity_text(item['stock'], item['unit'])} "
                         f"(batas {quantity_text(item['minimum'], item['unit'])})")
    stock += _finance_lines(data)
    if data.get("finance_failed"):
        stock.append("\n💰 Bagian keuangan gagal dibaca hari ini; cek catatan di server.")
    if not body:
        return _pack([title + "\nTidak ada catatan kemarin."] + stock)
    summary = (f"{len(receipts)} barang masuk, {len(cancellations)} dibatalkan, "
               f"{len(counts)} laporan sisa bahan, {len(customers)} pelanggan baru"
               + (f", {len(orders)} pesanan, {len(payments)} pembayaran" if orders or payments else "") + ".")
    summary += f"\n⚠️ {checks} hal perlu dicek (tanda ⚠️ di bawah)." if checks else "\nTidak ada yang perlu dicek."
    if bills:
        late = sum(1 for b in bills if b["late"] > 0)
        summary += f"\n💳 {len(bills)} tagihan jatuh tempo" + (f", {late} sudah lewat." if late else ".")
    if low:
        summary += f"\n📉 {len(low)} bahan stoknya menipis."
    return _pack([title, summary] + body + stock)


def _finance_lines(data):
    """Business money yesterday and the imports still in lain-lain. Only counts and totals of the business side."""
    lines = []
    finance = data.get("finance")
    if finance and (finance["in_count"] or finance["out_count"]):
        lines.append("\n💰 Keuangan usaha kemarin (dicatat)")
        lines.append(f"- masuk: {finance['in_count']} catatan, {rupiah(finance['in_total'])}")
        lines.append(f"- keluar: {finance['out_count']} catatan, {rupiah(finance['out_total'])}")
    uncategorized = data.get("uncategorized") or {}
    if uncategorized.get("count"):
        lines.append(f"\n🏷 Belum dikategorikan: {uncategorized['count']} catatan impor BCA "
                     "(ketik belum dikategorikan di bot).")
    return lines


def map_text(found):
    """Chief of Staff (CS2): the Monday lines about the AIOS map; None when the map could not be read. Pure."""
    if found is None:
        return None
    lines = ["🗺️ Peta AIOS (laporan Senin)",
             f"AIOS {found.percent}% selesai ({found.done} dari {found.total} bagian, target "
             f"{chief_of_staff.TARGET}%)."]
    for status, label in (("berjalan", "🔨 Sedang dikerjakan"), ("berikutnya", "➡️ Berikutnya"),
                          ("menunggu", "⏳ Menunggu keputusan Owner")):
        parts = chief_of_staff.with_status(found, status)
        if parts:
            lines.append(f"{label}: " + "; ".join(part.work for part in parts))
    later = chief_of_staff.with_status(found, "ditunda")
    if later:
        if chief_of_staff.reached(found):
            lines.append("✅ Sudah mencapai target: yang ditunda boleh dikerjakan: "
                         + "; ".join(part.work for part in later))
        else:
            lines.append(f"💤 Ditunda sampai {chief_of_staff.TARGET}%: {len(later)} pekerjaan")
    lines.append("Rincian: web AIOS → 🗺️ Peta AIOS.")
    return "\n".join(lines)


def _pack(lines):
    """Join lines into messages no longer than MESSAGE_LIMIT; overlong lines are cut."""
    messages, current = [], ""
    for line in lines:
        line = line if len(line) <= MESSAGE_LIMIT else line[:MESSAGE_LIMIT - 1] + "…"
        if current and len(current) + 1 + len(line) > MESSAGE_LIMIT:
            messages.append(current)
            current = line.lstrip("\n")
        else:
            current = line if not current else current + "\n" + line
    messages.append(current)
    return messages


def send(token, chat_id, text):
    data = urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode()
    request = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=data)
    with urllib.request.urlopen(request, timeout=30) as response:
        if json.load(response).get("ok") is not True:
            raise RuntimeError("Telegram refused the message")


def sales_enabled(environment):
    """Orders and bills are read when the bot has produk and penjualan on (as the bot decides)."""
    return (environment.get("AIOS_PRODUCTS_ENABLED") == "1"
            and environment.get("AIOS_GOODS_RECEIPT_ENABLED") == "1")


def minimums_enabled(environment):
    """Low stock is read only when the bot has stok menipis on (it needs goods receipt too)."""
    return (environment.get("AIOS_STOCK_MINIMUMS_ENABLED") == "1"
            and environment.get("AIOS_GOODS_RECEIPT_ENABLED") == "1")


def main():
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        print("RECAP CONFIG ERROR: TELEGRAM_BOT_TOKEN missing", file=sys.stderr)
        return 2
    day = datetime.now(ZONE).date() - timedelta(days=1)
    minimums, sales = minimums_enabled(os.environ), sales_enabled(os.environ)
    data = fetch(day, minimums=minimums, sales=sales, finance=True)
    if data is None:
        # Keuangan could not be read (not migrated, or a database error): the rest still goes out.
        data = fetch(day, minimums=minimums, sales=sales)
        if data is not None:
            data["finance_failed"] = True
            print("RECAP WARNING: finance section could not be read", file=sys.stderr)
    if data is None and sales:
        # Penjualan could not be read (not migrated, or a database error): the rest of the recap still
        # goes out, saying so.
        data = fetch(day, minimums=minimums)
        if data is not None:
            data["sales_failed"] = True
            print("RECAP WARNING: sales section could not be read", file=sys.stderr)
    if data is None:
        print("RECAP ERROR: database did not answer", file=sys.stderr)
        return 1
    if data.get("owner") is None:
        print("RECAP CONFIG ERROR: no active Owner", file=sys.stderr)
        return 2
    texts = build(day, data)
    if day.weekday() == 6:
        # Today is Monday (the recap is for yesterday, Sunday): the weekly Chief of Staff lines.
        weekly = map_text(chief_of_staff.load())
        if weekly is not None:
            texts.append(weekly)
        plan = fetch_campaign(day)
        if plan is not None:  # CR3: this week's campaign plan in place of the ideas
            texts.append(plan)
        elif sales and not data.get("sales_failed"):
            ideas = fetch_ideas(day)
            if ideas is not None:
                texts.append(ideas)
    for text in texts:
        send(token, data["owner"], text)
    print(f"RECAP OK day={day.isoformat()} sent={len(texts)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
