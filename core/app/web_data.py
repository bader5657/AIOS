"""Tabel untuk aplikasi web AIOS (rencana W1b, Owner 2026-12-18: "Aplikasi web penuh";
docs/business/web.md).

Read-only rows for the web's tables, from the same database methods the chat uses. The web is
for the Owner and Admins only (web_login); anything only the Owner may see in the chat (HPP,
laba, keuangan pribadi) is not shown here: those pages keep the chat's own answers.
Changes never go through this module: they are typed into the bot's own handlers.
"""
from datetime import date, datetime, timedelta, timezone

from core.app import debts, product_names
from core.app.goods_receipt import _access
from core.app.goods_receipt_form import quantity_text, rupiah
from core.app.product_stock import TITLES, _kodi, form_names, pieces_text

CONTENT_ROWS = 200  # KT3: the newest drafts on the web page
TABLES = ("bahan", "barang", "produk", "pesanan", "pelanggan", "supplier", "utang", "konten", "gambar",
          "kampanye", "pengetahuan")
KINDS = {"produksi": "PRODUCTION", "beli_jadi": "PURCHASE"}
# Rencana W3: the ➕ Tambah of these pages is a form with columns; what it sends is the chat's own text.
FORM_KEYS = ("pesanan", "bayar", "uang", "pelanggan", "produk")
JOININGS = ("", "lem", "stitching", "langsung")
MATERIAL_ROWS = 6
TEMPOS = ("30 hari", "tunai", "1 bulan", "2 bulan")
METHODS = ("transfer", "tunai")
MONEY_KINDS = ("keluar", "masuk", "pindah")
NOT_READY = "Belum tersedia di server."
WORK_ROWS = 5  # Pengarah: at most five lines of each kind of work.
HISTORY_DAYS = 30  # Riwayat page: what was recorded in the last 30 days.
HISTORY_FETCH = 1000
WIB = timezone(timedelta(hours=7))
MONEY_WORDS = {"masuk": "Uang masuk", "keluar": "Uang keluar", "pindah": "Pindah dompet"}


class Table:
    """A web table. sheet: (header, rows) for its Excel file (rencana W8), one row per shown row, with
    numbers and dates as values; None: the shown text."""

    def __init__(self, title, columns, rows, numeric=(), note=None, sheet=None, actions=None):
        self.title, self.columns, self.rows, self.numeric, self.note = title, columns, rows, set(numeric), note
        self.sheet = sheet
        self.actions = actions  # per row: ((button label, the line it types), ...); shown in a last column


MONTHS = ("Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des")
CHART_MONTHS = 12
TOP_PRODUCT_MONTHS = 3
TOP_ROWS = 10
STOCK_ROWS = 15
STOCK_SCALE = 3  # Stock bars end at three times the minimum.


class Chart:
    """One chart of the Grafik page (rencana W7). kind "kolom": rows [(label, [values], [texts])];
    kind "batang": rows [(label, [stacked values], text)]."""

    def __init__(self, title, kind, label, series, rows, classes=(), row_classes=None, scale=None, mark=None,
                 note=None, empty="Belum ada data.", sheet=None):
        self.title, self.kind, self.label, self.series, self.rows = title, kind, label, list(series), rows
        self.classes, self.row_classes, self.scale, self.mark = list(classes), row_classes, scale, mark
        self.note, self.empty = note, empty
        self.sheet = sheet  # (name, header, rows) for the Excel file (rencana W8).


