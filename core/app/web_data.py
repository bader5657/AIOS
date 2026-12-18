"""Tabel untuk aplikasi web AIOS (rencana W1b, Owner 2026-12-18: "Aplikasi web penuh";
docs/business/web.md).

Read-only rows for the web's tables, from the same database methods the chat uses. The web is
for the Owner and Admins only (web_login); anything only the Owner may see in the chat (HPP,
laba, keuangan pribadi) is not shown here: those pages keep the chat's own answers.
Changes never go through this module: they are typed into the bot's own handlers.
"""
from datetime import date

from core.app import product_names
from core.app.goods_receipt import _access
from core.app.goods_receipt_form import quantity_text, rupiah
from core.app.product_stock import TITLES, _kodi, form_names, pieces_text

TABLES = ("bahan", "barang", "produk", "pesanan", "pelanggan", "supplier")
KINDS = {"produksi": "PRODUCTION", "beli_jadi": "PURCHASE"}
# Rencana W3: the ➕ Tambah of these pages is a form with columns; what it sends is the chat's own text.
FORM_KEYS = ("pesanan", "bayar", "uang", "pelanggan", "produk")
JOININGS = ("", "lem", "stitching", "langsung")
MATERIAL_ROWS = 6
TEMPOS = ("30 hari", "tunai", "1 bulan", "2 bulan")
METHODS = ("transfer", "tunai")
MONEY_KINDS = ("keluar", "masuk", "pindah")
NOT_READY = "Belum tersedia di server."


class Table:
    def __init__(self, title, columns, rows, numeric=(), note=None):
        self.title, self.columns, self.rows, self.numeric, self.note = title, columns, rows, set(numeric), note


def _count(value):
    return f"{int(value):,}".replace(",", ".")


class WebData:
    def __init__(self, transactions, today=date.today):
        self._transactions = transactions
        self._today = today

    def role(self, user_id):
        with self._transactions() as tx:
            access = _access(tx, user_id)
        return None if access is None else access[0]

    def table(self, key):
        """The Table for one menu, or None when that menu has no table."""
        if key not in TABLES:
            return None
        with self._transactions() as tx:
            return getattr(self, "_" + key)(tx)

    def summary(self):
        """[(label, value, menu key)] for the Ringkasan page."""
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
        return cards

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
            low = [(name, quantity_text(stock, unit), quantity_text(minimum, unit))
                   for _, name, unit, stock, minimum in tx.minimums() if stock <= minimum]
            if low:
                tables.append(Table("🚨 Stok bahan menipis", ("Bahan", "Stok", "Batas"), low, numeric=(1, 2)))
        return tables

    def record_names(self, key):
        """Product names for the Produksi / Beli jadi form, as the chat's form lists them."""
        kind = KINDS[key]
        with self._transactions() as tx:
            if not tx.product_stock_ready():
                return None
            materials = {}
            for line in tx.product_lines():
                materials[line[0]] = materials.get(line[0], 0) + 1
            return form_names(kind, tx.products(), materials)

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
                return {"orders": [(row["number"], f"{row['number']} · {row['customer']} ({row['city']}) · sisa "
                                    f"{rupiah(row['total'] - row['paid'])}") for row in orders]}
            if key == "uang":
                if not tx.finance_ready():
                    return None
                return {"wallets": [row[1] for row in tx.finance_wallets()]}
            if key == "pelanggan":
                return {} if tx.sales_ready() else None
            if key == "produk":
                return {"materials": [row[0] for row in tx.stock()]}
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
        return None, "Isian ini tidak ada."

    # ---- Tables ----
    @staticmethod
    def _bahan(tx):
        rows = [(name, quantity_text(qty, unit)) for name, qty, unit in tx.stock()]
        return Table("Stok bahan", ("Bahan", "Stok"), rows, numeric=(1,))

    @staticmethod
    def _barang(tx):
        if not tx.product_stock_ready():
            return Table("Stok barang jadi", (), [], note=NOT_READY)
        kodi = _kodi(tx)
        rows = [(name, size or "", pieces_text(stock, bundle, product_id in kodi), _count(bundle) if bundle else "")
                for product_id, name, size, stock, bundle in tx.product_stock()]
        return Table("Stok barang jadi", ("Produk", "Ukuran", "Stok", "Isi ikat"), rows, numeric=(2, 3))

    @staticmethod
    def _produk(tx):
        materials = {}
        for line in tx.product_lines():
            materials[line[0]] = materials.get(line[0], 0) + 1
        rows = []
        for product_id, name, size, sale, joining, buy in tx.products():
            kind = "Beli jadi" if product_names.is_purchase(buy, materials.get(product_id, 0)) else "Produksi"
            rows.append((name, size or "", kind, rupiah(sale) if sale is not None else "",
                         rupiah(buy) if buy is not None else "", _count(materials.get(product_id, 0))))
        return Table("Produk", ("Produk", "Ukuran", "Jenis", "Harga jual", "Harga beli", "Bahan"), rows,
                     numeric=(3, 4, 5))

    def _pesanan(self, tx):
        if not tx.sales_ready():
            return Table("Pesanan berjalan", (), [], note=NOT_READY)
        today = self._today()
        rows = []
        for row in tx.sales_summaries(limit=None):
            if not _open(row):
                continue
            due = ""
            if row["tempo_days"] and row["total"] > row["paid"]:
                late = (today - row["order_date"]).days - row["tempo_days"]
                due = f"lewat {late} hari" if late > 0 else ""
            rows.append((row["number"], row["order_date"].strftime("%d-%m-%Y"), f"{row['customer']} ({row['city']})",
                         rupiah(row["total"]), rupiah(row["paid"]), rupiah(max(row["total"] - row["paid"], 0)),
                         f"{_count(row['delivered'])}/{_count(row['ordered'])}", due))
        return Table("Pesanan berjalan", ("Nomor", "Tanggal", "Pelanggan", "Total", "Dibayar", "Sisa", "Dikirim",
                                          "Jatuh tempo"), rows, numeric=(3, 4, 5, 6),
                     note="Pesanan yang belum lunas atau belum terkirim semua.")

    @staticmethod
    def _pelanggan(tx):
        if not tx.sales_ready():
            return Table("Pelanggan", (), [], note=NOT_READY)
        return Table("Pelanggan", ("Nama", "Kota"), [(name, city) for _, name, city in tx.customers()])

    @staticmethod
    def _supplier(tx):
        return Table("Supplier", ("Nama",), [(name,) for _, name in tx.suppliers()])


def one_value(value):
    return " ".join((value or "").replace(";", " ").split())[:40]


def _day(value):
    """dd-mm-yyyy of a browser date (yyyy-mm-dd); '' when empty or not a date."""
    try:
        return date.fromisoformat(value).strftime("%d-%m-%Y") if value else ""
    except ValueError:
        return ""


def _open(row):
    return row["paid"] < row["total"] or row["delivered"] < row["ordered"]
