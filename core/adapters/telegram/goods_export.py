"""Thin Telegram transport for ekspor Excel (rencana F4); on with goods receipt."""
import asyncio
from datetime import datetime
import os

from core.adapters.telegram.business_members import FAILURE, _deliver
from core.app.customer_registration import Actor
from core.app.goods_export import WIB, Document, GoodsExport, command_month

DISABLED = "Ekspor belum aktif: barang masuk belum diaktifkan."


def configured_goods_export():
    # Read only, no migration of its own: on whenever goods receipt is on.
    if os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") != "1":
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    return GoodsExport(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")))


async def handle_goods_export(update, export):
    message = getattr(update, "message", None)
    if message is None or command_month(getattr(message, "text", None), datetime.now(WIB).date()) is None:
        return False
    # Business messages never fall through to the generic ingestion/storage path.
    if export is None:
        await message.reply_text(DISABLED, parse_mode=None)
        return True
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        replies = await asyncio.to_thread(export.handle, actor, message.text)
    except Exception:
        # Do not disclose database addresses or business data.
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    files = [reply for reply in replies if isinstance(reply, Document)]
    await _deliver(message.get_bot(), [reply for reply in replies if not isinstance(reply, Document)])
    for document in files:
        try:
            await message.get_bot().send_document(document.chat_id, document=document.data,
                                                  filename=document.filename, caption=document.caption)
        except Exception:
            await message.reply_text("File Excel gagal dikirim. Coba lagi nanti.", parse_mode=None)
    return True
