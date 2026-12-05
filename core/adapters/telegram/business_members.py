"""Thin opt-in Telegram transport for registering Admin / Karyawan."""
import asyncio
import os

from telegram import ForceReply, InlineKeyboardButton, InlineKeyboardMarkup

from core.app.business_members import CALLBACK, BusinessMembers, command_kind
from core.app.customer_registration import Actor

DISABLED = "Pendaftaran pengguna belum diaktifkan."
# Telegram asks bots to send at most about one message per second to a chat.
PACE_SECONDS = 1.1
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


def _markup(buttons, force_reply=False):
    if force_reply:
        return ForceReply(selective=True)
    if not buttons:
        return None
    rows = buttons if isinstance(buttons[0][0], tuple) else (buttons,)
    return InlineKeyboardMarkup([[InlineKeyboardButton(label, callback_data=data) for label, data in row]
                                 for row in rows])


async def _deliver(bot, replies):
    """Send in order, paced per chat. The first reply answers the person who
    acted; a failed later message never undoes the committed decision."""
    for number, reply in enumerate(replies):
        if number and reply.chat_id == replies[number - 1].chat_id:
            await asyncio.sleep(PACE_SECONDS)
        try:
            await _send(bot, reply)
        except Exception:
            if number == 0:
                raise


async def _send(bot, reply):
    try:
        await bot.send_message(reply.chat_id, reply.text, reply_markup=_markup(reply.buttons, reply.force_reply), parse_mode=None)
    except Exception as error:
        # Telegram's "too many requests" says how long to wait; retry once.
        wait = getattr(error, "retry_after", None)
        if not isinstance(wait, (int, float)) or isinstance(wait, bool) or not 0 <= wait <= 60:
            raise
        await asyncio.sleep(wait)
        await bot.send_message(reply.chat_id, reply.text, reply_markup=_markup(reply.buttons, reply.force_reply), parse_mode=None)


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
