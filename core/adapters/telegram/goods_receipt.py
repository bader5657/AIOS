"""Thin opt-in Telegram transport for the goods-receipt application."""
import asyncio
import os
import re

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from core.app.customer_registration import Actor
from core.app.goods_receipt import CONFIRM_COMMAND, GoodsReceipt
from core.app.goods_receipt_form import input_kind

# Prefixed so goods and customer buttons never collide (64-byte limit).
CONFIRM_DATA = re.compile(r"bm:([0-9a-f]{48})")
CANCEL_DATA = "batal_barang"
DISABLED = "Fungsi barang masuk belum diaktifkan."
FAILURE = "Permintaan barang masuk belum dapat dipastikan. Ulangi pesan atau tombol yang sama."


def confirmation_buttons(token):
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ Simpan", callback_data="bm:" + token),
        InlineKeyboardButton("❌ Batal", callback_data=CANCEL_DATA),
    ]])


def configured_goods_receipt():
    if os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") != "1":
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    dsn = os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")
    return GoodsReceipt(PostgresGoodsReceiptTransactions(dsn))


async def handle_goods_receipt(update, goods):
    edited = getattr(update, "edited_message", None)
    message = update.message or edited
    if message is None:
        return False
    kind = input_kind(message.text) if type(message.text) is str else None
    if edited is not None and kind != "form":
        return await _quiet_edit(update, edited, goods)
    if kind is None:
        return False
    # Business messages never fall through to the generic ingestion/storage path.
    if goods is None:
        await message.reply_text(DISABLED)
        return True
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        await message.reply_text("Akses ditolak.")
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        if edited is not None:
            reply = await asyncio.to_thread(goods.invalidate_edit, actor, message.message_id)
        else:
            reply = await asyncio.to_thread(goods.handle, actor, message.message_id, message.text)
    except Exception:
        # Do not disclose database addresses, business data or bearer tokens.
        reply = FAILURE
    preview, marker, confirmation = reply.rpartition("\nKirim: ")
    command, _, token = confirmation.partition(" ")
    if marker and command == CONFIRM_COMMAND and CONFIRM_DATA.fullmatch("bm:" + token):
        await message.reply_text(
            preview + "\nTekan Simpan untuk menyimpan atau Batal untuk membatalkan.",
            reply_markup=confirmation_buttons(token), parse_mode=None)
    else:
        await message.reply_text(reply, parse_mode=None)
    return True


async def _quiet_edit(update, edited, goods):
    """An edit that no longer reads as a form still cancels its stored draft."""
    user, chat = update.effective_user, update.effective_chat
    if goods is None or user is None or chat is None:
        return False
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        reply = await asyncio.to_thread(goods.invalidate_edit, actor, edited.message_id, True)
    except Exception:
        return False  # Customer handling continues; a stale preview is rechecked on press.
    if reply is None:
        return False
    await edited.reply_text(reply, parse_mode=None)
    return True


async def handle_goods_callback(update, goods):
    """Map a preview button to the typed command; same authorization path."""
    query = getattr(update, "callback_query", None)
    data = getattr(query, "data", None)
    match = CONFIRM_DATA.fullmatch(data) if type(data) is str else None
    if data != CANCEL_DATA and match is None:
        return False
    await query.answer()
    message, user = query.message, query.from_user
    chat = getattr(message, "chat", None)
    if goods is None or message is None or user is None or chat is None:
        reply = DISABLED if goods is None else "Akses ditolak."
        if chat is not None:
            await query.get_bot().send_message(chat.id, reply, parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    text = "batal barang" if match is None else CONFIRM_COMMAND + " " + match.group(1)
    try:
        # The pressed preview's own message ID orders the request after its draft.
        reply = await asyncio.to_thread(goods.handle, actor, message.message_id, text)
        handled = True
    except Exception:
        reply, handled = FAILURE, False
    # Deliver the outcome first: if sending fails, the keyboard stays as the retry.
    await query.get_bot().send_message(chat.id, reply, parse_mode=None)
    if handled:
        try:
            await query.edit_message_reply_markup(reply_markup=None)
        except Exception:
            pass  # A stale keyboard is harmless: every press is rechecked.
    return True
