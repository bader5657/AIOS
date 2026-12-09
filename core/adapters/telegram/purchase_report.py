"""Thin Telegram transport for laporan pembelian (rencana No 8); on with goods receipt."""
import asyncio
from datetime import datetime
import os

from core.adapters.telegram.business_members import FAILURE, _deliver
from core.app.customer_registration import Actor
from core.app.purchase_report import WIB, PurchaseReport, command_month

DISABLED = "Laporan pembelian belum aktif: barang masuk belum diaktifkan."


def configured_purchase_report():
    # Read only, no migration of its own: on whenever goods receipt is on.
    if os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") != "1":
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    return PurchaseReport(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")))


async def handle_purchase_report(update, report):
    message = getattr(update, "message", None)
    if message is None or command_month(getattr(message, "text", None), datetime.now(WIB).date()) is None:
        return False
    # Business messages never fall through to the generic ingestion/storage path.
    if report is None:
        await message.reply_text(DISABLED, parse_mode=None)
        return True
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        replies = await asyncio.to_thread(report.handle, actor, message.text)
    except Exception:
        # Do not disclose database addresses or business data.
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    await _deliver(message.get_bot(), replies)
    return True
