"""Thin opt-in Telegram transport for registering Admin / Karyawan."""
import asyncio
import os

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from core.app.business_members import CALLBACK, BusinessMembers, command_kind
from core.app.customer_registration import Actor

DISABLED = "Pendaftaran pengguna belum diaktifkan."
FAILURE = "Permintaan belum dapat diproses. Coba lagi sebentar lagi."


def configured_members():
    if os.environ.get("AIOS_BUSINESS_MEMBERS_ENABLED") != "1":
        return None
    from core.adapters.postgres_business_members import PostgresBusinessMemberTransactions
    # Same database connection and role as goods receipt (see the grant script).
    return BusinessMembers(PostgresBusinessMemberTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")))


def display_name(user):
    """Telegram's own name for the person; the username tells same names apart."""
    name = " ".join(part for part in (getattr(user, "first_name", None), getattr(user, "last_name", None))
                    if type(part) is str)
    username = getattr(user, "username", None)
    if type(username) is str and username:
        name += f" (@{username})"
    return name


def _markup(buttons):
    if not buttons:
        return None
    return InlineKeyboardMarkup([[InlineKeyboardButton(label, callback_data=data) for label, data in buttons]])


async def _deliver(bot, replies):
    """Send in order. The first reply answers the person who acted; the rest
    are notices to someone else, and a failed notice never undoes the decision."""
    for number, reply in enumerate(replies):
        try:
            await bot.send_message(reply.chat_id, reply.text, reply_markup=_markup(reply.buttons),
                                   parse_mode=None)
        except Exception:
            if number == 0:
                raise


async def handle_members(update, members):
    message = getattr(update, "message", None)
    if message is None or command_kind(getattr(message, "text", None)) is None:
        return False
    # Business messages never fall through to the generic ingestion/storage path.
    if members is None:
        await message.reply_text(DISABLED, parse_mode=None)
        return True
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        replies = await asyncio.to_thread(members.handle, actor, message.text, display_name(user))
    except Exception:
        # Do not disclose database addresses or other people's details.
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    await _deliver(message.get_bot(), replies)
    return True


async def handle_members_callback(update, members):
    query = getattr(update, "callback_query", None)
    data = getattr(query, "data", None)
    if type(data) is not str or CALLBACK.fullmatch(data) is None:
        return False
    await query.answer()
    message, user = query.message, query.from_user
    chat = getattr(message, "chat", None)
    bot = query.get_bot()
    if members is None or user is None or chat is None:
        if chat is not None:
            await bot.send_message(chat.id, DISABLED if members is None else "Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        replies = await asyncio.to_thread(members.decide, actor, data)
    except Exception:
        await bot.send_message(chat.id, FAILURE, parse_mode=None)
        return True  # The keyboard stays, so the Owner can press again.
    await _deliver(bot, replies)
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass  # A stale keyboard is harmless: every press is rechecked.
    return True
