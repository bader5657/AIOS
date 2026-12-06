"""Thin opt-in Telegram transport for koreksi barang masuk (rencana no 6b)."""
import asyncio
import os

from core.adapters.telegram.business_members import FAILURE, _deliver
from core.app.customer_registration import Actor
from core.app.receipt_correction import CONFIRM, KEEP, PICK, ReceiptCorrection, command_kind

DISABLED = "Koreksi barang masuk belum diaktifkan."


def configured_receipt_correction():
    if (os.environ.get("AIOS_RECEIPT_CORRECTION_ENABLED") != "1"
            or os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") != "1"):
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    # Same database connection and role as goods receipt (see the grant script).
    return ReceiptCorrection(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")))


async def handle_receipt_correction(update, correction):
    message = getattr(update, "message", None)
    if message is None or command_kind(getattr(message, "text", None)) is None:
        return False
    # Business messages never fall through to the generic ingestion/storage path.
    if correction is None:
        await message.reply_text(DISABLED, parse_mode=None)
        return True
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        replies = await asyncio.to_thread(correction.handle, actor, message.text)
    except Exception:
        # Do not disclose database addresses or business data.
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    await _deliver(message.get_bot(), replies)
    return True


async def handle_receipt_correction_callback(update, correction):
    query = getattr(update, "callback_query", None)
    data = getattr(query, "data", None)
    if type(data) is not str or (data != KEEP and PICK.fullmatch(data) is None and CONFIRM.fullmatch(data) is None):
        return False
    await query.answer()
    message, user = query.message, query.from_user
    chat = getattr(message, "chat", None)
    bot = query.get_bot()
    if correction is None or user is None or chat is None:
        if chat is not None:
            await bot.send_message(chat.id, DISABLED if correction is None else "Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        replies = await asyncio.to_thread(correction.press, actor, data)
    except Exception:
        await bot.send_message(chat.id, FAILURE, parse_mode=None)
        return True  # The keyboard stays, so the button can be pressed again.
    await _deliver(bot, replies)
    if PICK.fullmatch(data) is None:
        try:
            await query.edit_message_reply_markup(reply_markup=None)
        except Exception:
            pass  # A stale keyboard is harmless: every press is rechecked.
    return True
