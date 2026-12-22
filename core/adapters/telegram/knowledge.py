"""Thin Telegram transport for 📚 Pengetahuan (Masukan I4, docs/business/baca_dokumen.md).

On with barang masuk (the same database role); answers "belum dipasang" until migration 0042. A file sent with the
caption `simpan pengetahuan[: judul]` (or a file replied to with it) is kept; `tanya: …` is answered by the local
AI only (the Otak's Ollama model, AIOS_BRAIN_ENABLED=1): the files never go to an AI outside this server.
"""
import asyncio
import os

from core.adapters.telegram.business_members import FAILURE, _deliver
from core.adapters.telegram.monthly_advice import _Local, pieces
from core.app.business_members import Reply
from core.app.customer_registration import Actor
from core.app.knowledge import SUMMARY_BUSY, SUMMARY_STARTED, Knowledge, command_kind, is_save

MAX_BYTES = 20 * 1024 * 1024
TOO_LARGE = "Berkas lebih dari 20 MB. Pecah dulu menjadi beberapa berkas."
_running = set()  # the background summaries (DK4), so they are not dropped before they finish
READING = "⏳ Membaca berkas dan menyimpannya ke 📚 Pengetahuan…"
ASKING = "⏳ Mencari di 📚 Pengetahuan dan menyusun jawaban dengan AI lokal (bisa 1–3 menit)…"


def configured_knowledge():
    if os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") != "1":
        return None
    from core.adapters.pdf_text import pdf_lines
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    model = None
    if os.environ.get("AIOS_BRAIN_ENABLED") == "1":
        from core.adapters.ollama_admin_brain import OllamaAdminBrainModel
        model = _Local(OllamaAdminBrainModel(
            os.environ.get("AIOS_BRAIN_OLLAMA_URL") or os.environ.get("AIOS_GOODS_RECEIPT_PHOTO_OLLAMA_URL"),
            os.environ.get("AIOS_BRAIN_MODEL"), keep_alive=os.environ.get("AIOS_BRAIN_KEEP_ALIVE")))
    return Knowledge(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")), model,
                     pdf_lines)


def _source(message):
    """The message whose file is to be kept, or None."""
    if getattr(message, "document", None) is not None and is_save(getattr(message, "caption", None)) is not None:
        return message
    replied = getattr(message, "reply_to_message", None)
    text = getattr(message, "text", None)
    if (type(text) is str and is_save(text) is not None and replied is not None
            and getattr(replied, "document", None) is not None):
        return replied
    return None


def _split(replies):
    return [Reply(reply.chat_id, part, reply.buttons if index == 0 else ())
            for reply in replies for index, part in enumerate(pieces(reply.text))]


async def handle_knowledge(update, service):
    message = getattr(update, "message", None)
    if message is None:
        return False
    source = _source(message)
    kind = command_kind(getattr(message, "text", None))
    if source is None and kind is None:
        return False
    if service is None:
        await message.reply_text("📚 Pengetahuan belum aktif.", parse_mode=None)
        return True
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        if source is not None:
            document = source.document
            if (getattr(document, "file_size", None) or 0) > MAX_BYTES:
                await message.reply_text(TOO_LARGE, parse_mode=None)
                return True
            if chat.type == "private":
                await message.reply_text(READING, parse_mode=None)
            file = await document.get_file()
            data = bytes(await file.download_as_bytearray())
            caption = getattr(source, "caption", None) if source is message else message.text
            replies, number = await asyncio.to_thread(
                service.save_numbered, actor, getattr(document, "file_name", None), data, caption)
            del data
            if number is not None:
                number = await asyncio.to_thread(service.summary_wanted, actor, None, number)
            await _deliver(message.get_bot(), _split(replies))
            if number is not None and service.start_summary():
                await _summarize(message, actor, service, number)
            return True
        number = await asyncio.to_thread(service.summary_wanted, actor, message.text)
        if number is not None:
            if not service.start_summary():
                await message.reply_text(SUMMARY_BUSY.format(number=number), parse_mode=None)
                return True
            await _summarize(message, actor, service, number)
            return True
        if kind[0] in ("ask", "summary") and kind[1] and chat.type == "private":
            await message.reply_text(ASKING, parse_mode=None)
        replies = await asyncio.to_thread(service.handle, actor, message.text)
    except Exception:
        # Never echo a file's content, a database address or the question's data.
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    await _deliver(message.get_bot(), _split(replies))
    return True


async def _summarize(message, actor, service, number):
    """DK4: the local AI summarizes the whole document in the background; the bot answers other messages."""
    await message.reply_text(SUMMARY_STARTED.format(number=number), parse_mode=None)
    bot = message.get_bot()

    async def write():
        try:
            replies = await asyncio.to_thread(service.summarize, actor, number)  # ends the summary
            await _deliver(bot, _split(replies))
        except Exception:
            # Never echo the document's content.
            try:
                await bot.send_message(actor.chat_id, FAILURE, parse_mode=None)
            except Exception:
                pass

    task = asyncio.create_task(write())
    _running.add(task)
    task.add_done_callback(_running.discard)
