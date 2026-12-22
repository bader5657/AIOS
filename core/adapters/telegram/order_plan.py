"""Thin Telegram transport for 🗺️ Rencana pesanan (Perencana, Otak O9, docs/business/perencana.md).

Read only, no migration and no setting of its own: on with barang masuk (the same database role).
"""
import asyncio
import os

from core.adapters.telegram.business_members import FAILURE, _deliver
from core.app.customer_registration import Actor
from core.app.order_plan import OrderPlan, command


def configured_order_plan():
    if os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") != "1":
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    return OrderPlan(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")))


async def handle_order_plan(update, planner):
    message = getattr(update, "message", None)
    if message is None or command(getattr(message, "text", None)) is None:
        return False
    if planner is None:
        await message.reply_text("Rencana pesanan belum aktif.", parse_mode=None)
        return True
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        replies = await asyncio.to_thread(planner.handle, actor, message.text)
    except Exception:
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    await _deliver(message.get_bot(), replies or [])
    return True
