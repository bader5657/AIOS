"""Thin Telegram transport for gambar produk (Digital Asset Generator AS1–AS3, docs/business/aset_digital.md).

On with barang masuk (the same database role); answers "belum dipasang" until migration 0040. A photo with the
caption `gambar <produk> …` (also uploaded on the web) is made into two pictures sent back as files; the
🖼️ Buat gambar button under a content draft does the same from the product's newest photo. Code only, no AI.
"""
import asyncio
import os

from core.adapters.image_render import catalog_check, make_all, make_catalog
from core.adapters.telegram.business_members import FAILURE, _deliver
from core.adapters.telegram.goods_receipt import _picture
from core.app.business_members import Reply
from core.app.customer_registration import Actor
from core.app.goods_export import Document
from core.app.product_images import CATALOG_PRESS, PRESS, ImageMaker, command_kind

MAX_PHOTO_BYTES = 20 * 1024 * 1024
MAKING = "⏳ Membuat gambar (beberapa detik)…"
TOO_LARGE = "Foto terlalu besar (paling besar 20 MB)."


def configured_product_images():
    if os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") != "1":
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    from core.adapters.background_removal import shared
    from core.adapters.telegram.content import content_models
    return ImageMaker(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")),
                      make_all, remove=shared(), writers=content_models(), catalog_render=make_catalog,
                      catalog_check=catalog_check)


async def _send_all(bot, replies):
    await _deliver(bot, [reply for reply in replies if isinstance(reply, Reply)])
    for document in (reply for reply in replies if isinstance(reply, Document)):
        try:
            await bot.send_document(document.chat_id, document=document.data, filename=document.filename,
                                    caption=document.caption)
        except Exception:
            await bot.send_message(document.chat_id, "File gambar gagal dikirim. Ketik gambar G-angka untuk "
                                                     "mencoba lagi.", parse_mode=None)


async def handle_product_images(update, maker):
    message = getattr(update, "message", None)
    if message is None:
        return False
    picture = _picture(message)
    text = getattr(message, "caption", None) if picture is not None else getattr(message, "text", None)
    kind = command_kind(text, picture is not None)
    if kind is None:
        return False
    if maker is None:
        await message.reply_text("Gambar produk belum aktif.", parse_mode=None)
        return True
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    photo = None
    if kind[0] == "propose" and chat.type == "private":
        await message.reply_text("⏳ AI sedang menulis usulan keterangan katalog…", parse_mode=None)
    if picture is not None and kind[0] in ("make", "catalog", "draft"):  # KT4-d: `gambar D-3` with its photo
        if (getattr(picture, "file_size", None) or 0) > MAX_PHOTO_BYTES:
            await message.reply_text(TOO_LARGE, parse_mode=None)
            return True
        await message.reply_text(MAKING, parse_mode=None)
        try:
            photo = bytes(await (await picture.get_file()).download_as_bytearray())
        except Exception:
            await message.reply_text(FAILURE, parse_mode=None)
            return True
    try:
        replies = await asyncio.to_thread(maker.handle, actor, text, photo)
    except Exception:
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    await _send_all(message.get_bot(), replies)
    return True


async def handle_product_images_callback(update, maker):
    """AS2: 🖼️ Buat gambar under a content draft; False for any other button."""
    query = getattr(update, "callback_query", None)
    data = getattr(query, "data", None)
    if type(data) is not str or (PRESS.fullmatch(data) is None and CATALOG_PRESS.fullmatch(data) is None):
        return False
    await query.answer()
    message, user = query.message, query.from_user
    chat = getattr(message, "chat", None)
    bot = query.get_bot()
    if maker is None or user is None or chat is None:
        if chat is not None:
            await bot.send_message(chat.id, "Gambar produk belum aktif." if maker is None else "Akses ditolak.",
                                   parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        replies = await asyncio.to_thread(maker.press, actor, data)
    except Exception:
        await bot.send_message(chat.id, FAILURE, parse_mode=None)
        return True
    await _send_all(bot, replies)
    return True
