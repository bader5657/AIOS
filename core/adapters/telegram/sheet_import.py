"""Thin Telegram transport for Excel and CSV into records (rencana DK3, docs/business/baca_dokumen.md).

An .xlsx or .csv file captioned `baca produk`, `catat po` or `impor bank` (or answered with one of those)
is downloaded into memory, read on this server by code (core.app.sheet_import) and shown in the same
preview as a photo or PDF, with Simpan. It never reaches an AI or the general file archive.
"""
import asyncio

from core.adapters.telegram.business_members import FAILURE, _deliver
from core.app import document_text
from core.app import sheet_import
from core.app.bca_statement import StatementError
from core.app.customer_registration import Actor
from core.app.finance_import import command_kind as finance_kind
from core.app.goods_receipt_form import MAX_ITEMS
from core.app.goods_receipt_photo import TooManyItems
from core.app.product_photo import MAX_PRODUCTS, rows_from_reading
from core.app.purchase_order_photo import form_from_po_reading

MAX_BYTES = 5 * 1024 * 1024
CAPTIONS = {"baca produk": "produk", "catat po": "po"}
TOO_LARGE = "Berkas terlalu besar (paling besar 5 MB). Pecah dulu menjadi beberapa berkas."
NOT_TABLE = ("Hanya Excel (.xlsx) atau CSV yang bisa dibaca sebagai tabel. Excel model lama (.xls): buka di Excel, "
             "simpan sebagai .xlsx, lalu kirim lagi.")
READING = "Membaca tabel…"
BANK_NOTE = ("ℹ️ Dibaca dari tabel Excel/CSV oleh kode di server ini (tidak ke AI). Pastikan berkas berisi satu "
             "bulan penuh: bulan yang sudah diimpor tidak bisa diimpor lagi.")


def _key(text):
    return " ".join(str(text or "").lower().split())


def _kind(caption):
    key = _key(caption)
    if key in CAPTIONS:
        return CAPTIONS[key]
    if finance_kind(caption) == "start":
        return "bank"
    return None


def _table_file(message):
    document = getattr(message, "document", None)
    if document is None:
        return None
    name = (getattr(document, "file_name", None) or "").lower()
    mime = getattr(document, "mime_type", None) or ""
    if name.endswith((".xlsx", ".csv")) or mime in ("text/csv",
                                                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"):
        return document
    return None


def _source(message):
    """(the file's message, kind, caption) or None."""
    if _table_file(message) is not None:
        caption = getattr(message, "caption", None)
        kind = _kind(caption)
        return (message, kind, caption) if kind else None
    replied = getattr(message, "reply_to_message", None)
    text = getattr(message, "text", None)
    kind = _kind(text)
    if kind and replied is not None and _table_file(replied) is not None:
        return replied, kind, text
    return None


def read(kind, name, data):
    """('produk', rows) | ('po', (form, notes)) | ('bank', (statement, pending)) | ('error', text)."""
    found = document_text.kind_of(name, data)
    if found not in ("excel", "csv"):
        return "error", NOT_TABLE
    try:
        sheets = document_text.sheets_of(found, data)
        if kind == "produk":
            return "produk", rows_from_reading(sheet_import.product_reading(sheets))
        if kind == "po":
            return "po", form_from_po_reading(sheet_import.po_reading(sheets))
        return "bank", sheet_import.bank_statement(sheets)
    except TooManyItems as error:
        most = MAX_PRODUCTS if kind == "produk" else MAX_ITEMS
        return "error", (f"Tabel berisi {error.count} baris; satu kiriman paling banyak {most}. Pecah Excel-nya, "
                         "lalu kirim satu per satu. Tidak ada yang dicatat.")
    except (sheet_import.SheetError, document_text.DocumentError) as error:
        return "error", f"Tabel belum bisa dicatat: {error} Tidak ada yang dicatat."
    except StatementError as error:
        return "error", (f"❌ Mutasi tidak diimpor: {error}.\nKirim mutasi satu bulan dengan kolom Tanggal, Keterangan, "
                         "Debet/Kredit, dan Saldo. Tidak ada yang dicatat.")
    except ValueError:
        return "error", ("Tabel belum bisa dicatat: ada baris yang ukuran, jumlah, atau namanya tidak terbaca. "
                         "Tidak ada yang dicatat.")


async def handle_sheet_import(update, products, orders, finance):
    """True when an Excel/CSV file with a record caption was taken (answered or refused)."""
    message = getattr(update, "message", None)
    if message is None:
        return False
    found = _source(message)
    if found is None:
        return False
    source, kind, caption = found
    service = {"produk": products, "po": orders, "bank": finance}[kind]
    if service is None:
        await message.reply_text("Fitur ini belum aktif.", parse_mode=None)
        return True
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        if kind == "bank":
            refusal = await asyncio.to_thread(service.authorized, actor)
            if refusal:
                await message.reply_text(refusal, parse_mode=None)
                return True
        elif not await asyncio.to_thread(service.authorized, actor):
            await message.reply_text("Hanya Owner dan Admin yang bisa mencatat dari tabel.", parse_mode=None)
            return True
        document = _table_file(source)
        if (getattr(document, "file_size", None) or 0) > MAX_BYTES:
            await message.reply_text(TOO_LARGE, parse_mode=None)
            return True
        await message.reply_text(READING, parse_mode=None)
        file = await document.get_file()
        data = bytes(await file.download_as_bytearray())
        if len(data) > MAX_BYTES:
            await message.reply_text(TOO_LARGE, parse_mode=None)
            return True
        outcome, value = await asyncio.to_thread(read, kind, getattr(document, "file_name", None), data)
        del data
        if outcome == "error":
            await message.reply_text(value, parse_mode=None)
            return True
        if outcome == "produk":
            replies = await asyncio.to_thread(service.prepare_photo, actor, value, "Excel")
        elif outcome == "po":
            form, notes = value
            await message.reply_text(
                "📄 Hasil baca tabel PO (oleh kode, tidak ke AI). Periksa dulu, terutama harga dan DP.\n\n" + form
                + "\n\n✏️ Kalau ada yang salah: salin teks mulai dari \"PO pembelian:\", perbaiki, lalu kirim.",
                parse_mode=None)
            replies = await asyncio.to_thread(service.prepare_read, actor, message.message_id, form, notes)
        else:
            statement, pending = value
            await message.reply_text(BANK_NOTE + (f"\n{pending} transaksi PEND (belum dibukukan bank) tidak ikut."
                                                  if pending else ""), parse_mode=None)
            replies = await asyncio.to_thread(service.preview, actor, b"", caption, statement)
    except Exception:
        # Never echo the file's figures or a database address.
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    await _deliver(message.get_bot(), replies)
    return True
