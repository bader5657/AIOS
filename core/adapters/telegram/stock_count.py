"""Thin opt-in Telegram transport for sisa bahan (rencana no 5)."""
import asyncio
import os

from core.adapters.telegram.business_members import FAILURE, _deliver
from core.app.customer_registration import Actor
from core.app.stock_count import CANCEL_BUTTON, CONFIRM, StockCount, input_kind

DISABLED = "Laporan sisa bahan belum diaktifkan."


def configured_stock_count():
    if os.environ.get("AIOS_STOCK_COUNT_ENABLED") != "1" or os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") != "1":
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    # Same database connection and role as goods receipt (see the grant script).
    return StockCount(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")),
                      minimums=os.environ.get("AIOS_STOCK_MINIMUMS_ENABLED") == "1",
                      # Stok barang jadi (No 10a) joins the form with produk on, once 0024 is applied.
                      products=os.environ.get("AIOS_PRODUCTS_ENABLED") == "1")


async def handle_stock_count(update, counts):
    message = getattr(update, "message", None)
    if message is None or input_kind(getattr(message, "text", None)) is None:
        return False
    # Business messages never fall through to the generic ingestion/storage path.
    if counts is None:
        await message.reply_text(DISABLED, parse_mode=None)
        return True
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        replies = await asyncio.to_thread(counts.handle, actor, message.message_id, message.text)
    except Exception:
        # Do not disclose database addresses or business data.
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    await _deliver(message.get_bot(), replies)
    return True


async def handle_stock_count_edit(update, counts):
    """An edited form cancels its pending preview; False if it made none."""
    edited = getattr(update, "edited_message", None)
    user, chat = update.effective_user, update.effective_chat
    if edited is None or counts is None or user is None or chat is None:
        return False
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        replies = await asyncio.to_thread(counts.invalidate_edit, actor, edited.message_id)
    except Exception:
        return False  # Other edit handling continues; Simpan rechecks the stock anyway.
    if not replies:
        return False
    await _deliver(edited.get_bot(), replies)
    return True


async def handle_stock_count_callback(update, counts):
    query = getattr(update, "callback_query", None)
    data = getattr(query, "data", None)
    if type(data) is not str or (CANCEL_BUTTON.fullmatch(data) is None and CONFIRM.fullmatch(data) is None):
        return False
    await query.answer()
    message, user = query.message, query.from_user
    chat = getattr(message, "chat", None)
    bot = query.get_bot()
    if counts is None or user is None or chat is None:
        if chat is not None:
            await bot.send_message(chat.id, DISABLED if counts is None else "Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        replies = await asyncio.to_thread(counts.press, actor, data)
    except Exception:
        await bot.send_message(chat.id, FAILURE, parse_mode=None)
        return True  # The keyboard stays, so Simpan can be pressed again.
    await _deliver(bot, replies)
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass  # A stale keyboard is harmless: every press is rechecked.
    return True
