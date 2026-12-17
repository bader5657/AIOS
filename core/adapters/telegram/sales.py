"""Thin opt-in Telegram transport for penjualan (rencana No 10b) and for
reading a photo of a handwritten sales nota (No 10b-3).

A photo captioned `pesanan` / `baca nota` / `jual langsung` (or replied to
with it) is read in the background by the same readers as delivery-note
photos: Claude or AI Router first, the local AI as fallback. The reading becomes the
typed order form; the person checks the preview and presses Simpan.
"""
import asyncio
from datetime import datetime, timedelta, timezone
import os

from core.adapters.telegram.business_members import FAILURE, _deliver
from core.adapters.telegram.choice_memory import recall_then
from core.adapters.telegram.goods_receipt import (
    FAST_EXECUTOR, PHOTO_EXECUTOR, PHOTO_TASKS, PHOTO_TOO_LARGE, PHOTO_UNSUPPORTED, PhotoReaders,
    _alert_owner, _has_picture, _picture, reader_name,
)
from core.adapters.telegram.products import DISABLED, products_enabled
from core.app.customer_registration import Actor
from core.app.goods_export import Document
from core.app.goods_receipt_photo import MAX_PHOTO_BYTES, TooManyItems
from core.app.sales import CANCEL, CONFIRM, HIDE, HIDE_CANCEL, PICK, Sales, command_kind, photo_kind
from core.app.sales_photo import MAX_LINES, SALES_READING_INSTRUCTIONS, SALES_READING_SCHEMA, form_from_sales_reading

PHOTO_DISABLED = "Membaca foto belum diaktifkan. Ketik pesanan untuk cara menulis form."
PHOTO_FAILURE = ("Foto nota belum bisa dibaca. Coba foto ulang lebih terang dan lurus, "
                 "atau ketik form Pesanan: (ketik pesanan untuk contohnya).")
READING_FAST = "Membaca foto nota, biasanya kurang dari 1 menit. Tunggu saja, tidak perlu kirim ulang."
READING_SLOW = "Membaca foto nota, bisa sampai 10 menit. Tunggu saja, tidak perlu kirim ulang."
REQUEST = "Read this sales nota."


def _today():
    return datetime.now(timezone(timedelta(hours=7))).date()  # WIB, as the bot's days


def configured_sales():
    """On with produk (AIOS_PRODUCTS_ENABLED); answers "belum dipasang" until migration 0025.
    AIOS_BUSINESS_NAME and AIOS_BUSINESS_ADDRESS (optional) head a nota PDF (No 10b-4)."""
    if not products_enabled():
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    letterhead = [" ".join(os.environ.get(name, "").split())[:80]
                  for name in ("AIOS_BUSINESS_NAME", "AIOS_BUSINESS_ADDRESS")]
    return Sales(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")),
                 letterhead=letterhead)


def _photo_source(message):
    """(photo message, direct sale?) for a captioned photo or a reply to one; None otherwise."""
    if _has_picture(message):
        direct = photo_kind(getattr(message, "caption", None))
        return None if direct is None else (message, direct)
    replied = getattr(message, "reply_to_message", None)
    direct = photo_kind(getattr(message, "text", None))
    if direct is not None and replied is not None and _has_picture(replied):
        return replied, direct
    return None


def _actor(update, message):
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        return None
    return Actor(user.id, chat.id, chat.type, user.is_bot)


async def handle_sales(update, sales, reader=None, memory=None):
    message = getattr(update, "message", None)
    if message is None:
        return False
    source = _photo_source(message)
    if source is None and command_kind(getattr(message, "text", None)) is None:
        return False
    if sales is None:
        await message.reply_text(DISABLED, parse_mode=None)
        return True
    actor = _actor(update, message)
    if actor is None:
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    if source is not None:
        # Reading can take a while; never hold up the serial update queue for it.
        task = asyncio.get_running_loop().create_task(_read_photo(message, source, actor, sales, reader, memory))
        PHOTO_TASKS.add(task)
        task.add_done_callback(PHOTO_TASKS.discard)
        return True
    try:
        replies = await asyncio.to_thread(sales.handle, actor, message.text)
    except Exception:
        # Do not disclose database addresses or business data.
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    files = [reply for reply in replies if isinstance(reply, Document)]
    await _deliver(message.get_bot(), [reply for reply in replies if not isinstance(reply, Document)])
    for document in files:  # a nota PDF (No 10b-4)
        try:
            await message.get_bot().send_document(document.chat_id, document=document.data,
                                                  filename=document.filename, caption=document.caption)
        except Exception:
            await message.reply_text("File PDF gagal dikirim. Coba lagi nanti.", parse_mode=None)
    return True


