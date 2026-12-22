"""Thin Telegram transport for 🔗 Baca link (Masukan I5, docs/business/baca_link.md).

On with AIOS_LINK_ENABLED=1 and barang masuk (the same database role as 📚 Pengetahuan). The local AI of the Otak
(AIOS_BRAIN_ENABLED=1) summarizes; with AIOS_LINK_CLAUDE_ENABLED=1 and AIOS_ANTHROPIC_API_KEY, Claude goes first
(only the page's text is sent; AIOS_LINK_MODEL may name another model, AIOS_LINK_DAILY_LIMIT caps it).
"""
import asyncio
import os

from core.adapters.telegram.business_members import FAILURE, _deliver
from core.adapters.telegram.content import _daily_limit
from core.adapters.telegram.knowledge import _split
from core.app.customer_registration import Actor
from core.app.link_reader import PRESS, READING, LinkReader, command

DAILY_LIMIT = 30


def link_models():
    """(name, model) pairs: Claude first when the Owner turned it on, then the local AI."""
    models = []
    key = os.environ.get("AIOS_ANTHROPIC_API_KEY")
    if key and os.environ.get("AIOS_LINK_CLAUDE_ENABLED") == "1":
        from core.adapters.claude import DEFAULT_MODEL, ClaudeContentModel
        limit = _daily_limit(os.environ.get("AIOS_LINK_DAILY_LIMIT"))
        models.append(("Claude", ClaudeContentModel(key, os.environ.get("AIOS_LINK_MODEL") or DEFAULT_MODEL,
                                                    DAILY_LIMIT if limit is None else limit)))
    if os.environ.get("AIOS_BRAIN_ENABLED") == "1":
        from core.adapters.ollama_admin_brain import OllamaAdminBrainModel
        models.append(("AI lokal", OllamaAdminBrainModel(
            os.environ.get("AIOS_BRAIN_OLLAMA_URL") or os.environ.get("AIOS_GOODS_RECEIPT_PHOTO_OLLAMA_URL"),
            os.environ.get("AIOS_BRAIN_MODEL"), keep_alive=os.environ.get("AIOS_BRAIN_KEEP_ALIVE"))))
    return models


def configured_link_reader():
    if os.environ.get("AIOS_LINK_ENABLED") != "1" or os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") != "1":
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    from core.adapters.web_link import fetch
    return LinkReader(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")), fetch,
                      link_models())


async def handle_link(update, reader):
    message = getattr(update, "message", None)
    if message is None or command(getattr(message, "text", None)) is None:
        return False
    if reader is None:
        return False  # off: the link goes on to the other handlers as before
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    if chat.type == "private":
        await message.reply_text(READING, parse_mode=None)
    try:
        replies = await asyncio.to_thread(reader.handle, actor, message.text)
    except Exception:
        # Never echo the page, the link's query or an address.
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    await _deliver(message.get_bot(), _split(replies))
    return True


async def handle_link_callback(update, reader):
    """✅ Simpan ke Pengetahuan / 🗑️ Buang; False for any other button."""
    query = getattr(update, "callback_query", None)
    data = getattr(query, "data", None)
    if type(data) is not str or PRESS.fullmatch(data) is None:
        return False
    await query.answer()
    message, user = query.message, query.from_user
    chat = getattr(message, "chat", None)
    bot = query.get_bot()
    if reader is None or user is None or chat is None:
        if chat is not None:
            await bot.send_message(chat.id, "🔗 Baca link belum aktif." if reader is None else "Akses ditolak.",
                                   parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        replies = await asyncio.to_thread(reader.press, actor, data)
    except Exception:
        await bot.send_message(chat.id, FAILURE, parse_mode=None)
        return True  # the buttons stay, so they can be pressed again
    await _deliver(bot, replies)
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass
    return True
