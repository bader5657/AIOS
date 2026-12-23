"""Thin Telegram transport for Pembuat Konten KT1 (docs/business/pembuat_konten.md).

On with barang masuk (the same database role); answers "belum dipasang" until migration 0039. The best Claude
model writes when AIOS_ANTHROPIC_API_KEY is set (AIOS_CONTENT_MODEL may name another); the local AI of the Otak
(AIOS_BRAIN_ENABLED=1) writes when Claude does not answer. Only product name, size and "ready" go to the AI.
"""
import asyncio
import os

from core.adapters.telegram.business_members import FAILURE, _deliver
from core.adapters.telegram.monthly_advice import pieces
from core.app.business_members import Reply
from core.app.content import PRESS, ContentMaker, command_kind
from core.app.social_posting import NO_BUFFER, PRESS as POST_PRESS, SocialPoster
from core.app.customer_registration import Actor

MAKING = "⏳ Menulis draf konten dengan AI (bisa 1–3 menit)…"


def _daily_limit(value):
    try:
        return max(0, int(value)) if value else None
    except ValueError:
        return None


def content_models():
    """(name, model) pairs: Claude first when a key is set, then the local AI."""
    models = []
    key = os.environ.get("AIOS_ANTHROPIC_API_KEY")
    if key:
        from core.adapters.claude import ClaudeContentModel
        models.append(("Claude", ClaudeContentModel(key, os.environ.get("AIOS_CONTENT_MODEL"),
                                                    _daily_limit(os.environ.get("AIOS_CONTENT_DAILY_LIMIT")))))
    if os.environ.get("AIOS_BRAIN_ENABLED") == "1":
        from core.adapters.ollama_admin_brain import OllamaAdminBrainModel
        models.append(("AI lokal", OllamaAdminBrainModel(
            os.environ.get("AIOS_BRAIN_OLLAMA_URL") or os.environ.get("AIOS_GOODS_RECEIPT_PHOTO_OLLAMA_URL"),
            os.environ.get("AIOS_BRAIN_MODEL"), keep_alive=os.environ.get("AIOS_BRAIN_KEEP_ALIVE"))))
    return models


def configured_content():
    if os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") != "1":
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    return ContentMaker(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")),
                        content_models(), posting=bool(os.environ.get("AIOS_BUFFER_API_KEY")))


def configured_poster():
    """KT4: the 📤 Kirim ke Buffer button's handler, when AIOS_BUFFER_API_KEY is set (and barang masuk is on)."""
    if os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") != "1" or not os.environ.get("AIOS_BUFFER_API_KEY"):
        return None
    from core.adapters.buffer import configured
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    return SocialPoster(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")),
                        configured(os.environ))


async def handle_content(update, maker, poster=None):
    message = getattr(update, "message", None)
    kind = command_kind(getattr(message, "text", None)) if message is not None else None
    if kind is None:
        return False
    if maker is None:
        await message.reply_text("Pembuat Konten belum aktif.", parse_mode=None)
        return True
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    if kind[0] == "post":  # KT4: `kirim konten D-3 ke buffer`, the same as pressing 📤 (the web table's button)
        if poster is None:
            await message.reply_text(NO_BUFFER, parse_mode=None)
            return True
        try:
            replies = await asyncio.to_thread(poster.press, actor, f"kt:b:{kind[1]}")
        except Exception:
            await message.reply_text(FAILURE, parse_mode=None)
            return True
        await _deliver(message.get_bot(), replies)
        return True
    if kind[0] == "make" and chat.type == "private":
        await message.reply_text(MAKING, parse_mode=None)
    try:
        replies = await asyncio.to_thread(maker.handle, actor, message.text)
    except Exception:
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    await _deliver(message.get_bot(), _split(replies))
    return True


def _split(replies):
    """Long drafts in parts Telegram accepts; a reply's buttons stay under its last part."""
    out = []
    for reply in replies:
        parts = pieces(reply.text)
        out += [Reply(reply.chat_id, part, reply.buttons if number == len(parts) - 1 else ())
                for number, part in enumerate(parts)]
    return out


async def handle_content_callback(update, maker, poster=None):
    """KT3: the ✅ Tandai sudah dipakai button; KT4: 📤 Kirim ke Buffer; False for any other button."""
    query = getattr(update, "callback_query", None)
    data = getattr(query, "data", None)
    if type(data) is not str or (PRESS.fullmatch(data) is None and POST_PRESS.fullmatch(data) is None):
        return False
    posting = POST_PRESS.fullmatch(data) is not None
    if posting:
        maker = poster
    await query.answer()
    message, user = query.message, query.from_user
    chat = getattr(message, "chat", None)
    bot = query.get_bot()
    if maker is None or user is None or chat is None:
        if chat is not None:
            idle = NO_BUFFER if posting else "Pembuat Konten belum aktif."
            await bot.send_message(chat.id, idle if maker is None else "Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        replies = await asyncio.to_thread(maker.press, actor, data)
    except Exception:
        await bot.send_message(chat.id, FAILURE, parse_mode=None)
        return True  # the button stays, so it can be pressed again
    await _deliver(bot, replies)
    if posting and not any(reply.text.startswith("📤") for reply in replies):
        return True  # not sent: the buttons stay, so it can be pressed again
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass  # the message is too old to edit; the mark is saved
    return True
