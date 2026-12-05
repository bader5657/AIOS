"""Thin opt-in Telegram transport for the supplier list (rencana no 4)."""
import asyncio
import os

from core.adapters.telegram.business_members import FAILURE, _deliver
from core.app.customer_registration import Actor
from core.app.suppliers import CALLBACK, Suppliers, command_kind

DISABLED = "Daftar supplier belum diaktifkan."


def suppliers_enabled():
    return os.environ.get("AIOS_SUPPLIERS_ENABLED") == "1"


def configured_suppliers():
    if not suppliers_enabled() or os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") != "1":
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    # Same database connection and role as goods receipt (see the grant script).
    return Suppliers(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")))


async def handle_suppliers(update, suppliers):
    message = getattr(update, "message", None)
    if message is None or command_kind(getattr(message, "text", None)) is None:
        return False
    # Business messages never fall through to the generic ingestion/storage path.
    if suppliers is None:
        await message.reply_text(DISABLED, parse_mode=None)
        return True
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        replies = await asyncio.to_thread(suppliers.handle, actor, message.text)
    except Exception:
        # Do not disclose database addresses or business data.
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    await _deliver(message.get_bot(), replies)
    return True


async def handle_suppliers_callback(update, suppliers):
    query = getattr(update, "callback_query", None)
    data = getattr(query, "data", None)
    if type(data) is not str or CALLBACK.fullmatch(data) is None:
        return False
    await query.answer()
    message, user = query.message, query.from_user
    chat = getattr(message, "chat", None)
    bot = query.get_bot()
    if suppliers is None or user is None or chat is None:
        if chat is not None:
            await bot.send_message(chat.id, DISABLED if suppliers is None else "Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        replies = await asyncio.to_thread(suppliers.decide, actor, data)
    except Exception:
        await bot.send_message(chat.id, FAILURE, parse_mode=None)
        return True  # The keyboard stays, so the press can be repeated.
    if replies is None:
        return False
    await _deliver(bot, replies)
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass  # A stale keyboard is harmless: every press is rechecked.
    return True
