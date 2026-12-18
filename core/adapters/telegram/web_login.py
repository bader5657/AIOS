"""`web` di chat: tautan masuk web AIOS (rencana W1a, docs/business/web.md)."""
import asyncio
import os

from core.adapters.telegram.business_members import FAILURE
from core.app.customer_registration import Actor
from core.app.web_login import WebLogin, command_kind

DISABLED = "Web AIOS belum diaktifkan di server."


def configured_web_login():
    """On with AIOS_WEB_ENABLED=1; the address is AIOS_WEB_URL (https://...)."""
    if os.environ.get("AIOS_WEB_ENABLED") != "1":
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    return WebLogin(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")),
                    os.environ.get("AIOS_WEB_URL"))


def configured_web_data():
    """The web's tables (rencana W1b): on with the web."""
    if os.environ.get("AIOS_WEB_ENABLED") != "1":
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    from core.app.web_data import WebData
    return WebData(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")))


def web_address():
    """(host, port) the web listens on: AIOS_WEB_BIND, default 127.0.0.1:8090."""
    host, _, port = (os.environ.get("AIOS_WEB_BIND") or "127.0.0.1:8090").rpartition(":")
    return host or "127.0.0.1", int(port)


async def handle_web_login(update, login):
    message = getattr(update, "message", None)
    if message is None or command_kind(getattr(message, "text", None)) is None:
        return False
    if login is None:
        await message.reply_text(DISABLED, parse_mode=None)
        return True
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        replies = await asyncio.to_thread(login.handle, actor, message.text)
    except Exception:
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    for reply in replies:
        # No link preview: a preview would open the one-time link before the person does.
        await message.get_bot().send_message(reply.chat_id, reply.text, parse_mode=None,
                                             disable_web_page_preview=True)
    return True
