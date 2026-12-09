"""Thin opt-in Telegram transport for batas stok (rencana F1)."""
import asyncio
import os

from core.adapters.telegram.business_members import FAILURE, _deliver
from core.app.customer_registration import Actor
from core.app.stock_minimums import StockMinimums, command_kind

DISABLED = "Batas stok belum diaktifkan."


def minimums_enabled():
    """Whether runtime.env turns stok menipis on (needs migration 0017 and its grants)."""
    return (os.environ.get("AIOS_STOCK_MINIMUMS_ENABLED") == "1"
            and os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") == "1")


def configured_stock_minimums():
    if not minimums_enabled():
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    # Same database connection and role as goods receipt (see the grant script).
    return StockMinimums(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")))


async def handle_stock_minimums(update, minimums):
    message = getattr(update, "message", None)
    if message is None or command_kind(getattr(message, "text", None)) is None:
        return False
    # Business messages never fall through to the generic ingestion/storage path.
    if minimums is None:
        await message.reply_text(DISABLED, parse_mode=None)
        return True
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        replies = await asyncio.to_thread(minimums.handle, actor, message.text)
    except Exception:
        # Do not disclose database addresses or business data.
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    await _deliver(message.get_bot(), replies)
    return True
