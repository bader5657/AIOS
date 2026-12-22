"""Analisa usaha (rencana L1 Intelligence, Owner 2026-12-22: "Bagaimana jika dibuatkan saja dulu, yang tidak ada
bisa dikosongkan"; docs/business/analisa_usaha.md).

AIOS reads what is already saved (POs to the factory, sales orders, money records and imported bank statements)
and computes patterns with plain code: no AI decides a number, and nothing leaves the server. Four parts:

- L1-a Pola: per month and per material (and per product once sales are recorded);
- L1-b Pelanggan dan pabrik: who orders regularly, who is getting quiet; which factory gets the POs;
- L1-c Perkiraan bulan depan: the average of the last three months, per material and per product;
- L1-d Harga dan uang: price changes of materials, and money in and out of the business per month.

A part without data is shown empty with the reason, never guessed.
"""
from datetime import date, timedelta

MONTH_NAMES = ("Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des")
MONTHS = 12  # The monthly tables: the last twelve months, this month included.
TOP = 10
FORECAST_MONTHS = 3
QUIET_TIMES = 2  # A customer is quiet when the days since the last order pass twice the usual gap...
QUIET_DAYS = 30  # ...and at least this many days.
REGULAR_ORDERS = 3  # Customers with fewer orders are "baru" (not enough to know a habit).
PO_FETCH = 100000
NO_SALES = "Belum ada pesanan penjualan di AIOS, jadi bagian ini kosong. Terisi sendiri begitu pesanan dicatat."
NO_PO = "Belum ada PO di AIOS, jadi bagian ini kosong."
NO_MONEY = "Belum ada catatan uang atau mutasi bank di AIOS, jadi bagian ini kosong."


class Part:
    """One table of the Analisa page: text rows to show, and sheet rows (values) for its Excel file."""

    def __init__(self, code, title, columns, rows, numeric=(), note=None, empty=None, sheet=None):
        self.code, self.title, self.columns, self.rows = code, title, tuple(columns), list(rows)
        self.numeric, self.note, self.empty = tuple(numeric), note, empty
        self.sheet = sheet if sheet is not None else self.rows


