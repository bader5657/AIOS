"""Thin opt-in Telegram transport for riwayat / ubah / hapus produksi dan beli jadi (rencana M1b)."""
import asyncio
import os

from core.adapters.telegram.business_members import FAILURE, _deliver
from core.adapters.telegram.products import DISABLED, products_enabled
from core.app.customer_registration import Actor
from core.app.stock_records import CONFIRM, KEEP, PICK, StockRecords, command_kind


def configured_stock_records():
    """On with produk (AIOS_PRODUCTS_ENABLED); hapus / ubah answer "belum dipasang" until migration 0033."""
    if not products_enabled():
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    return StockRecords(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")))


async def handle_stock_records(update, records):
    message = getattr(update, "message", None)
    if message is None or command_kind(getattr(message, "text", None)) is None:
        return False
    if records is None:
        await message.reply_text(DISABLED, parse_mode=None)
        return True
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        replies = await asyncio.to_thread(records.handle, actor, message.text)
    except Exception:
        # Do not disclose database addresses or business data.
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    await _deliver(message.get_bot(), replies)
    return True


async def handle_stock_records_callback(update, records):
    query = getattr(update, "callback_query", None)
    data = getattr(query, "data", None)
    if type(data) is not str or (data != KEEP and PICK.fullmatch(data) is None and CONFIRM.fullmatch(data) is None):
        return False
    await query.answer()
    message, user = query.message, query.from_user
    chat = getattr(message, "chat", None)
    bot = query.get_bot()
    if records is None or user is None or chat is None:
        if chat is not None:
            await bot.send_message(chat.id, DISABLED if records is None else "Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        replies = await asyncio.to_thread(records.press, actor, data)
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
