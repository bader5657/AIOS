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
from core.app.content import ContentMaker, command_kind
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
                        content_models())


async def handle_content(update, maker):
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
    if kind[0] == "make" and chat.type == "private":
        await message.reply_text(MAKING, parse_mode=None)
    try:
        replies = await asyncio.to_thread(maker.handle, actor, message.text)
    except Exception:
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    await _deliver(message.get_bot(), [Reply(reply.chat_id, part) for reply in replies for part in pieces(reply.text)])
    return True