def month_start(day, back=0):
    month = day.year * 12 + day.month - 1 - back
    return date(month // 12, month % 12 + 1, 1)


def month_label(day):
    return f"{MONTH_NAMES[day.month - 1]} {day.year}"


def number(value):
    return f"{int(round(value)):,}".replace(",", ".")


def rupiah(value):
    return ("-Rp" if value < 0 else "Rp") + number(abs(value))


def _key(name):
    return " ".join(str(name).split()).lower()


def _months(today):
    """The first days of the last MONTHS months, oldest first."""
    return [month_start(today, back) for back in range(MONTHS - 1, -1, -1)]


def live_orders(rows):
    """PO lines (export_orders dicts) of POs that were not cancelled and have a day."""
    return [row for row in rows if not row.get("cancelled") and row.get("day") is not None]


def _names(rows, field):
    """The first spelling of each name, by its key."""
    found = {}
    for row in rows:
        found.setdefault(_key(row[field]), " ".join(str(row[field]).split()))
    return found


# L1-a Pola

def po_by_month(lines, today):
    months = _months(today)
    rows = []
    for start in months:
        stop = month_start(start, -1)
        inside = [line for line in lines if start <= line["day"] < stop]
        orders = len({line["order_id"] for line in inside})
        sheets = sum(line["quantity"] for line in inside)
        value = sum(line["quantity"] * line["unit_price"] for line in inside if line.get("unit_price"))
        rows.append((start, orders, sheets, value))
    busy = [row for row in rows if row[2]]
    note = None
    if busy:
        most, least = max(busy, key=lambda row: row[2]), min(busy, key=lambda row: row[2])
        note = (f"Paling ramai: {month_label(most[0])} ({number(most[2])} lembar). "
                f"Paling sepi: {month_label(least[0])} ({number(least[2])} lembar). "
                "Nilai hanya dari baris PO yang berharga.")
    return Part("L1-a", "📦 PO ke pabrik per bulan", ("Bulan", "PO", "Lembar", "Nilai"),
                [(month_label(start), number(orders), number(sheets), rupiah(value) if value else "-")
                 for start, orders, sheets, value in rows] if busy else [],
                numeric=(1, 2, 3), note=note, empty=NO_PO,
                sheet=[(month_label(start), orders, sheets, value) for start, orders, sheets, value in rows]
                if busy else [])


def top_materials(lines, today):
    since = month_start(today, MONTHS - 1)
    names, sheets, by_month = _names(lines, "material_name"), {}, {}
    for line in lines:
        if line["day"] < since:
            continue
        key = _key(line["material_name"])
        sheets[key] = sheets.get(key, 0) + line["quantity"]
        month = month_start(line["day"])
        by_month.setdefault(key, {})
        by_month[key][month] = by_month[key].get(month, 0) + line["quantity"]
    best = sorted(sheets.items(), key=lambda item: (-item[1], item[0]))[:TOP]
    rows = []
    for key, total in best:
        busiest = max(by_month[key].items(), key=lambda item: (item[1], item[0]))[0]
        rows.append((names[key], total, month_label(busiest), len(by_month[key])))
    return Part("L1-a", "🏷️ Bahan paling banyak dipesan (12 bulan)", ("Bahan", "Lembar", "Bulan teramai", "Dipesan di"),
                [(name, number(total), busiest, f"{months} bulan") for name, total, busiest, months in rows],
                numeric=(1,), empty=NO_PO, sheet=rows)


def sales_by_month(lines, today):
    rows = []
    for start in _months(today):
        stop = month_start(start, -1)
        inside = [line for line in lines if start <= line["order_date"] < stop]
        rows.append((start, len({line["number"] for line in inside}), sum(line["pieces"] for line in inside),
                     sum(line["amount"] for line in inside)))
    if not any(row[1] for row in rows):
        return Part("L1-a", "🛒 Penjualan per bulan", ("Bulan", "Pesanan", "Pcs", "Nilai"), [], empty=NO_SALES)
    return Part("L1-a", "🛒 Penjualan per bulan", ("Bulan", "Pesanan", "Pcs", "Nilai"),
                [(month_label(start), number(count), number(pieces), rupiah(value))
                 for start, count, pieces, value in rows], numeric=(1, 2, 3),
                sheet=[(month_label(start), count, pieces, value) for start, count, pieces, value in rows])


# L1-b Pelanggan dan pabrik

def customers(lines, today):
    columns = ("Pelanggan", "Pesanan", "Terakhir pesan", "Biasanya tiap", "Keadaan")
    if not lines:
        return Part("L1-b", "👥 Pelanggan", columns, [], empty=NO_SALES)
    days = {}
    names = {}
    for line in lines:
        key = line["customer_id"]
        names[key] = f"{line['customer']} ({line['city']})" if line.get("city") else str(line["customer"])
        days.setdefault(key, set()).add(line["order_date"])
    found = []
    for key, dates in days.items():
        dates = sorted(dates)
        gap = round((dates[-1] - dates[0]).days / (len(dates) - 1)) if len(dates) > 1 else None
        since = (today - dates[-1]).days
        if len(dates) < REGULAR_ORDERS or not gap:
            state, order = "Baru / belum cukup data", 2
        elif since > max(gap * QUIET_TIMES, QUIET_DAYS):
            state, order = f"⚠️ Mulai jarang ({since} hari belum pesan)", 0
        else:
            state, order = "✅ Rutin", 1
        found.append((order, -len(dates), names[key], len(dates), dates[-1], gap, state))
    found.sort(key=lambda row: (row[0], row[1], row[2]))
    return Part("L1-b", "👥 Pelanggan", columns,
                [(name, number(count), last.strftime("%d-%m-%Y"), f"{gap} hari" if gap else "-", state)
                 for _, _, name, count, last, gap, state in found], numeric=(1,),
                note="Mulai jarang: sudah lebih lama dari dua kali jarak pesan biasanya (paling sedikit 30 hari). "
                     "Bisa dihubungi lagi.",
                sheet=[(name, count, last, gap, state) for _, _, name, count, last, gap, state in found])


def factories(lines, today):
    since = month_start(today, MONTHS - 1)
    names, found = _names(lines, "supplier_name"), {}
    for line in lines:
        key = _key(line["supplier_name"])
        orders, sheets, value, last = found.get(key, (set(), 0, 0, None))
        if line["day"] >= since:
            orders = orders | {line["order_id"]}
            sheets += line["quantity"]
            value += line["quantity"] * (line.get("unit_price") or 0)
        last = max(last, line["day"]) if last else line["day"]
        found[key] = (orders, sheets, value, last)
    rows = sorted(((names[key], len(orders), sheets, value, last) for key, (orders, sheets, value, last)
                   in found.items() if orders), key=lambda row: (-row[2], row[0]))
    return Part("L1-b", "🏭 PO per pabrik (12 bulan)", ("Pabrik", "PO", "Lembar", "Nilai", "PO terakhir"),
                [(name, number(count), number(sheets), rupiah(value) if value else "-", last.strftime("%d-%m-%Y"))
                 for name, count, sheets, value, last in rows], numeric=(1, 2, 3), empty=NO_PO, sheet=rows)


# L1-c Perkiraan bulan depan

def _forecast(entries, today, label):
    """entries: (name key, name, month start, amount). The average of the last FORECAST_MONTHS full months
    (empty months count as zero), and the same month one year earlier when there is one."""
    first = month_start(today, FORECAST_MONTHS)
    stop = month_start(today)
    next_month = month_start(today, -1)
    year_ago = month_start(next_month, 12)
    totals, last_year, names = {}, {}, {}
    for key, name, month, amount in entries:
        names.setdefault(key, name)
        if first <= month < stop:
            totals[key] = totals.get(key, 0) + amount
        if month == year_ago:
            last_year[key] = last_year.get(key, 0) + amount
    rows = sorted(((names[key], total / FORECAST_MONTHS, last_year.get(key)) for key, total in totals.items()
                   if total), key=lambda row: (-row[1], row[0]))[:TOP]
    return rows, first, stop, next_month, year_ago


def forecast_materials(lines, today):
    entries = [(_key(line["material_name"]), " ".join(line["material_name"].split()), month_start(line["day"]),
                line["quantity"]) for line in lines]
    rows, first, stop, next_month, year_ago = _forecast(entries, today, "lembar")
    columns = ("Bahan", f"Perkiraan {month_label(next_month)} (lembar)", f"{month_label(year_ago)} (tahun lalu)")
    if not rows:
        return Part("L1-c", "🔮 Perkiraan PO bulan depan", columns, [],
                    empty=NO_PO if not lines else "Tidak ada PO dalam 3 bulan terakhir, jadi belum bisa diperkirakan.")
    return Part("L1-c", "🔮 Perkiraan PO bulan depan", columns,
                [(name, number(average), number(past) if past else "-") for name, average, past in rows],
                numeric=(1, 2),
                note=f"Rata-rata {month_label(first)} sampai {month_label(month_start(stop, 1))}. Bulan tahun lalu "
                     "untuk pembanding musim. Perkiraan, bukan kepastian.",
                sheet=[(name, round(average), past) for name, average, past in rows])


def forecast_products(lines, today):
    entries = [(line["product_id"], line["product"], month_start(line["order_date"]), line["pieces"])
               for line in lines]
    rows, first, stop, next_month, year_ago = _forecast(entries, today, "pcs")
    columns = ("Produk", f"Perkiraan {month_label(next_month)} (pcs)", f"{month_label(year_ago)} (tahun lalu)")
    if not rows:
        return Part("L1-c", "🔮 Perkiraan pesanan pelanggan bulan depan", columns, [],
                    empty=NO_SALES if not lines else "Tidak ada pesanan dalam 3 bulan terakhir.")
    return Part("L1-c", "🔮 Perkiraan pesanan pelanggan bulan depan", columns,
                [(name, number(average), number(past) if past else "-") for name, average, past in rows],
                numeric=(1, 2), note="Rata-rata 3 bulan terakhir. Perkiraan, bukan kepastian.",
                sheet=[(name, round(average), past) for name, average, past in rows])


# L1-d Harga dan uang

def material_prices(lines):
    priced = sorted((line for line in lines if line.get("unit_price")), key=lambda line: line["day"])
    names, seen = _names(priced, "material_name"), {}
    for line in priced:
        key = _key(line["material_name"])
        first, _ = seen.get(key, ((line["day"], line["unit_price"]), None))
        seen[key] = (first, (line["day"], line["unit_price"]))
    rows = []
    for key, ((first_day, first_price), (last_day, last_price)) in seen.items():
        if last_day == first_day:
            continue
        change = (last_price - first_price) * 100 / first_price
        rows.append((names[key], first_price, first_day, last_price, last_day, round(change, 1)))
    rows.sort(key=lambda row: (-abs(row[5]), row[0]))
    columns = ("Bahan", "Harga awal", "Tanggal", "Harga terakhir", "Tanggal", "Perubahan")
    return Part("L1-d", "💲 Perubahan harga bahan (dari PO)", columns,
                [(name, rupiah(first), first_day.strftime("%d-%m-%Y"), rupiah(last), last_day.strftime("%d-%m-%Y"),
                  f"{change:+.1f}%".replace(".", ",")) for name, first, first_day, last, last_day, change in rows[:TOP]],
                numeric=(1, 3, 5),
                note="Harga per lembar di PO pertama dan terakhir yang berharga. 10 perubahan terbesar.",
                empty="Belum ada bahan dengan harga di dua PO berbeda, jadi bagian ini kosong."
                if lines else NO_PO, sheet=rows)


def money_by_month(totals):
    """totals: [(month start, [(category, kind, sum)])] from finance_usaha_totals."""
    rows = []
    for start, found in totals:
        money_in = sum(value for _, kind, value in found if kind == "IN")
        money_out = sum(value for _, kind, value in found if kind == "OUT")
        rows.append((start, money_in, money_out, money_in - money_out))
    columns = ("Bulan", "Uang masuk", "Uang keluar", "Selisih")
    if not any(row[1] or row[2] for row in rows):
        return Part("L1-d", "💵 Uang usaha per bulan", columns, [], empty=NO_MONEY)
    return Part("L1-d", "💵 Uang usaha per bulan", columns,
                [(month_label(start), rupiah(money_in), rupiah(money_out), rupiah(left))
                 for start, money_in, money_out, left in rows], numeric=(1, 2, 3),
                note="Dari catatan uang dan mutasi bank yang diimpor, kategori usaha saja; pindah dompet tidak "
                     "dihitung. Selisih bukan laba: pembelian bahan dan modal ikut terhitung.",
                sheet=[(month_label(start), money_in, money_out, left) for start, money_in, money_out, left in rows])


def spending(totals):
    found = {}
    for _, rows in totals:
        for category, kind, value in rows:
            if kind == "OUT":
                found[category] = found.get(category, 0) + value
    rows = sorted(found.items(), key=lambda item: (-item[1], item[0]))
    whole = sum(found.values())
    return Part("L1-d", "🧾 Uang keluar usaha per kategori (12 bulan)", ("Kategori", "Jumlah", "Bagian"),
                [(category, rupiah(value), f"{value * 100 / whole:.0f}%") for category, value in rows],
                numeric=(1, 2), empty=NO_MONEY,
                note="Kategori lain-lain berisi mutasi bank yang belum diberi kategori." if "lain-lain" in found
                else None, sheet=rows)


def build(tx, today):
    """Every part of the Analisa page, from what the database holds now."""
    lines = live_orders(tx.export_orders(None, None, PO_FETCH)) if tx.orders_ready() else []
    sales = tx.sales_report_lines(date(2000, 1, 1), today + timedelta(days=1)) if tx.sales_ready() else []
    totals = []
    if tx.finance_ready():
        for start in _months(today):
            totals.append((start, tx.finance_usaha_totals(start, month_start(start, -1))))
    return [po_by_month(lines, today), top_materials(lines, today), sales_by_month(sales, today),
            customers(sales, today), factories(lines, today),
            forecast_materials(lines, today), po_drafts(lines, today), forecast_products(sales, today),
            material_prices(lines), money_by_month(totals), spending(totals)]


# L1-f Draf PO bulan depan (Owner 2026-12-22: "Usulan saya setujui"). AIOS only prepares the form text; it is put
# in the chat box, the Owner may change it and sends it, and the PO is saved only when the Owner presses Simpan
# on the usual preview (Aturan AIOS: a change waits for the Owner).

DRAFT_ROUND = 100  # Sheets are rounded up to hundreds.


def _sheets(value):
    return max(DRAFT_ROUND, -(-int(round(value)) // DRAFT_ROUND) * DRAFT_ROUND)


def po_drafts(lines, today):
    """A Part listing next month's estimate per factory, with .drafts [(factory, PO form text)]. The size,
    grammage, factory and price of each material come from its newest PO."""
    part = forecast_materials(lines, today)
    columns = ("Pabrik", "Barang", "Lembar", "Harga terakhir")
    draft = Part("L1-c", "📝 Draf PO bulan depan", columns, [], numeric=(2, 3),
                 empty=part.empty or "Belum ada perkiraan.", sheet=[])
    draft.drafts = []
    if not part.rows:
        return draft
    newest = {}
    for line in sorted(lines, key=lambda line: line["day"]):
        if all(line.get(field) for field in ("category", "width", "length", "grammage")):
            newest[_key(line["material_name"])] = line
    factories, names = {}, {}
    for name, average, _ in part.sheet:
        line = newest.get(_key(name))
        if line is None:
            continue
        key = _key(line["supplier_name"])
        names.setdefault(key, " ".join(line["supplier_name"].split()))
        factories.setdefault(key, []).append((line, _sheets(average)))
    for key, items in factories.items():
        rows = []
        for line, sheets in items:
            item = f"{line['category']} {line['width']}x{line['length']} {line['grammage']}"
            price = line.get("unit_price")
            rows.append(f"{item}; {number(sheets)}" + (f"; {number(price)}" if price else ""))
            draft.rows.append((names[key], item, number(sheets), rupiah(price) if price else "-"))
            draft.sheet.append((names[key], item, sheets, price))
        draft.drafts.append((names[key], "PO pembelian:\nSupplier: " + names[key]
                             + "\nTanggal:\nNo. PO:\nDP diminta:\nBarang:\n" + "\n".join(rows)))
    if not draft.drafts:
        draft.empty = "PO terakhir bahan yang diperkirakan belum punya ukuran dan gramatur, jadi draf belum bisa dibuat."
        return draft
    draft.note = ("Jumlah = perkiraan dibulatkan ke atas per 100 lembar; ukuran, pabrik dan harga dari PO terakhir. "
                  "Tombol ✏️ hanya mengisi form di 💬 Ketik: ubah bila perlu, kirim, lalu PO baru tersimpan bila "
                  "Owner menekan Simpan.")
    return draft


# L1-e: the Saran bulanan (1st of the month) also reads these patterns; only the local AI sees them.

def facts(tx, today):
    """Short lines of the patterns for the monthly advice; [] when there is nothing to tell."""
    lines = live_orders(tx.export_orders(None, None, PO_FETCH)) if tx.orders_ready() else []
    sales = tx.sales_report_lines(date(2000, 1, 1), today + timedelta(days=1)) if tx.sales_ready() else []
    found = []
    months = po_by_month(lines, today)
    if months.rows:
        last = [row for row in months.sheet if row[0] != month_label(today)][-3:]
        found.append("- PO ke pabrik 3 bulan terakhir: " + ", ".join(f"{label} {number(sheets)} lembar"
                                                                       for label, _, sheets, _ in last))
        if months.note:
            found.append("- " + months.note.split(" Nilai")[0])
    top = top_materials(lines, today)
    if top.sheet:
        found.append("- Bahan terbanyak 12 bulan: " + "; ".join(
            f"{name} {number(total)} lembar (teramai {busiest})" for name, total, busiest, _ in top.sheet[:3]))
    guess = forecast_materials(lines, today)
    if guess.sheet:
        found.append("- Perkiraan PO bulan depan (rata-rata 3 bulan): " + "; ".join(
            f"{name} sekitar {number(average)} lembar" for name, average, _ in guess.sheet[:3]))
    prices = material_prices(lines)
    if prices.sheet:
        found.append("- Perubahan harga bahan: " + "; ".join(
            f"{name} {f'{change:+.1f}'.replace('.', ',')}% ({rupiah(first)} → {rupiah(last)})"
            for name, first, _, last, _, change in prices.sheet[:3]))
    people = customers(sales, today)
    quiet = [row[0] for row in people.sheet if str(row[4]).startswith("⚠️")]
    if quiet:
        found.append(f"- Pelanggan mulai jarang pesan: {len(quiet)} (lihat 🔎 Analisa usaha)")
    return ["Pola usaha (🔎 Analisa usaha, dihitung program):"] + found if found else []
