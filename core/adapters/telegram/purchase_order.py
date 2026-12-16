"""Thin opt-in Telegram transport for PO pembelian (rencana 8b).

A photo captioned `catat po` (or replied to with it) is read in the
background by the same readers as delivery-note photos: Claude or AI Router
first, the local AI as fallback. The reading becomes the typed PO form; the person
checks the preview and presses Simpan.
"""
import asyncio
import os

from core.adapters.telegram.business_members import FAILURE, _deliver
from core.adapters.telegram.choice_memory import recall_then
from core.adapters.telegram.goods_receipt import (
    FAST_EXECUTOR, PHOTO_EXECUTOR, PHOTO_TASKS, PHOTO_TOO_LARGE, PHOTO_UNSUPPORTED, PhotoReaders,
    _alert_owner, _has_picture, _picture, reader_name,
)
from core.app.customer_registration import Actor
from core.app.goods_receipt_form import MAX_ITEMS
from core.app.goods_receipt_photo import MAX_PHOTO_BYTES, TooManyItems
from core.app.purchase_order import (
    CANCEL_BUTTON, CANCEL_ORDER, CONFIRM, KEEP, PICK, PurchaseOrder, input_kind,
)
from core.app.purchase_order_photo import PO_READING_INSTRUCTIONS, PO_READING_SCHEMA, form_from_po_reading

DISABLED = "Pencatatan PO belum diaktifkan."
PHOTO_DISABLED = "Membaca foto belum diaktifkan. Ketik: catat po, lalu isi form."
PHOTO_FAILURE = ("Foto PO belum bisa dibaca. Coba foto ulang lebih terang dan lurus, "
                 "atau ketik: catat po, lalu isi form.")
READING_FAST = "Membaca foto PO, biasanya kurang dari 1 menit. Tunggu saja, tidak perlu kirim ulang."
READING_SLOW = "Membaca foto PO, bisa sampai 10 menit. Tunggu saja, tidak perlu kirim ulang."
REQUEST = "Read this purchase order."


