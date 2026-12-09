"""Thin Telegram transport for riwayat harga (rencana F3); on with goods receipt."""
import asyncio
import os

from core.adapters.telegram.business_members import FAILURE, _deliver
from core.app.customer_registration import Actor
from core.app.price_history import PriceHistory, command_kind

DISABLED = "Riwayat harga belum aktif: barang masuk belum diaktifkan."


def configured_price_history():
    # Read only, no migration of its own: on whenever goods receipt is on.
    if os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") != "1":
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    # PO prices (rencana 8b) need migration 0018 and its grants first.
    return PriceHistory(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")),
                        orders=os.environ.get("AIOS_PURCHASE_ORDERS_ENABLED") == "1")


async def handle_price_history(update, history):
    message = getattr(update, "message", None)
    if message is None or command_kind(getattr(message, "text", None)) is None:
        return False
    # Business messages never fall through to the generic ingestion/storage path.
    if history is None:
        await message.reply_text(DISABLED, parse_mode=None)
        return True
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        replies = await asyncio.to_thread(history.handle, actor, message.text)
    except Exception:
        # Do not disclose database addresses or business data.
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    await _deliver(message.get_bot(), replies)
    return True
