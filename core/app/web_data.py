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
                open_orders = [row for row in tx.sales_summaries(limit=None) if _open(row)]
                debt = sum(max(row["total"] - row["paid"], 0) for row in open_orders)
                cards += [("Pesanan berjalan", _count(len(open_orders)), "pesanan"),
                          ("Piutang", rupiah(debt), "bayar"),
                          ("Pelanggan", _count(len(tx.customers())), "pelanggan")]
            cards.append(("Supplier", _count(len(tx.suppliers())), "supplier"))
        return cards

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


def _open(row):
    return row["paid"] < row["total"] or row["delivered"] < row["ordered"]
