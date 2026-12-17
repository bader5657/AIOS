"""Thin opt-in Telegram transport for the customer application."""
import asyncio
import os
import re

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from core.app.customer_registration import Actor, CustomerRegistration
from core.app.customer_form import input_kind

# Telegram limits callback_data to 64 bytes: the bare token fits exactly.
CONFIRM_DATA = re.compile(r"[0-9a-f]{64}")
CANCEL_DATA = "batal_pelanggan"
FAILURE = "Permintaan belum dapat dipastikan. Ulangi pesan konfirmasi yang sama."


def confirmation_buttons(token):
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("\u2705 Simpan", callback_data=token),
        InlineKeyboardButton("\u274c Batal", callback_data=CANCEL_DATA),
    ]])

def configured_registration():
    if os.environ.get("AIOS_CUSTOMER_REGISTRATION_ENABLED") != "1":
        return None
    from core.adapters.postgres_customer_registration import PostgresCustomerRegistrationTransactions
    dsn = os.environ.get("AIOS_CUSTOMER_REGISTRATION_DATABASE_URL")
    return CustomerRegistration(PostgresCustomerRegistrationTransactions(dsn))

async def handle_customer_registration(update, registration):
    edited = getattr(update, "edited_message", None)
    message = update.message or edited
    if message is None or (edited is None and type(message.text) is not str):
        return False
    if edited is None and input_kind(message.text) is None:
        return False
    # Business messages never fall through to the generic ingestion/storage path.
    if registration is None:
        await message.reply_text("Fungsi pelanggan belum diaktifkan.")
        return True
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        await message.reply_text("Akses ditolak.")
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        if edited is not None:
            reply = await asyncio.to_thread(registration.invalidate_edit, actor, message.message_id)
        else:
            reply = await asyncio.to_thread(registration.handle, actor, message.message_id, message.text)
    except Exception:
        # Do not disclose database addresses, customer data, or bearer tokens.
        reply = FAILURE
    # Buttons carry the same bearer command; typed commands remain accepted.
    preview, marker, confirmation = reply.rpartition("\nKirim: ")
    command, _, token = confirmation.partition(" ")
    if marker and command == "konfirmasi_pelanggan" and CONFIRM_DATA.fullmatch(token):
        await message.reply_text(
            preview + "\nTekan Simpan untuk menyimpan atau Batal untuk membatalkan.",
            reply_markup=confirmation_buttons(token), parse_mode=None)
    else:
        try:
            await message.reply_text(reply, parse_mode=None)
            for followup in getattr(reply, "followups", ()):
                await message.reply_text(followup, parse_mode=None)
        finally:
            # The save is committed: tell the Owner even if this reply failed.
            await _notify(message, reply)
    return True


async def _notify(source, reply):
    """Tell the Owner what an Admin / Karyawan saved; never undoes the save."""
    notice = getattr(reply, "notice", None)
    if notice is None:
        return
    try:
        await source.get_bot().send_message(notice[0], notice[1], parse_mode=None)
    except Exception:
        pass


async def handle_customer_callback(update, registration):
    """Map a preview button to the existing typed command; same authorization path."""
    query = getattr(update, "callback_query", None)
    data = getattr(query, "data", None)
    if type(data) is not str or not (data == CANCEL_DATA or CONFIRM_DATA.fullmatch(data)):
        return False
    await query.answer()
    message, user = query.message, query.from_user
    chat = getattr(message, "chat", None)
    if registration is None or message is None or user is None or chat is None:
        reply = "Fungsi pelanggan belum diaktifkan." if registration is None else "Akses ditolak."
        if chat is not None:
            await query.get_bot().send_message(chat.id, reply, parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    text = "batal pelanggan" if data == CANCEL_DATA else "konfirmasi_pelanggan " + data
    try:
        # The pressed preview's own message ID orders the request after its draft.
        reply = await asyncio.to_thread(registration.handle, actor, message.message_id, text)
        handled = True
    except Exception:
        reply, handled = FAILURE, False
    # Deliver the outcome first: if sending fails, the keyboard stays as the retry.
    try:
        await query.get_bot().send_message(chat.id, reply, parse_mode=None)
    finally:
        # The save is committed: tell the Owner even if this reply failed.
        await _notify(query, reply)
    if handled:
        try:
            await query.edit_message_reply_markup(reply_markup=None)
        except Exception:
            pass  # A stale keyboard is harmless: every press is rechecked.
    return True
