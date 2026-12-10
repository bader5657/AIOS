"""Thin Telegram transport for pemakaian bahan (rencana F2); on with sisa bahan."""
import asyncio
from datetime import datetime
import os

from core.adapters.telegram.business_members import FAILURE, _deliver
from core.app.customer_registration import Actor
from core.app.material_usage import MaterialUsage, command_month
from core.app.purchase_report import WIB

DISABLED = "Laporan pemakaian belum aktif: sisa bahan belum diaktifkan."


def configured_material_usage():
    # Read only, no migration of its own: on whenever sisa bahan (0015) is on.
    if (os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") != "1"
            or os.environ.get("AIOS_STOCK_COUNT_ENABLED") != "1"):
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    return MaterialUsage(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")))


async def handle_material_usage(update, usage):
    message = getattr(update, "message", None)
    if message is None or command_month(getattr(message, "text", None), datetime.now(WIB).date()) is None:
        return False
    # Business messages never fall through to the generic ingestion/storage path.
    if usage is None:
        await message.reply_text(DISABLED, parse_mode=None)
        return True
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        replies = await asyncio.to_thread(usage.handle, actor, message.text)
    except Exception:
        # Do not disclose database addresses or business data.
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    await _deliver(message.get_bot(), replies)
    return True
