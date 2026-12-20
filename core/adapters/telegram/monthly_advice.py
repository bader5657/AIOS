"""Thin Telegram transport for saran bulanan (rencana K5b, docs/business/keuangan.md "K5").

On with barang masuk (the same database role); answers "belum dipasang" until migration 0038. The advice is
written by the local AI only (the Otak's Ollama model, AIOS_BRAIN_ENABLED=1); without it the monthly report
holds the numbers only. A background round every ROUND_SECONDS makes the report that is due and sends the
saved ones not sent yet to the Owner, also when Telegram only sends reports (rencana W2).
"""
import asyncio
import os

from core.adapters.telegram.business_members import FAILURE, _deliver
from core.app.business_members import Reply
from core.app.customer_registration import Actor
from core.app.monthly_advice import MonthlyAdvice, command_kind

ROUND_SECONDS = 30 * 60
FIRST_ROUND_SECONDS = 120  # after a start, once the bot and the web are up
MESSAGE_LIMIT = 3900  # Telegram allows 4096 characters
MAKING = "⏳ Menyusun saran bulanan dengan AI di server ini (bisa 1–3 menit)…"


class _Local:
    """The Otak's local model, only: money never goes to an AI outside this server."""

    def __init__(self, model):
        self._model = model

    def answer_local(self, instructions, sentence, schema):
        return self._model.answer(instructions, sentence, schema)


def configured_monthly_advice():
    if os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") != "1":
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    model = None
    if os.environ.get("AIOS_BRAIN_ENABLED") == "1":
        from core.adapters.ollama_admin_brain import OllamaAdminBrainModel
        model = _Local(OllamaAdminBrainModel(
            os.environ.get("AIOS_BRAIN_OLLAMA_URL") or os.environ.get("AIOS_GOODS_RECEIPT_PHOTO_OLLAMA_URL"),
            os.environ.get("AIOS_BRAIN_MODEL"), keep_alive=os.environ.get("AIOS_BRAIN_KEEP_ALIVE")))
    return MonthlyAdvice(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")), model)


def pieces(text, limit=MESSAGE_LIMIT):
    """The text in parts Telegram accepts, cut at line ends."""
    parts, current = [], ""
    for line in text.split("\n"):
        while len(line) > limit:
            if current:
                parts.append(current)
                current = ""
            parts.append(line[:limit])
            line = line[limit:]
        if current and len(current) + 1 + len(line) > limit:
            parts.append(current)
            current = line
        else:
            current = f"{current}\n{line}" if current else line
    if current:
        parts.append(current)
    return parts


async def handle_monthly_advice(update, advice):
    message = getattr(update, "message", None)
    kind = command_kind(getattr(message, "text", None)) if message is not None else None
    if kind is None:
        return False
    if advice is None:
        await message.reply_text("Saran bulanan belum aktif.", parse_mode=None)
        return True
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    if kind == "make":
        await message.reply_text(MAKING, parse_mode=None)
    try:
        replies = await asyncio.to_thread(advice.handle, actor, message.text)
    except Exception:
        # Do not disclose database addresses or money data.
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    await _deliver(message.get_bot(), [Reply(reply.chat_id, part) for reply in replies for part in pieces(reply.text)])
    return True


async def send_due(bot, advice):
    """One round: make the report that is due, then send every saved one not sent yet."""
    await asyncio.to_thread(advice.prepare)
    chat, found = await asyncio.to_thread(advice.unsent)
    for month, report in found:
        await _deliver(bot, [Reply(chat, part) for part in pieces(report)])
        await asyncio.to_thread(advice.mark_sent, month)


async def monthly_rounds(app, advice, first=FIRST_ROUND_SECONDS, every=ROUND_SECONDS):
    await asyncio.sleep(first)
    while True:
        try:
            await send_due(app.bot, advice)
        except asyncio.CancelledError:
            raise
        except Exception as error:
            print(f"Monthly advice: round failed ({type(error).__name__})", flush=True)
        await asyncio.sleep(every)
