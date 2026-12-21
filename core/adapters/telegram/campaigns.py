"""Thin Telegram transport for the Creative Agent CR1 (docs/business/creative_agent.md).

On with barang masuk (the same database role); answers "belum dipasang" until migration 0041. The same writers
as Pembuat Konten: the best Claude model, the local AI when Claude does not answer. A 📣 button under a plan runs
Pembuat Konten (KT1) for its item, a 🖼️ button runs Pembuat Gambar (AS1, white background).
"""
import asyncio
import os

from core.adapters.telegram.business_members import FAILURE, _deliver
from core.adapters.telegram.content import MAKING as WRITING, _split, content_models
from core.adapters.telegram.product_images import _send_all
from core.app.campaigns import PRESS, CampaignMaker, command_kind
from core.app.customer_registration import Actor

MAKING = "⏳ Menyusun rencana kampanye dengan AI (bisa 1–3 menit)…"
DRAWING = "⏳ Membuat gambar (latar putih)…"


def configured_campaigns():
    if os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") != "1":
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    return CampaignMaker(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")),
                         content_models())


async def handle_campaigns(update, maker):
    message = getattr(update, "message", None)
    kind = command_kind(getattr(message, "text", None)) if message is not None else None
    if kind is None:
        return False
    if maker is None:
        await message.reply_text("Rencana kampanye belum aktif.", parse_mode=None)
        return True
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    if kind[0] == "make" and chat.type == "private":
        await message.reply_text(MAKING, parse_mode=None)
    try:
        replies = await asyncio.to_thread(maker.handle, actor, message.text)
    except Exception:
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    await _deliver(message.get_bot(), _split(replies))
    return True


async def handle_campaign_callback(update, maker, writer, images):
    """📣 and 🖼️ under a plan; False for any other button. `writer` is the ContentMaker, `images` the
    ImageMaker (None when off)."""
    query = getattr(update, "callback_query", None)
    data = getattr(query, "data", None)
    if type(data) is not str or PRESS.fullmatch(data) is None:
        return False
    await query.answer()
    message, user = query.message, query.from_user
    chat = getattr(message, "chat", None)
    bot = query.get_bot()
    if maker is None or user is None or chat is None:
        if chat is not None:
            await bot.send_message(chat.id, "Rencana kampanye belum aktif." if maker is None else "Akses ditolak.",
                                   parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        found = await asyncio.to_thread(maker.press, actor, data)
        if isinstance(found, list):
            await _deliver(bot, found)
            return True
        kind, command = found
        if kind == "content":
            if writer is None:
                await bot.send_message(chat.id, "Pembuat Konten belum aktif.", parse_mode=None)
                return True
            await bot.send_message(chat.id, WRITING, parse_mode=None)
            await _deliver(bot, _split(await asyncio.to_thread(writer.handle, actor, command)))
        else:
            if images is None:
                await bot.send_message(chat.id, "Gambar produk belum aktif.", parse_mode=None)
                return True
            await bot.send_message(chat.id, DRAWING, parse_mode=None)
            await _send_all(bot, await asyncio.to_thread(images.handle, actor, command))
    except Exception:
        await bot.send_message(chat.id, FAILURE, parse_mode=None)
    return True  # the buttons stay, so an item can be made again
