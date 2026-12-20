"""Thin Telegram transport for bukti transfer dari foto (docs/business/keuangan.md).

A photo captioned `bukti transfer` (or a photo answered with it) is read in
the background by the LOCAL AI only: the Ollama reader of the photo readers.
The fast reader (Claude or AI Router) is never used here, whatever
runtime.env says (Owner decisions 2026-12-11 and 2026-12-15: finance photos
stay on this server). The photo is downloaded into memory after the access
check, never archived, never written to the journal, and dropped after
reading.
"""
import asyncio
import os

from core.adapters.telegram.business_members import FAILURE, _deliver
from core.adapters.telegram.goods_receipt import (
    PHOTO_EXECUTOR, PHOTO_TASKS, PHOTO_TOO_LARGE, PHOTO_UNSUPPORTED, PhotoReaders, _has_picture, _picture,
)
from core.app.customer_registration import Actor
from core.app.goods_receipt_photo import MAX_PHOTO_BYTES
from core.app.transfer_proof import (
    TRANSFER_READING_INSTRUCTIONS, TRANSFER_READING_SCHEMA, TransferProofs, command_kind, is_callback,
    is_photo_request,
)

DISABLED = "Keuangan belum aktif."
PHOTO_DISABLED = ("Membaca foto dengan AI lokal belum diaktifkan. Ketik sendiri, mis. "
                  "\"keluar 850rb listrik dari Bank\".")
PHOTO_FAILURE = ("Foto bukti transfer belum bisa dibaca. Coba foto ulang lebih terang dan lurus (atau kirim "
                 "tangkapan layar), atau ketik sendiri: masuk / keluar / bayar P-<nomor>.")
READING = "Membaca bukti transfer dengan AI lokal di server, bisa sampai 10 menit. Tunggu saja, tidak perlu kirim ulang."
REQUEST = "Read this bank transfer receipt."


def configured_transfer_proof(finance, sales=None, memory=None):
    """On with keuangan; AIOS_FINANCE_OWN_NAMES (optional, comma separated) are the Owner's own account
    holder names, so the bot can tell money in from money out. They live in runtime.env only.
    memory: the ChoiceMemory of `ingatan` / `lupa` (memori pilihan); the same one, so its Ya buttons work."""
    if finance is None:
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    names = [name.strip() for name in os.environ.get("AIOS_FINANCE_OWN_NAMES", "").split(",") if name.strip()]
    return TransferProofs(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")),
                          finance, sales, own_names=names, memory=memory)


def local_reader(reader):
    """The local Ollama reader, or None. Never the fast (outside) reader."""
    from core.adapters.ollama_goods_reader import OllamaDeliveryNoteReader
    slow = reader.slow if isinstance(reader, PhotoReaders) else reader
    return slow if isinstance(slow, OllamaDeliveryNoteReader) else None


def _photo_source(message):
    """The photo message to read: captioned with the command, or answered with it."""
    if _has_picture(message):
        return message if is_photo_request(getattr(message, "caption", None)) else None
    replied = getattr(message, "reply_to_message", None)
    if is_photo_request(getattr(message, "text", None)) and replied is not None and _has_picture(replied):
        return replied
    return None


async def handle_transfer_proof(update, service, reader=None):
    message = getattr(update, "message", None)
    if message is None:
        return False
    source = _photo_source(message)
    if source is None and command_kind(getattr(message, "text", None)) is None:
        return False
    # A finance photo never falls through to the general archive or another reader.
    if service is None:
        await message.reply_text(DISABLED, parse_mode=None)
        return True
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    if source is None:
        try:
            replies = await asyncio.to_thread(service.handle, actor, message.text)
        except Exception:
            await message.reply_text(FAILURE, parse_mode=None)
            return True
        await _deliver(message.get_bot(), replies)
        return True
    # Reading takes minutes on CPU; never hold up the serial update queue for it.
    task = asyncio.get_running_loop().create_task(_read_photo(message, source, actor, service, reader))
    PHOTO_TASKS.add(task)
    task.add_done_callback(PHOTO_TASKS.discard)
    return True


async def _read_photo(message, source, actor, service, reader):
    try:
        await _read_photo_steps(message, source, actor, service, reader)
    except Exception:
        pass  # Telegram delivery failed; nothing is saved without a button press.


async def _read_photo_steps(message, source, actor, service, reader):
    try:
        # Owner and Admin only; checked before any download or reading.
        refusal = await asyncio.to_thread(service.authorized, actor)
    except Exception:
        await message.reply_text(FAILURE, parse_mode=None)
        return
    if refusal:
        await message.reply_text(refusal, parse_mode=None)
        return
    local = local_reader(reader)
    if local is None:
        await message.reply_text(PHOTO_DISABLED, parse_mode=None)
        return
    photo = _picture(source)
    if photo is None:
        await message.reply_text(PHOTO_UNSUPPORTED, parse_mode=None)
        return
    if (getattr(photo, "file_size", None) or 0) > MAX_PHOTO_BYTES:
        await message.reply_text(PHOTO_TOO_LARGE, parse_mode=None)
        return
    await message.reply_text(READING, parse_mode=None)
    loop = asyncio.get_running_loop()
    try:
        file = await photo.get_file()
        image = bytes(await file.download_as_bytearray())

        def read():
            return local.read(image, instructions=TRANSFER_READING_INSTRUCTIONS, schema=TRANSFER_READING_SCHEMA,
                              request=REQUEST)

        reading = await loop.run_in_executor(PHOTO_EXECUTOR, read)
        del image
        # Journal only that it happened: never the photo, names or amounts.
        print("Transfer proof: read with local AI", flush=True)
        caption = getattr(source, "caption", None) if source is message else getattr(message, "text", None)
        replies = await asyncio.to_thread(service.prepare, actor, reading, caption)
    except Exception:
        await message.reply_text(PHOTO_FAILURE, parse_mode=None)
        return
    await _deliver(message.get_bot(), replies)


async def handle_transfer_proof_callback(update, service):
    query = getattr(update, "callback_query", None)
    data = getattr(query, "data", None)
    if not is_callback(data):
        return False
    await query.answer()
    message, user = query.message, query.from_user
    chat = getattr(message, "chat", None)
    bot = query.get_bot()
    if service is None or user is None or chat is None:
        if chat is not None:
            await bot.send_message(chat.id, DISABLED if service is None else "Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        replies = await asyncio.to_thread(service.press, actor, data)
    except Exception:
        # Do not disclose database addresses or money data.
        await bot.send_message(chat.id, FAILURE, parse_mode=None)
        return True
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass  # A stale keyboard is harmless: every press is rechecked.
    await _deliver(bot, replies)
    return True
