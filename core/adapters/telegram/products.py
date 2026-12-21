"""Thin opt-in Telegram transport for produk dan resep (rencana No 7), and for
reading a photo of a handwritten product list (`baca produk`,
docs/business/baca_produk.md).

A photo captioned `baca produk` (or replied to with it) is read in the
background by the same readers as delivery-note photos: Claude or AI Router
first, the local AI as fallback. The bot shows one form per product and a
preview; only Simpan saves, and only the complete products.
"""
import asyncio
import os

from core.adapters.telegram.business_members import FAILURE, _deliver
from core.adapters.telegram.goods_receipt import (
    FAST_EXECUTOR, PHOTO_EXECUTOR, PHOTO_TASKS, PHOTO_TOO_LARGE, PHOTO_UNSUPPORTED, PhotoReaders,
    _alert_owner, _has_picture, _picture, reader_name,
)
from core.app.customer_registration import Actor
from core.app.goods_receipt_photo import MAX_PHOTO_BYTES, TooManyItems
from core.app.product_photo import (
    MAX_PRODUCTS, PRODUCT_READING_INSTRUCTIONS, PRODUCT_READING_SCHEMA, rows_from_reading,
)
from core.app.products import CANCEL, CONFIRM, Products, command_kind, photo_caption

DISABLED = "Produk belum diaktifkan."
PHOTO_DISABLED = "Membaca foto belum diaktifkan. Ketik produk untuk cara menulis form."
PHOTO_FAILURE = ("Foto daftar produk belum bisa dibaca. Coba foto ulang lebih terang dan lurus, "
                 "atau ketik form Produk: (ketik produk untuk contohnya).\n"
                 "Bila ini foto PO, surat jalan, atau nota, kirim di halaman 📝 PO, 🚚 Barang masuk, atau 🧾 Pesanan: "
                 "di halaman Produk sebuah foto selalu dibaca sebagai daftar produk.")
READING_FAST = "Membaca foto daftar produk, biasanya kurang dari 1 menit. Tunggu saja, tidak perlu kirim ulang."
READING_SLOW = "Membaca foto daftar produk, bisa sampai 10 menit. Tunggu saja, tidak perlu kirim ulang."
REQUEST = "Read this product list."


def products_enabled():
    """Whether runtime.env turns produk on (needs migration 0022 and its grants)."""
    return (os.environ.get("AIOS_PRODUCTS_ENABLED") == "1"
            and os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") == "1")


def configured_products():
    if not products_enabled():
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    # Same database connection and role as goods receipt (see the grant script).
    return Products(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")))


def _photo_source(message):
    """The photo message for a `baca produk` caption or a `baca produk` reply to a photo; None otherwise."""
    if _has_picture(message):
        return message if photo_caption(getattr(message, "caption", None)) else None
    replied = getattr(message, "reply_to_message", None)
    if photo_caption(getattr(message, "text", None)) and replied is not None and _has_picture(replied):
        return replied
    return None


async def handle_products(update, products, reader=None):
    message = getattr(update, "message", None)
    if message is None:
        return False
    source = _photo_source(message)
    if source is None and command_kind(getattr(message, "text", None)) is None:
        return False
    # Business messages never fall through to the generic ingestion/storage path.
    if products is None:
        await message.reply_text(DISABLED, parse_mode=None)
        return True
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    if source is not None:
        # Reading can take a while; never hold up the serial update queue for it.
        task = asyncio.get_running_loop().create_task(_read_photo(message, source, actor, products, reader))
        PHOTO_TASKS.add(task)
        task.add_done_callback(PHOTO_TASKS.discard)
        return True
    try:
        replies = await asyncio.to_thread(products.handle, actor, message.text)
    except Exception:
        # Do not disclose database addresses or business data.
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    await _deliver(message.get_bot(), replies)
    return True


async def _read_photo(message, source, actor, products, reader):
    try:
        await _read_photo_steps(message, source, actor, products, reader)
    except Exception:
        pass  # Telegram delivery failed; nothing was saved without a Simpan press.


async def _read_photo_steps(message, photo_message, actor, products, reader):
    if reader is None:
        await message.reply_text(PHOTO_DISABLED, parse_mode=None)
        return
    try:
        allowed = await asyncio.to_thread(products.authorized, actor)
    except Exception:
        await message.reply_text(FAILURE, parse_mode=None)
        return
    if not allowed:
        await message.reply_text("Hanya Owner dan Admin yang bisa menambah produk dari foto.", parse_mode=None)
        return
    photo = _picture(photo_message)
    if photo is None:
        await message.reply_text(PHOTO_UNSUPPORTED, parse_mode=None)
        return
    if (getattr(photo, "file_size", None) or 0) > MAX_PHOTO_BYTES:
        await message.reply_text(PHOTO_TOO_LARGE, parse_mode=None)
        return
    readers = reader if isinstance(reader, PhotoReaders) else PhotoReaders(reader)
    fast, slow = readers.fast, readers.slow
    await message.reply_text(READING_SLOW if fast is None else READING_FAST, parse_mode=None)
    loop = asyncio.get_running_loop()

    def read_with(chosen):
        return chosen.read(image, instructions=PRODUCT_READING_INSTRUCTIONS, schema=PRODUCT_READING_SCHEMA,
                           request=REQUEST)

    try:
        file = await photo.get_file()
        image = bytes(await file.download_as_bytearray())
        rows = None
        if fast is not None:
            try:
                rows = rows_from_reading(await loop.run_in_executor(FAST_EXECUTOR, read_with, fast))
                print(f"Product photo: read with {reader_name(fast)}", flush=True)
            except TooManyItems:
                raise
            except Exception as error:
                status = getattr(error, "status", None)
                # Journal only: never the key, the photo or the answer text.
                print(f"Product photo: {reader_name(fast)} unavailable ({status or type(error).__name__}), "
                      "reading with local AI", flush=True)
                await _alert_owner(message, products, readers, status, fast)
        if rows is None:
            rows = rows_from_reading(await loop.run_in_executor(PHOTO_EXECUTOR, read_with, slow))
    except TooManyItems as error:
        await message.reply_text(
            f"Foto ini berisi {error.count} produk; paling banyak {MAX_PRODUCTS} sekali baca. "
            "Tidak ada yang dicatat. Foto dibagi dua, lalu kirim lagi.", parse_mode=None)
        return
    except Exception:
        await message.reply_text(PHOTO_FAILURE, parse_mode=None)
        return
    await message.reply_text("📷 Hasil baca foto daftar produk (dibaca AI, periksa dulu nama, ukuran dan lembar):",
                             parse_mode=None)
    try:
        replies = await asyncio.to_thread(products.prepare_photo, actor, rows)
    except Exception:
        await message.reply_text(FAILURE, parse_mode=None)
        return
    await _deliver(message.get_bot(), replies)


async def handle_products_callback(update, products):
    query = getattr(update, "callback_query", None)
    data = getattr(query, "data", None)
    if type(data) is not str or not (CONFIRM.fullmatch(data) or CANCEL.fullmatch(data)):
        return False
    await query.answer()
    message, user = query.message, query.from_user
    chat = getattr(message, "chat", None)
    bot = query.get_bot()
    if products is None or user is None or chat is None:
        if chat is not None:
            await bot.send_message(chat.id, DISABLED if products is None else "Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        replies = await asyncio.to_thread(products.press, actor, data)
    except Exception:
        await bot.send_message(chat.id, FAILURE, parse_mode=None)
        return True
    await _deliver(bot, replies)
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass  # A stale keyboard is harmless: a draft is used once.
    return True