def _month_start(day, back=0):
    month = day.year * 12 + day.month - 1 - back
    return date(month // 12, month % 12 + 1, 1)


def _wib_day(moment):
    """The WIB day of a saved time (None stays None)."""
    if isinstance(moment, datetime):
        return (moment.astimezone(WIB) if moment.tzinfo else moment).date()
    return moment


def _count(value):
    return f"{int(value):,}".replace(",", ".")


class WebData:
    def __init__(self, transactions, today=date.today, posting=False):
        self._transactions = transactions
        self._today = today
        self._posting = posting  # KT4: Buffer is connected, so the content table has 📤 Kirim ke Buffer

    def role(self, user_id):
        with self._transactions() as tx:
            access = _access(tx, user_id)
        return None if access is None else access[0]

    def table(self, key):
        """The Table for one menu, or None when that menu has no table."""
        if key not in TABLES:
            return None
        with self._transactions() as tx:
            if key == "konten":
                return self._konten(tx, self._posting)
            return getattr(self, "_" + key)(tx)

    def summary(self, owner=False):
        """[(label, value, menu key or page path)] for the Ringkasan page; owner=True adds the money cards
        (rencana K3): saldo dompet and the neraca's modal, Owner only."""
        with self._transactions() as tx:
            cards = [("Produk", _count(len(tx.products())), "produk"),
                     ("Bahan", _count(len(tx.stock())), "bahan")]
            if tx.sales_ready():
                orders = tx.sales_summaries(limit=None)
                open_orders = [row for row in orders if _open(row)]
                debt = sum(max(row["total"] - row["paid"], 0) for row in open_orders)
                today = self._today()
                month = sum(row["total"] for row in orders
                            if (row["order_date"].year, row["order_date"].month) == (today.year, today.month))
                late = sum(row["total"] - row["paid"] for row in self._late(orders, today))
                cards += [("Penjualan bulan ini", rupiah(month), "laporan_jual"),
                          ("Pesanan berjalan", _count(len(open_orders)), "pesanan"),
                          ("Piutang", rupiah(debt), "bayar"),
                          ("Lewat jatuh tempo", rupiah(late), "bayar"),
                          ("Pelanggan", _count(len(tx.customers())), "pelanggan")]
            cards.append(("Supplier", _count(len(tx.suppliers())), "supplier"))
            if owner and tx.finance_ready():
                cards += self._money_cards(tx)
        return cards

    def _money_cards(self, tx):
        """Saldo dompet and the neraca's modal (K3); [] when they cannot be worked out, so the other cards
        still show."""
        from core.app import balance_sheet  # here: it reads products, which reads much more
        try:
            sheet = balance_sheet.build(tx, self._today())
        except Exception as error:
            print(f"Web: money cards unavailable ({type(error).__name__})", flush=True)
            return []
        return [("Saldo dompet", rupiah(sheet.cash), "dompet"), ("Modal (neraca)", rupiah(sheet.equity), "/neraca")]

    @staticmethod
    def _late(orders, today):
        """Unpaid orders past their due day, the latest first: (row, days late)."""
        found = []
        for row in orders:
            if row["paid"] >= row["total"] or not row["tempo_days"]:
                continue
            days = (today - row["order_date"]).days - row["tempo_days"]
            if days > 0:
                row = dict(row, late_days=days)
                found.append(row)
        return sorted(found, key=lambda row: -row["late_days"])

    def work(self, role):
        """Pengarah (R1e-3, Owner 2026-12-19/20): today's work, computed from the records, the most urgent
        first: [(text, page)]. Bills past due and orders not yet sent (Owner and Admin), materials to buy
        (everyone), imported money records still without a category and debts to pay (Owner, rencana K6).
        Nothing is changed."""
        found = []
        with self._transactions() as tx:
            if role in ("owner", "admin") and tx.sales_ready():
                orders = tx.sales_summaries(limit=None)
                late = self._late(orders, self._today())
                usual = tx.usual_payment_methods() if late else {}
                for row in late[:WORK_ROWS]:
                    way = f", biasanya {usual[row['customer_id']]}" if row["customer_id"] in usual else ""
                    found.append((f"💳 Tagih {row['customer']} ({row['city']}): {row['number']} sisa "
                                  f"{rupiah(row['total'] - row['paid'])}, lewat {row['late_days']} hari{way}.",
                                  "bayar"))
                if len(late) > WORK_ROWS:
                    found.append((f"💳 Dan {len(late) - WORK_ROWS} tagihan lewat jatuh tempo lainnya.", "bayar"))
                waiting = [row for row in orders if row["delivered"] < row["ordered"]]
                for row in waiting[:WORK_ROWS]:
                    found.append((f"🚚 Kirim pesanan {row['number']} ke {row['customer']} ({row['city']}): "
                                  f"{pieces_text(row['ordered'] - row['delivered'])} belum dikirim.", "pesanan"))
                if len(waiting) > WORK_ROWS:
                    found.append((f"🚚 Dan {len(waiting) - WORK_ROWS} pesanan lain belum dikirim semua.", "pesanan"))
            low = [row for row in tx.minimums() if row[3] <= row[4]]
            usual = tx.usual_suppliers() if low else {}
            for material, name, unit, stock, minimum in low[:WORK_ROWS]:
                where = f", biasanya dari {usual[material]}" if material in usual else ""
                found.append((f"🛒 Beli {name}: sisa {quantity_text(stock, unit)}, batas "
                              f"{quantity_text(minimum, unit)}{where}.", "batas"))
            if len(low) > WORK_ROWS:
                found.append((f"🛒 Dan {len(low) - WORK_ROWS} bahan lain di bawah batas.", "batas"))
            if role == "owner" and tx.finance_ready():
                loose = tx.finance_uncategorized_imports(1)
                if loose:
                    found.append((f"🏷️ Beri kategori {_count(loose[0][5])} catatan uang hasil impor yang masih "
                                  "lain-lain (ketik: belum dikategorikan).", "uang"))
                if tx.debts_ready():
                    found[:0] = [(text, "utang") for text, _ in
                                 debts.reminders(debts.states(tx.debts(), tx.debt_entries()), self._today())]
        return found

    def attention(self, money=True):
        """Tables of what needs doing, for the Ringkasan page (rencana W5): bills past due (money=True)
        and materials at or below their minimum. Empty tables are left out."""
        tables = []
        with self._transactions() as tx:
            if money and tx.sales_ready():
                late = self._late(tx.sales_summaries(limit=None), self._today())
                rows = [(row["number"], f"{row['customer']} ({row['city']})", rupiah(row["total"] - row["paid"]),
                         f"{row['late_days']} hari") for row in late[:10]]
                if rows:
                    tables.append(Table("⏰ Tagihan lewat jatuh tempo", ("Nomor", "Pelanggan", "Sisa", "Lewat"), rows,
                                        numeric=(2, 3), note=f"{len(late)} pesanan." if len(late) > 10 else None))
            found = [row for row in tx.minimums() if row[3] <= row[4]]
            usual = tx.usual_suppliers() if found else {}  # R1e-1 (Ingatan M3)
            low = [(name, quantity_text(stock, unit), quantity_text(minimum, unit), usual.get(material, "-"))
                   for material, name, unit, stock, minimum in found]
            if low:
                tables.append(Table("🚨 Stok bahan menipis", ("Bahan", "Stok", "Batas", "Biasanya dari"), low,
                                    numeric=(1, 2), note="Biasanya dari: supplier yang paling sering mengirim "
                                                         "bahan itu (paling sedikit 2 surat jalan)."
                                    if usual else None))
        return tables

    def charts(self, money=True):
        """The charts of the Grafik page (rencana W7): money=False (Karyawan) gives the stock chart only."""
        found = []
        with self._transactions() as tx:
            if money and tx.sales_ready():
                found += self._sales_charts(tx)
            found.append(self._stock_chart(tx))
        return found

    def _sales_charts(self, tx):
        today = self._today()
        first, end = _month_start(today, CHART_MONTHS - 1), _month_start(today, -1)
        lines = tx.sales_report_lines(first, end)
        months = []
        for back in range(CHART_MONTHS - 1, -1, -1):
            start, stop = _month_start(today, back), _month_start(today, back - 1)
            sold = sum(line["amount"] for line in lines if start <= line["order_date"] < stop)
            paid = sum(total for _, total, _ in tx.sales_payments_between(start, stop))
            months.append((f"{MONTHS[start.month - 1]} {start.year % 100:02d}", [sold, paid],
                           [rupiah(sold), rupiah(paid)]))
        sales = Chart("📈 Penjualan dan uang masuk per bulan", "kolom", "Bulan", ("Penjualan", "Uang masuk"), months,
                      classes=("s0", "s1"), note="Penjualan: nilai pesanan menurut tanggal pesanan. Uang masuk: "
                                                 "pembayaran pelanggan menurut tanggal bayar. 12 bulan terakhir.",
                      empty="Belum ada penjualan.")
        sales.sheet = ("Penjualan per bulan", ("Bulan", "Penjualan", "Uang masuk"),
                       [(label, sold, paid) for label, (sold, paid), _ in months])
        if not any(sold or paid for _, (sold, paid), _ in months):
            sales.rows = []
        top_start = _month_start(today, TOP_PRODUCT_MONTHS - 1)
        pieces = {}
        for line in lines:
            if line["order_date"] >= top_start:
                pieces[line["product"]] = pieces.get(line["product"], 0) + line["pieces"]
        best = sorted(pieces.items(), key=lambda item: (-item[1], item[0]))[:TOP_ROWS]
        products = Chart("🏆 Produk terlaris", "batang", "Produk", ("Terjual",),
                         [(name, [count], f"{_count(count)} pcs") for name, count in best], classes=("s0",),
                         note=f"Jumlah pcs dipesan sejak {top_start.strftime('%d-%m-%Y')}, 10 teratas.",
                         empty="Belum ada pesanan dalam 3 bulan terakhir.",
                         sheet=("Produk terlaris", ("Produk", "Dipesan (pcs)"), best))
        debts = {}
        for row in tx.sales_summaries(limit=None):
            left = row["total"] - row["paid"]
            if left <= 0:
                continue
            name = f"{row['customer']} ({row['city']})"
            late = row["tempo_days"] and (today - row["order_date"]).days > row["tempo_days"]
            now, past = debts.get(name, (0, 0))
            debts[name] = (now, past + left) if late else (now + left, past)
        worst = sorted(debts.items(), key=lambda item: (-sum(item[1]), item[0]))[:TOP_ROWS]
        debt = Chart("💳 Piutang per pelanggan", "batang", "Pelanggan", ("Lewat jatuh tempo", "Belum jatuh tempo"),
                     [(name, [past, now], rupiah(past + now), [rupiah(past), rupiah(now)])
                      for name, (now, past) in worst],
                     classes=("merah", "s0"), note=f"{TOP_ROWS} pelanggan dengan sisa tagihan terbesar."
                     if len(debts) > TOP_ROWS else None, empty="Tidak ada piutang. 👍",
                     sheet=("Piutang", ("Pelanggan", "Lewat jatuh tempo", "Belum jatuh tempo", "Jumlah"),
                            [(name, past, now, past + now) for name, (now, past) in
                             sorted(debts.items(), key=lambda item: (-sum(item[1]), item[0]))]))
        return [sales, products, debt]

    def history(self, owner=False):
        """The Riwayat page (Owner 2026-12-19): what was recorded in the last 30 days, the newest first:
        barang masuk, PO, pesanan, pembayaran, and (owner=True) catatan uang. Cancelled records are left out."""
        today = self._today()
        since = today - timedelta(days=HISTORY_DAYS - 1)
        found = []  # (date, order, kind, details, amount or None)
        with self._transactions() as tx:
            for _, supplier, number, day, saved, lines in tx.recent_receipts(HISTORY_FETCH):
                found.append((day or _wib_day(saved), _wib_day(saved), "🚚 Barang masuk",
                              f"{supplier} · surat jalan {number or '-'} · {lines} baris", None))
            if tx.orders_ready():
                for _, supplier, number, day, saved, lines, value, priced in tx.recent_orders(HISTORY_FETCH):
                    found.append((day or _wib_day(saved), _wib_day(saved), "📝 PO",
                                  f"{supplier} · PO {number or '-'} · {lines} baris", value if priced else None))
            if tx.sales_ready():
                for row in tx.sales_summaries(limit=HISTORY_FETCH):
                    found.append((row["order_date"], None, "🛒 Pesanan",
                                  f"{row['number']} · {row['customer']} ({row['city']})", row["total"]))
                for _, number, customer, amount, method, day in tx.recent_sales_payments(HISTORY_FETCH):
                    found.append((day, None, "💰 Pembayaran", f"{number} · {customer} · {method}", amount))
            if owner and tx.finance_ready():
                wallets = {row[0]: row[1] for row in tx.finance_wallets(include_closed=True)}
                for number, kind, amount, day, wallet, target, _, category, note in tx.finance_entries(
                        list(wallets), HISTORY_FETCH):
                    where = wallets.get(wallet, "?") + (f" → {wallets.get(target, '?')}" if target else "")
                    details = " · ".join(part for part in (f"#{number}", category, where, note) if part)
                    found.append((day, None, "💵 " + MONEY_WORDS.get(kind, kind), details, amount))
        found = [row for row in found if row[0] is not None and since <= row[0] <= today]
        found.sort(key=lambda row: (row[0], row[1] or row[0]), reverse=True)
        rows = [(day.strftime("%d-%m-%Y"), kind, details, "" if amount is None else rupiah(amount))
                for day, _, kind, details, amount in found]
        sheet = (("Tanggal", "Jenis", "Keterangan", "Nilai"),
                 [(day, kind.split(" ", 1)[1], details, amount) for day, _, kind, details, amount in found])
        note = (f"Catatan {HISTORY_DAYS} hari terakhir ({since.strftime('%d-%m-%Y')} sampai hari ini), terbaru di "
                "atas. Catatan yang dibatalkan tidak ditampilkan.")
        return Table("🕘 Riwayat", ("Tanggal", "Jenis", "Keterangan", "Nilai"), rows, numeric=(3,), note=note,
                     sheet=sheet)

    def catalog(self, with_photos=False):
        """Katalog AS5 (Owner and Admin): the active finished products (a sheet has no catalog for now) as
        [dict(product_id, name, size, price, photo, own)], by name; size as "P x L x T cm", price as "Rp 1.250"
        ("" when none); photo: the product's newest original photo, or else the general catalog photo (own False),
        as bytes when with_photos (None when there is neither), else True or None. A new product is in it at
        once."""
        from core.app import product_images
        with self._transactions() as tx:
            if not tx.images_ready():
                return []
            rows = [(row[0], row[1], row[2], row[3], product_images.own_photo(tx.latest_product_photo(row[0])))
                    for row in tx.products() if not product_images.is_sheet(row[1])]
        store = product_images.FileStore()
        general = product_images.default_photo()
        found = []
        for product_id, name, size, price, own in rows:
            path = own or general
            photo = True if path else None
            if with_photos and path:
                try:
                    photo = store.read(path)
                except (OSError, ValueError):
                    photo = None
            found.append({"product_id": str(product_id), "name": name,
                          "size": product_images.dimensions(size),
                          "price": f"Rp {int(price):,}".replace(",", ".") if price else "", "photo": photo,
                          "own": bool(own)})
        return found

    def has_catalog_photo(self):
        """True when the general catalog photo (AS5) has been sent."""
        from core.app import product_images
        return product_images.default_photo() is not None

    def save_catalog_photo(self, data):
        """Keeps a new general catalog photo for every product without a photo of its own (AS5)."""
        from core.app import product_images
        product_images.save_default_photo(data)

    def insight(self):
        """The Analisa page (rencana L1, Owner only): patterns of POs, sales and money computed by code
        (core/app/insight.py)."""
        from core.app import insight
        with self._transactions() as tx:
            return insight.build(tx, self._today())

    def balance_sheet(self):
        """The Neraca page (rencana K2, Owner only): harta, utang and modal of today, an estimate from the
        records (core/app/balance_sheet.py)."""
        from core.app import balance_sheet  # here: it reads products, which reads much more
        with self._transactions() as tx:
            sheet = balance_sheet.build(tx, self._today())
        found = [("Harta", f"Dompet {name}", balance) for name, balance in sheet.wallets]
        found += [("Harta", "Piutang pelanggan", sheet.receivable),
                  ("Harta", "Stok bahan (harga terakhir)", sheet.materials),
                  ("Harta", "Stok barang jadi (HPP perkiraan)", sheet.goods),
                  ("Harta", "Jumlah harta", sheet.assets),
                  *(("Utang", f"{name} ({kind})", amount) for name, kind, amount in sheet.debt_rows),
                  ("Utang", "Jumlah utang", sheet.debts),
                  ("Modal", "Modal (harta - utang)", sheet.equity)]
        rows = [(part, name, rupiah(amount)) for part, name, amount in found]
        notes = [f"Per {sheet.day:%d-%m-%Y}, perkiraan dari catatan AIOS; saldo dompet termasuk rekening bank."]
        if sheet.receivable_late:
            notes.append(f"Piutang lewat jatuh tempo: {rupiah(sheet.receivable_late)}.")
        if sheet.materials_unpriced:
            notes.append(f"{len(sheet.materials_unpriced)} bahan belum ada harganya, tidak dihitung.")
        if sheet.goods_unpriced:
            notes.append(f"{len(sheet.goods_unpriced)} produk belum lengkap HPP-nya, tidak dihitung.")
        if sheet.parts_missing:
            notes.append("Belum dipasang di server: " + ", ".join(sheet.parts_missing) + ".")
        return Table("⚖️ Neraca", ("Bagian", "Pos", "Jumlah"), rows, numeric=(2,), note=" ".join(notes),
                     sheet=(("Bagian", "Pos", "Jumlah"), found))

    @staticmethod
    def _stock_chart(tx):
        rows, classes, cells = [], [], []
        found = sorted(tx.minimums(), key=lambda row: (row[3] / row[4] if row[4] else STOCK_SCALE, row[1]))
        for _, name, unit, stock, minimum in found[:STOCK_ROWS]:
            ratio = float(stock / minimum) if minimum else STOCK_SCALE
            rows.append((name, [min(max(ratio, 0), STOCK_SCALE)],
                         f"{quantity_text(stock, unit)} / batas {quantity_text(minimum, unit)}"))
            classes.append("merah" if stock <= minimum else "kuning" if ratio < 1.5 else "hijau")
        for _, name, unit, stock, minimum in found:
            cells.append((name, stock, minimum, unit, "di bawah batas" if stock <= minimum else None))
        return Chart("📦 Stok bahan dibanding batas", "batang", "Bahan", ("Stok / batas",), rows, classes=("s0",),
                     row_classes=classes, scale=STOCK_SCALE, mark=1,
                     note="Garis tegak = batas minimum. Merah: di bawah batas; kuning: kurang dari 1,5 kali batas. "
                          f"{STOCK_ROWS} bahan paling sedikit.",
                     empty="Belum ada batas stok bahan. Atur di menu Batas stok.",
                     sheet=("Stok dan batas", ("Bahan", "Stok", "Batas", "Satuan", "Keterangan"), cells))

    def record_names(self, key):
        """(usual, others): product names for the Produksi / Beli jadi form. Usual: as the chat's form lists
        them (beli jadi = a buy price and no recipe). Others: every other product, so a product that is made
        and also bought (or not set up yet) can still be recorded (Owner 2026-12-20: "kan aneh")."""
        kind = KINDS[key]
        with self._transactions() as tx:
            if not tx.product_stock_ready():
                return None
            materials = {}
            for line in tx.product_lines():
                materials[line[0]] = materials.get(line[0], 0) + 1
            products = tx.products()
            usual = form_names(kind, products, materials)
            return usual, [row[1] for row in products if row[1] not in set(usual)]

    @staticmethod
    def record_text(key, rows):
        """The chat form text for filled rows [(name, amount, unit, isi, harga)]; None when nothing is filled."""
        lines = []
        for name, amount, unit, size, price in rows:
            amount, size, price = (amount or "").strip(), (size or "").strip(), (price or "").strip()
            if not amount:
                continue
            line = f"{name}: {amount}" + (f" {unit}" if unit and unit != "pcs" else "")
            if size:
                line += f" isi {size}"
            if price and KINDS[key] == "PURCHASE":
                line += f" harga {price}"
            lines.append(line)
        return "\n".join([TITLES[KINDS[key]] + ":"] + lines) if lines else None

    # ---- Forms (W3) ----
    def form_options(self, key):
        """What the form of a page chooses from; None when that part is not on the server yet."""
        with self._transactions() as tx:
            if key == "pesanan":
                if not tx.sales_ready():
                    return None
                return {"customers": [f"{name} ({city})" for _, name, city in tx.customers()],
                        "products": [row[1] for row in tx.products()]}
            if key == "bayar":
                if not tx.sales_ready():
                    return None
                orders = [row for row in tx.sales_summaries(limit=None) if row["paid"] < row["total"]]
                usual = tx.usual_payment_methods() if orders else {}  # R1e-1 (Ingatan M3)
                return {"orders": [(row["number"], f"{row['number']} · {row['customer']} ({row['city']})"
                                    + (f" · biasanya {usual[row['customer_id']]}" if row["customer_id"] in usual
                                       else "") + f" · sisa {rupiah(row['total'] - row['paid'])}")
                                   for row in orders]}
            if key == "uang":
                if not tx.finance_ready():
                    return None
                return {"wallets": [row[1] for row in tx.finance_wallets()]}
            if key == "pelanggan":
                return {} if tx.sales_ready() else None
            if key == "dompet":  # a new wallet (Owner only; the bot checks it again)
                return {} if tx.finance_ready() else None
            if key == "kampanye":  # CR1: nothing to choose but the period
                return {} if tx.campaign_ready() else None
            if key == "gambar":  # AS1: product names only, never prices
                return {"products": [row[1] for row in tx.products()]} if tx.images_ready() else None
            if key == "konten":  # KT1: product names only, never prices
                return {"products": [row[1] for row in tx.products()]} if tx.content_ready() else None
            if key == "utang":  # K6, Owner only (the page is closed to others)
                if not tx.finance_ready() or not tx.debts_ready():
                    return None
                found = debts.states(tx.debts(), tx.debt_entries())
                return {"suppliers": [row[1] for row in tx.suppliers()],
                        "wallets": [row[1] for row in tx.finance_wallets()],
                        "debts": [(f"{'angsuran' if state.loan else 'utang'}|{state.name}",
                                   f"{state.name} · {'pinjaman bank' if state.loan else 'supplier'} · sisa "
                                   f"{rupiah(max(state.remaining, 0))}") for state in found if not state.settled]}
            if key == "produk":
                # Kerja takes a daily cost only: a monthly one is spread by itself (products._work).
                work = [row[1] for row in tx.cost_rates() if not row[3]] if tx.costs_ready() else []
                return {"materials": [row[0] for row in tx.stock()], "work": work}
        return None

    @staticmethod
    def form_text(key, field, rows=()):
        """The chat text a filled form stands for: (text, None) or (None, what is missing).
        field(name) gives one value; rows: [(product name, amount, price)] of the order form."""
        one = lambda name: " ".join((field(name) or "").replace(";", " ").split())[:200]
        if key == "pesanan":
            direct = one("jenis") == "jual langsung"
            lines = [f"{name}; {one_value(amount)}" + (f"; {one_value(price)}" if one_value(price) else "")
                     for name, amount, price in rows if one_value(amount)]
            if not one("pelanggan"):
                return None, "Pilih atau ketik pelanggan."
            if not lines:
                return None, "Belum ada jumlah barang yang diisi."
            text = ["Jual langsung:" if direct else "Pesanan:", f"Pelanggan: {one('pelanggan')}"]
            if _day(one("tanggal")):
                text.append(f"Tanggal: {_day(one('tanggal'))}")
            text.append(f"Bayar: {one('bayar') if one('bayar') in METHODS else 'tunai'}" if direct
                        else f"Tempo: {one('tempo') or '30 hari'}")
            if one("catatan"):
                text.append(f"Catatan: {one('catatan')}")
            return "\n".join(text + ["Barang:"] + lines), None
        if key == "bayar":
            if not one("nomor") or not one("jumlah"):
                return None, "Pilih pesanan dan isi jumlah yang dibayar."
            method = one("cara") if one("cara") in METHODS else "transfer"
            day = _day(one("tanggal"))
            return f"bayar {one('nomor')} {one('jumlah')} {method}" + (f" {day}" if day else ""), None
        if key == "uang":
            kind, amount, wallet = one("jenis"), one("jumlah"), one("dompet")
            if kind not in MONEY_KINDS or not amount or not wallet:
                return None, "Isi jenis, jumlah dan dompet."
            if kind == "pindah":
                if not one("ke") or one("ke") == wallet:
                    return None, "Pilih dompet tujuan yang lain."
                return f"pindah {amount} dari {wallet} ke {one('ke')}", None
            if not one("keterangan"):
                return None, "Isi keterangan, mis. listrik atau modal."
            return f"{kind} {amount} {one('keterangan')} {'dari' if kind == 'keluar' else 'ke'} {wallet}", None
        if key == "pelanggan":
            if len(one("nama")) < 2 or len(one("kota")) < 2 or len(one("alamat")) < 5:
                return None, "Nama dan Kota paling sedikit 2 huruf, Alamat paling sedikit 5."
            return ("Masukkan data pelanggan:\n" + "\n".join(
                f"{label}: {one(name)}" for label, name in (("Nama", "nama"), ("Alamat", "alamat"), ("Kota", "kota"),
                                                          ("No. Telp", "telp"), ("Ket", "ket")))), None
        if key == "produk":
            if not one("nama"):
                return None, "Isi nama produk."
            materials = [f"{one_value(name)}; {one_value(amount)}" for name, amount, _ in rows
                         if one_value(name) and one_value(amount)]
            if not materials and not one("beli"):
                return None, "Isi bahan (nama dan takaran), atau harga beli bila produk dibeli jadi."
            joining = one("sambungan") if one("sambungan") in JOININGS else ""
            return "\n".join(["Produk:", f"Nama: {one('nama')}", f"Ukuran: {one('ukuran')}",
                              f"Harga jual: {one('harga')}", f"Sambungan: {joining}", f"Beli jadi: {one('beli')}",
                              f"Isi ikat: {one('ikat')}", "Bahan:"] + materials), None
        if key == "utang":
            return _debt_text(one)
        if key == "dompet":
            # Owner 2026-12-20 ("lebih enak dibuat tabel jadi tinggal mengisi"): buat dompet as a form.
            if not one("nama") or one("jenis") not in ("usaha", "campuran"):
                return None, "Isi nama dompet dan pilih jenisnya."
            day = _day(one("tanggal"))
            return (f"buat dompet {one('nama')} {one('jenis')} {one('saldo') or '0'}"
                    + (f" tgl {day}" if day else "")), None
        if key == "kampanye":
            scope = one("untuk") if one("untuk") in ("bulan ini", "bulan depan", "minggu ini", "minggu depan") \
                else "bulan ini"
            note = " ".join((field("catatan") or "").split())[:300]
            return f"buat kampanye {scope}" + (f" catatan: {note}" if note else ""), None
        if key == "gambar":
            if not one("produk"):
                return None, "Pilih produk."
            words = " ".join((field("tulisan") or "").split())[:60]
            return (f"gambar {one('produk')} {one('gaya') if one('gaya') in ('polos', 'bingkai', 'label') else 'label'}"
                    + (" latar putih" if one("latar") == "putih" else "")
                    + (f" tulisan: {words}" if words else "")), None
        if key == "konten":
            if not one("produk") or one("tujuan") not in ("instagram", "facebook", "tiktok", "youtube"):
                return None, "Pilih produk dan tujuannya."
            note = " ".join((field("catatan") or "").split())[:300]
            return (f"buat konten {one('produk')} untuk {one('tujuan')} "
                    f"{one('gaya') if one('gaya') in ('santai', 'resmi') else 'santai'}"
                    + (f" catatan: {note}" if note else "")), None
        return None, "Isian ini tidak ada."

    # ---- Tables ----
    @staticmethod
    def _bahan(tx):
        stock = tx.stock()
        rows = [(name, quantity_text(qty, unit)) for name, qty, unit in stock]
        return Table("Stok bahan", ("Bahan", "Stok"), rows, numeric=(1,),
                     sheet=(("Bahan", "Stok", "Satuan"), [(name, qty, unit) for name, qty, unit in stock]))

    @staticmethod
    def _barang(tx):
        if not tx.product_stock_ready():
            return Table("Stok barang jadi", (), [], note=NOT_READY)
        kodi = _kodi(tx)
        found = tx.product_stock()
        rows = [(name, size or "", pieces_text(stock, bundle, product_id in kodi), _count(bundle) if bundle else "")
                for product_id, name, size, stock, bundle in found]
        return Table("Stok barang jadi", ("Produk", "Ukuran", "Stok", "Isi ikat"), rows, numeric=(2, 3),
                     sheet=(("Produk", "Ukuran", "Stok (pcs)", "Isi ikat"),
                            [(name, size or None, stock, bundle or None) for _, name, size, stock, bundle in found]))

    @staticmethod
    def _produk(tx):
        materials = {}
        for line in tx.product_lines():
            materials[line[0]] = materials.get(line[0], 0) + 1
        rows, cells = [], []
        for product_id, name, size, sale, joining, buy in tx.products():
            kind = "Beli jadi" if product_names.is_purchase(buy, materials.get(product_id, 0)) else "Produksi"
            rows.append((name, size or "", kind, rupiah(sale) if sale is not None else "",
                         rupiah(buy) if buy is not None else "", _count(materials.get(product_id, 0))))
            cells.append((name, size or None, kind, sale, buy, materials.get(product_id, 0)))
        header = ("Produk", "Ukuran", "Jenis", "Harga jual", "Harga beli", "Bahan")
        return Table("Produk", header, rows, numeric=(3, 4, 5), sheet=(header, cells))

    def _pesanan(self, tx):
        if not tx.sales_ready():
            return Table("Pesanan berjalan", (), [], note=NOT_READY)
        today = self._today()
        rows, cells = [], []
        for row in tx.sales_summaries(limit=None):
            if not _open(row):
                continue
            due, late = "", None
            if row["tempo_days"] and row["total"] > row["paid"]:
                late = (today - row["order_date"]).days - row["tempo_days"]
                due = f"lewat {late} hari" if late > 0 else ""
            left = max(row["total"] - row["paid"], 0)
            rows.append((row["number"], row["order_date"].strftime("%d-%m-%Y"), f"{row['customer']} ({row['city']})",
                         rupiah(row["total"]), rupiah(row["paid"]), rupiah(left),
                         f"{_count(row['delivered'])}/{_count(row['ordered'])}", due))
            cells.append((row["number"], row["order_date"], row["customer"], row["city"], row["total"], row["paid"],
                          left, row["ordered"], row["delivered"], late if late and late > 0 else None))
        return Table("Pesanan berjalan", ("Nomor", "Tanggal", "Pelanggan", "Total", "Dibayar", "Sisa", "Dikirim",
                                          "Jatuh tempo"), rows, numeric=(3, 4, 5, 6),
                     note="Pesanan yang belum lunas atau belum terkirim semua.",
                     sheet=(("Nomor", "Tanggal", "Pelanggan", "Kota", "Total", "Dibayar", "Sisa", "Dipesan (pcs)",
                             "Dikirim (pcs)", "Lewat jatuh tempo (hari)"), cells))

    def _utang(self, tx):
        """Rencana K6 (Owner only, the page is closed to others): debts still open, then settled ones."""
        if not tx.finance_ready() or not tx.debts_ready():
            return Table("Utang", (), [], note=debts.NOT_READY)
        today = self._today()
        rows, cells = [], []
        for state in sorted(debts.states(tx.debts(), tx.debt_entries()), key=lambda state: state.settled):
            if state.loan:
                due = debts.due_in_month(state, today)
                when = ("lunas" if state.settled else "sudah dibayar bulan ini"
                        if debts.paid_this_month(state, today) else due.strftime("%d-%m-%Y") if due else "bulan depan")
                kind, installment, left = "Pinjaman bank", state.debt["installment"], state.left
            else:
                when = "lunas" if state.settled else (state.due_date.strftime("%d-%m-%Y") if state.due_date else "-")
                kind, installment, left = "Supplier", None, None
            remaining = max(state.remaining, 0)
            rows.append((state.name, kind, rupiah(remaining), rupiah(installment) if installment else "-",
                         "-" if left is None else _count(left), when, rupiah(state.paid),
                         rupiah(state.interest) if state.loan else "-"))
            cells.append((state.name, kind, remaining, installment, left, when, state.paid,
                          state.interest if state.loan else None))
        total = sum((max(state.remaining, 0) for state in debts.states(tx.debts(), tx.debt_entries())), 0)
        columns = ("Utang", "Jenis", "Sisa", "Angsuran", "Sisa kali", "Jatuh tempo", "Sudah dibayar",
                   "Bunga (perkiraan)")
        return Table("Utang", columns, rows, numeric=(2, 3, 4, 6, 7),
                     note=f"Jumlah utang {rupiah(total)}. Bunga pinjaman perkiraan: angsuran dikurangi pokok (sisa "
                          "pokok dibagi sisa kali). Catat dan bayar lewat ➕ Tambah atau ketik di bawah.",
                     sheet=(columns, cells))

    @staticmethod
    def _pelanggan(tx):
        if not tx.sales_ready():
            return Table("Pelanggan", (), [], note=NOT_READY)
        rows = [(name, city) for _, name, city in tx.customers()]
        return Table("Pelanggan", ("Nama", "Kota"), rows, sheet=(("Nama", "Kota"), rows))

    @staticmethod
    def _pengetahuan(tx):
        """I4: the documents kept as knowledge, newest first; `pengetahuan P-3` shows one."""
        if not tx.knowledge_ready():
            return Table("Pengetahuan", (), [], note="Pengetahuan belum dipasang di server (migrasi 0042).")
        from core.app.document_text import KIND_LABELS  # here: it is only needed on this page
        rows = [(f"P-{row['number']}", row["title"], KIND_LABELS.get(row["kind"], ""), str(row["parts"]),
                 f"{row['created_at']:%d-%m-%Y}") for row in tx.knowledge_documents(CONTENT_ROWS)]
        return Table("Pengetahuan", ("No", "Judul", "Jenis", "Bagian", "Disimpan"), rows,
                     note="Tanya isinya: ketik tanya: <pertanyaan> di kotak bawah (dijawab AI lokal di server). "
                          "Simpan berkas baru: 📎 di bawah (Word, Excel, CSV, PDF, teks).")

    @staticmethod
    def _kampanye(tx):
        """CR1: the items of the newest plans; `kampanye K-3` shows one with its buttons."""
        if not tx.campaign_ready():
            return Table("Rencana kampanye", (), [], note="Rencana kampanye belum dipasang di server (migrasi 0041).")
        from core.app.content import LABELS  # here: it is only needed on this page
        rows = [(f"K-{row['plan_number']}", f"{row['week_start']:%d-%m-%Y}", str(row["position"]), row["product_name"],
                 LABELS[row["channel"]], row["moment"] or "", row["theme"], row["hook"] or "",
                 f"✅ {row['done_at']:%d-%m}" if row.get("done_at") else "")
                for row in tx.campaign_items(CONTENT_ROWS)]
        return Table("Rencana kampanye", ("Kampanye", "Minggu mulai", "No", "Produk", "Saluran", "Momen", "Tema",
                                          "Pembuka", "Dibuat"), rows,
                     note="Tombol 📣 dan 🖼️: ketik kampanye K-3 (nomornya) di kotak bawah. Rencana baru: ➕ Tambah.")

    @staticmethod
    def _gambar(tx):
        """AS3: the pictures made, newest first; `gambar G-3` sends one again."""
        if not tx.images_ready():
            return Table("Gambar produk", (), [], note="Gambar produk belum dipasang di server (migrasi 0040).")
        rows = [(f"G-{row['number']}", f"{row['created_at']:%d-%m-%Y}", row["product_name"], row["style"],
                 row["words"] or "", f"D-{row['draft_number']}" if row.get("draft_number") else "")
                for row in tx.product_images(CONTENT_ROWS)]
        return Table("Gambar produk", ("No", "Tanggal", "Produk", "Gaya", "Tulisan", "Dari draf"), rows,
                     note="Unduh lagi: ketik gambar G-3 (nomornya) di kotak bawah. Buat baru: ➕ Tambah.")

    @staticmethod
    def _konten(tx, posting=False):
        """Pembuat Konten KT3: the kept drafts, newest first; the table's search finds them by any word. Owner
        2026-12-23: a Gambar column (the picture 📤 would send) and, next to Dipakai, 📤 Kirim ke Buffer."""
        if not tx.content_ready():
            return Table("Draf konten", (), [], note="Pembuat Konten belum dipasang di server (migrasi 0039).")
        from core.app.content import LABELS, POST_BUTTON, SENDABLE, WRITERS  # only needed on this page
        from core.app.social_posting import picture_for
        pictures = tx.product_images(CONTENT_ROWS * 5) if tx.images_ready() else []
        rows, actions = [], []
        for row in tx.content_drafts(CONTENT_ROWS):
            body = " ".join(row["draft"].split("\n", 2)[1:2]).strip() if "\n" in row["draft"] else row["draft"]
            picture = picture_for(row, pictures)
            rows.append((f"D-{row['number']}", f"{row['created_at']:%d-%m-%Y}", row["product_name"],
                         LABELS[row["channel"]], WRITERS[row["written_by"]], body[:80],
                         f"ada (G-{picture['number']})" if picture else "belum",
                         f"{row['used_at']:%d-%m-%Y}" if row.get("used_at") else "belum"))
            buttons = (("📄 Buka", f"konten D-{row['number']}"),)
            if posting and not row.get("used_at") and row.get("channel") in SENDABLE:
                buttons += ((POST_BUTTON, f"kirim konten D-{row['number']} ke buffer"),)
            actions.append(buttons)
        return Table("Draf konten", ("No", "Tanggal", "Produk", "Untuk", "Ditulis", "Awal teks", "Gambar",
                                     "Dipakai"), rows, actions=actions,
                     note="📄 Buka: isi lengkap dengan tombol ✅ dan 🖼️. Gambar belum: tekan 🖼️ Buat gambar di "
                          "draf, atau kirim foto dengan keterangan gambar D-3. Kolom cari menemukan kata apa saja.")

    @staticmethod
    def _supplier(tx):
        return Table("Supplier", ("Nama",), [(name,) for _, name in tx.suppliers()])


def one_value(value):
    return " ".join((value or "").replace(";", " ").split())[:40]


def _debt_text(one):
    """K6 (Owner 2026-12-20: "lebih enak dibuat tabel jadi tinggal mengisi"): the chat sentence of one of the
    three Utang forms; the bot then checks it as if typed."""
    kind = one("jenis")
    if kind == "pinjaman":
        if not (one("nama") and one("pokok") and one("angsuran") and one("kali").isdigit()
                and one("tanggal").isdigit()):
            return None, "Isi nama, sisa pokok, angsuran, sisa berapa kali (angka) dan tanggal bayar (1–31)."
        return (f"catat pinjaman {one('nama')} sisa pokok {one('pokok')} angsuran {one('angsuran')} "
                f"sisa {one('kali')} kali tanggal {one('tanggal')}"), None
    if kind == "utang":
        if not one("nama") or not one("jumlah"):
            return None, "Isi nama supplier dan jumlah utang."
        due = _day(one("tempo"))
        return f"catat utang {one('nama')} {one('jumlah')}" + (f" jatuh tempo {due}" if due else ""), None
    if kind == "bayar":
        what, _, name = one("utang").partition("|")
        if what not in ("angsuran", "utang") or not name or not one("dompet"):
            return None, "Pilih utang dan dompet."
        amount = one("jumlah")
        if what == "utang" and not amount:
            return None, "Isi jumlah yang dibayar ke supplier, atau tulis lunas."
        return f"bayar {what} {name}" + (f" {amount}" if amount else "") + f" dari {one('dompet')}", None
    return None, "Isian ini tidak ada."


def _day(value):
    """dd-mm-yyyy of a browser date (yyyy-mm-dd); '' when empty or not a date."""
    try:
        return date.fromisoformat(value).strftime("%d-%m-%Y") if value else ""
    except ValueError:
        return ""


def _open(row):
    return row["paid"] < row["total"] or row["delivered"] < row["ordered"]