async def _read_photo(message, source, actor, sales, reader, memory=None):
    try:
        await _read_photo_steps(message, source, actor, sales, reader, memory)
    except Exception:
        pass  # Telegram delivery failed; nothing was saved without a Simpan press.


async def _read_photo_steps(message, source, actor, sales, reader, memory=None):
    photo_message, direct = source
    if reader is None:
        await message.reply_text(PHOTO_DISABLED, parse_mode=None)
        return
    try:
        allowed = await asyncio.to_thread(sales.authorized, actor)
    except Exception:
        await message.reply_text(FAILURE, parse_mode=None)
        return
    if not allowed:
        await message.reply_text("Akses ditolak.", parse_mode=None)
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
        return chosen.read(image, instructions=SALES_READING_INSTRUCTIONS, schema=SALES_READING_SCHEMA,
                           request=REQUEST)

    try:
        file = await photo.get_file()
        image = bytes(await file.download_as_bytearray())
        result = None
        if fast is not None:
            try:
                result = form_from_sales_reading(await loop.run_in_executor(FAST_EXECUTOR, read_with, fast), direct,
                                                 today=_today())
                print(f"Sales photo: read with {reader_name(fast)}", flush=True)
            except TooManyItems:
                raise
            except Exception as error:
                status = getattr(error, "status", None)
                # Journal only: never the key, the photo or the answer text.
                print(f"Sales photo: {reader_name(fast)} unavailable ({status or type(error).__name__}), "
                      "reading with local AI", flush=True)
                await _alert_owner(message, sales, readers, status, fast)
        if result is None:
            result = form_from_sales_reading(await loop.run_in_executor(PHOTO_EXECUTOR, read_with, slow), direct,
                                             today=_today())
    except TooManyItems as error:
        await message.reply_text(
            f"Nota ini berisi {error.count} barang; satu pesanan maksimal {MAX_LINES} barang. "
            "Tidak ada yang dicatat. Tulis form Pesanan: dibagi dua.", parse_mode=None)
        return
    except Exception:
        await message.reply_text(PHOTO_FAILURE, parse_mode=None)
        return
    form, notes, written = result

    async def preview(form):
        await message.reply_text("📷 Hasil baca foto nota (dibaca AI, periksa dulu terutama jumlah dan harga):",
                                 parse_mode=None)
        try:
            replies = await asyncio.to_thread(sales.prepare_read, actor, form, notes, written)
        except Exception:
            await message.reply_text(FAILURE, parse_mode=None)
            return
        await _deliver(message.get_bot(), replies)

    # Memori pilihan (M2): remembered words are asked about first, [Ya] [Ubah].
    await recall_then(message, actor, memory, form, preview)


async def handle_sales_callback(update, sales):
    query = getattr(update, "callback_query", None)
    data = getattr(query, "data", None)
    if type(data) is not str or not any(p.fullmatch(data) for p in (CONFIRM, CANCEL, PICK, HIDE, HIDE_CANCEL)):
        return False
    await query.answer()
    message, user = query.message, query.from_user
    chat = getattr(message, "chat", None)
    bot = query.get_bot()
    if sales is None or user is None or chat is None:
        if chat is not None:
            await bot.send_message(chat.id, DISABLED if sales is None else "Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        replies = await asyncio.to_thread(sales.press, actor, data)
    except Exception:
        await bot.send_message(chat.id, FAILURE, parse_mode=None)
        return True
    await _deliver(bot, replies)
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass  # A stale keyboard is harmless: a draft is used once.
    return True
