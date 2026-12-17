"""Thin Telegram transport for keuangan: dompet dan catatan uang (rencana K1-a)."""
import asyncio
import os

from core.adapters.telegram.business_members import FAILURE, _deliver
from core.app.customer_registration import Actor
from core.app.finance import BUTTONS, ENTRY_PICK, KEEP, WALLET_PICK, Finance, command_kind


def configured_finance():
    """On with barang masuk (the same database role); answers "belum dipasang" until migration 0028."""
    if os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") != "1":
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    return Finance(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")))


async def handle_finance(update, finance):
    message = getattr(update, "message", None)
    if message is None or command_kind(getattr(message, "text", None)) is None:
        return False
    if finance is None:
        await message.reply_text("Keuangan belum aktif.", parse_mode=None)
        return True
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        replies = await asyncio.to_thread(finance.handle, actor, message.text)
    except Exception:
        # Do not disclose database addresses or money data.
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    await _deliver(message.get_bot(), replies)
    return True


async def handle_finance_callback(update, finance):
    """The 💰 Keuangan menu buttons (rencana M1b-4); False for any other button."""
    query = getattr(update, "callback_query", None)
    data = getattr(query, "data", None)
    if type(data) is not str or (data != KEEP and not any(pattern.fullmatch(data) for pattern in BUTTONS)):
        return False
    await query.answer()
    message, user = query.message, query.from_user
    chat = getattr(message, "chat", None)
    bot = query.get_bot()
    if finance is None or user is None or chat is None:
        if chat is not None:
            await bot.send_message(chat.id, "Keuangan belum aktif." if finance is None else "Akses ditolak.",
                                   parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        replies = await asyncio.to_thread(finance.press, actor, data)
    except Exception:
        # Do not disclose database addresses or money data.
        await bot.send_message(chat.id, FAILURE, parse_mode=None)
        return True  # The keyboard stays, so the button can be pressed again.
    await _deliver(bot, replies or [])
    if ENTRY_PICK.fullmatch(data) is None and WALLET_PICK.fullmatch(data) is None:
        try:
            await query.edit_message_reply_markup(reply_markup=None)
        except Exception:
            pass  # A stale keyboard is harmless: every press is rechecked.
    return True
