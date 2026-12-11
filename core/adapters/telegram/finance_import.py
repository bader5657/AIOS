"""Thin Telegram transport for keuangan: impor PDF e-Statement BCA (rencana K1-b).

A PDF is taken when its caption is `impor bca`, when it is answered with
`impor bca`, or when the Owner typed `impor bca` in the last 30 minutes.
It is downloaded into memory only after the Owner check, read on this
server, and never stored or passed on: it does not reach the general file
archive or any AI.
"""
import asyncio
import os

from core.adapters.telegram.business_members import FAILURE, _deliver
from core.app.bca_statement import MAX_BYTES
from core.app.customer_registration import Actor
from core.app.finance_import import FinanceImport, command_kind, is_callback

TOO_LARGE = "PDF terlalu besar (paling besar 5 MB). Kirim e-Statement per bulan."


def configured_finance_import():
    """On with keuangan (the same database role); answers "belum dipasang" until migration 0029."""
    if os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") != "1":
        return None
    from core.adapters.pdf_text import pdf_lines
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    return FinanceImport(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")),
                         pdf_lines)


def _pdf(message):
    document = getattr(message, "document", None)
    if document is None:
        return None
    name = (getattr(document, "file_name", None) or "").lower()
    if getattr(document, "mime_type", None) == "application/pdf" or name.endswith(".pdf"):
        return document
    return None


def _source(message, service):
    """The PDF message to import, or None."""
    caption = getattr(message, "caption", None)
    if _pdf(message) is not None:
        user = getattr(message, "from_user", None)
        if command_kind(caption) == "start":
            return message
        if not caption and service is not None and user is not None and service.waiting(user.id):
            return message
        return None
    replied = getattr(message, "reply_to_message", None)
    if command_kind(getattr(message, "text", None)) == "start" and replied is not None and _pdf(replied):
        return replied
    return None


async def handle_finance_import(update, service):
    message = getattr(update, "message", None)
    if message is None:
        return False
    source = _source(message, service)
    if source is None and command_kind(getattr(message, "text", None)) is None:
        return False
    if service is None:
        await message.reply_text("Keuangan belum aktif.", parse_mode=None)
        return True
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        if source is None:
            replies = await asyncio.to_thread(service.handle, actor, message.text)
        else:
            refusal = await asyncio.to_thread(service.authorized, actor)
            if refusal:
                await message.reply_text(refusal, parse_mode=None)
                return True
            document = _pdf(source)
            if (getattr(document, "file_size", None) or 0) > MAX_BYTES:
                await message.reply_text(TOO_LARGE, parse_mode=None)
                return True
            await message.reply_text("Membaca e-Statement…", parse_mode=None)
            file = await document.get_file()
            data = bytes(await file.download_as_bytearray())
            caption = getattr(source, "caption", None) or getattr(message, "text", None)
            replies = await asyncio.to_thread(service.preview, actor, data, caption)
            del data
    except Exception:
        # Do not disclose database addresses or money data.
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    await _deliver(message.get_bot(), replies)
    return True


async def handle_finance_import_callback(update, service):
    query = getattr(update, "callback_query", None)
    data = getattr(query, "data", None)
    if not is_callback(data):
        return False
    await query.answer()
    message, user = query.message, query.from_user
    chat = getattr(message, "chat", None)
    bot = query.get_bot()
    if service is None or user is None or chat is None:
        if chat is not None:
            await bot.send_message(chat.id, "Keuangan belum aktif." if service is None else "Akses ditolak.",
                                   parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        replies = await asyncio.to_thread(service.press, actor, data)
    except Exception:
        await bot.send_message(chat.id, FAILURE, parse_mode=None)
        return True
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass  # A stale keyboard is harmless: a preview is used once.
    await _deliver(bot, replies)
    return True