def configured_purchase_order():
    if os.environ.get("AIOS_PURCHASE_ORDERS_ENABLED") != "1" or os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") != "1":
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    # Same database connection and role as goods receipt (see the grant script).
    return PurchaseOrder(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")))


def _photo_source(message, kind):
    """The photo to read: captioned `catat po`, or replied to with it."""
    if _has_picture(message) and input_kind(getattr(message, "caption", None)) == "start":
        return message
    replied = getattr(message, "reply_to_message", None)
    if kind == "start" and replied is not None and _has_picture(replied):
        return replied
    return None


def _actor(update, message):
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        return None
    return Actor(user.id, chat.id, chat.type, user.is_bot)


async def handle_purchase_order(update, orders, reader=None, memory=None):
    message = getattr(update, "message", None)
    if message is None:
        return False
    kind = input_kind(getattr(message, "text", None))
    source = _photo_source(message, kind)
    if kind is None and source is None:
        return False
    # Business messages never fall through to the generic ingestion/storage path.
    if orders is None:
        await message.reply_text(DISABLED, parse_mode=None)
        return True
    actor = _actor(update, message)
    if actor is None:
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    if source is not None:
        # Reading can take a while; never hold up the serial update queue for it.
        task = asyncio.get_running_loop().create_task(_read_photo(message, source, actor, orders, reader, memory))
        PHOTO_TASKS.add(task)
        task.add_done_callback(PHOTO_TASKS.discard)
        return True
    try:
        replies = await asyncio.to_thread(orders.handle, actor, message.message_id, message.text)
    except Exception:
        # Do not disclose database addresses or business data.
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    await _deliver(message.get_bot(), replies)
    return True


async def _read_photo(message, source, actor, orders, reader, memory=None):
    try:
        await _read_photo_steps(message, source, actor, orders, reader, memory)
    except Exception:
        pass  # Telegram delivery failed; nothing was saved without a Simpan press.


async def _read_photo_steps(message, source, actor, orders, reader, memory=None):
    if reader is None:
        await message.reply_text(PHOTO_DISABLED, parse_mode=None)
        return
    try:
        allowed = await asyncio.to_thread(orders.authorized, actor)
    except Exception:
        await message.reply_text(FAILURE, parse_mode=None)
        return
    if not allowed:
        await message.reply_text("PO hanya dicatat oleh Owner dan Admin.", parse_mode=None)
        return
    photo = _picture(source)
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
        return chosen.read(image, instructions=PO_READING_INSTRUCTIONS, schema=PO_READING_SCHEMA,
                           request=REQUEST)

    try:
        file = await photo.get_file()
        image = bytes(await file.download_as_bytearray())
        form = None
        if fast is not None:
            try:
                form, notes = form_from_po_reading(await loop.run_in_executor(FAST_EXECUTOR, read_with, fast))
                print(f"PO photo: read with {reader_name(fast)}", flush=True)
            except TooManyItems:
                raise
            except Exception as error:
                form = None
                status = getattr(error, "status", None)
                # Journal only: never the key, the photo or the answer text.
                print(f"PO photo: {reader_name(fast)} unavailable ({status or type(error).__name__}), "
                      "reading with local AI", flush=True)
                await _alert_owner(message, orders, readers, status, fast)
        if form is None:
            form, notes = form_from_po_reading(await loop.run_in_executor(PHOTO_EXECUTOR, read_with, slow))
    except TooManyItems as error:
        await message.reply_text(
            f"PO ini berisi {error.count} barang; satu catatan maksimal {MAX_ITEMS} barang. "
            "Tidak ada yang dicatat. Ketik: catat po, lalu isi form dibagi dua.", parse_mode=None)
        return
    except Exception:
        await message.reply_text(PHOTO_FAILURE, parse_mode=None)
        return

    async def preview(form):
        await message.reply_text(
            "📷 Hasil baca foto PO\nDibaca AI: periksa dulu, terutama harga dan DP.\n\n" + form
            + "\n\n✏️ Kalau ada yang salah: salin teks mulai dari \"PO pembelian:\", perbaiki, lalu kirim.",
            parse_mode=None)
        try:
            replies = await asyncio.to_thread(orders.prepare_read, actor, message.message_id, form, notes)
        except Exception:
            await message.reply_text(FAILURE, parse_mode=None)
            return
        await _deliver(message.get_bot(), replies)

    # Memori pilihan (M2): remembered words are asked about first, [Ya] [Ubah].
    await recall_then(message, actor, memory, form, preview)


async def handle_purchase_order_edit(update, orders):
    """An edited form cancels its pending preview; False if it made none."""
    edited = getattr(update, "edited_message", None)
    user, chat = update.effective_user, update.effective_chat
    if edited is None or orders is None or user is None or chat is None:
        return False
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        replies = await asyncio.to_thread(orders.invalidate_edit, actor, edited.message_id)
    except Exception:
        return False  # A stale preview is rechecked on Simpan anyway.
    if not replies:
        return False
    await _deliver(edited.get_bot(), replies)
    return True


async def handle_purchase_order_callback(update, orders):
    query = getattr(update, "callback_query", None)
    data = getattr(query, "data", None)
    if type(data) is not str or (data != KEEP and not any(
            pattern.fullmatch(data) for pattern in (CANCEL_BUTTON, CONFIRM, PICK, CANCEL_ORDER))):
        return False
    await query.answer()
    message, user = query.message, query.from_user
    chat = getattr(message, "chat", None)
    bot = query.get_bot()
    if orders is None or user is None or chat is None:
        if chat is not None:
            await bot.send_message(chat.id, DISABLED if orders is None else "Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        replies = await asyncio.to_thread(orders.press, actor, data)
    except Exception:
        await bot.send_message(chat.id, FAILURE, parse_mode=None)
        return True  # The keyboard stays, so Simpan can be pressed again.
    await _deliver(bot, replies)
    if PICK.fullmatch(data) is None:  # the list stays, so another PO can be picked
        try:
            await query.edit_message_reply_markup(reply_markup=None)
        except Exception:
            pass  # A stale keyboard is harmless: every press is rechecked.
    return True
