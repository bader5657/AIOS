"""Thin Telegram transport for keuangan: dompet, catatan uang (K1-a) and impor
rekening koran BCA (K1-b). Everything is answered here; nothing leaves the server."""
import asyncio
import os

from core.adapters.telegram.business_members import FAILURE, _deliver
from core.app.customer_registration import Actor
from core.app.finance import Finance, command_kind, statement_caption

MAX_STATEMENT_BYTES = 20 * 1024 * 1024


def configured_finance():
    """On with barang masuk (the same database role); answers "belum dipasang" until migration 0028."""
    if os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") != "1":
        return None
    from core.adapters.bca_statement_reader import read_lines
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    return Finance(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")),
                   read_lines=read_lines)


def _actor(update):
    user, chat = update.effective_user, update.effective_chat
    if user is None or chat is None:
        return None
    return Actor(user.id, chat.id, chat.type, user.is_bot)


def _refused(message):
    return (getattr(message, "forward_origin", None) or getattr(message, "sender_chat", None)
            or getattr(message, "via_bot", None))


async def handle_finance(update, finance):
    message = getattr(update, "message", None)
    if message is None:
        return False
    document = getattr(message, "document", None)
    if document is not None:
        if not statement_caption(getattr(message, "caption", None)):
            return False
        return await _handle_statement(update, finance, message, document)
    if command_kind(getattr(message, "text", None)) is None:
        return False
    if finance is None:
        await message.reply_text("Keuangan belum aktif.", parse_mode=None)
        return True
    actor = _actor(update)
    if actor is None or _refused(message):
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    try:
        replies = await asyncio.to_thread(finance.handle, actor, message.text)
    except Exception:
        # Do not disclose database addresses or money data.
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    await _deliver(message.get_bot(), replies)
    return True


async def _handle_statement(update, finance, message, document):
    if finance is None:
        await message.reply_text("Keuangan belum aktif.", parse_mode=None)
        return True
    actor = _actor(update)
    if actor is None or _refused(message):
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    if document.mime_type != "application/pdf":
        await message.reply_text("Kirim rekening koran dalam bentuk PDF.", parse_mode=None)
        return True
    if (document.file_size or 0) > MAX_STATEMENT_BYTES:
        await message.reply_text("File lebih dari 20 MB; kirim PDF yang lebih kecil.", parse_mode=None)
        return True
    try:
        telegram_file = await message.get_bot().get_file(document.file_id)
        data = bytes(await telegram_file.download_as_bytearray())
        replies = await asyncio.to_thread(finance.handle_document, actor, message.caption, data)
    except Exception:
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    if replies:
        await _deliver(message.get_bot(), replies)
    return True
