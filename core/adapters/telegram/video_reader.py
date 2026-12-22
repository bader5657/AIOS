"""Thin Telegram transport for 🎬 Memahami video (Masukan I6, docs/business/baca_video.md).

A video file from the Owner (web 📎, or Telegram) is heard on this server (Whisper, as Perintah suara) and summarized
by the local AI, then shown with the ✅ Simpan ke Pengetahuan / 🗑️ Buang buttons of 🔗 Baca link (their presses go
through handle_link_callback). On with AIOS_VIDEO_ENABLED=1, which needs 🔗 Baca link (AIOS_LINK_ENABLED=1), the
Whisper model of Perintah suara (AIOS_VOICE_MODEL_DIR) and the local AI (AIOS_BRAIN_ENABLED=1). The listening runs
in the background: the first answer says so at once, the summary comes when it is ready.
"""
import asyncio
import os

from core.adapters.telegram.business_members import FAILURE, _deliver
from core.adapters.telegram.knowledge import _split
from core.app.customer_registration import Actor
from core.app.video_reader import BUSY, MAX_BYTES, OFF, STARTED, TOO_LARGE, VideoReader

_running = set()  # the background readings, so they are not dropped before they finish


def configured_video_reader(links):
    """The reader, or None when off; `links` is the configured 🔗 Baca link reader."""
    if os.environ.get("AIOS_VIDEO_ENABLED") != "1" or links is None or os.environ.get("AIOS_BRAIN_ENABLED") != "1":
        return None
    from core.adapters.whisper_voice import WhisperEngine
    threads = os.environ.get("AIOS_VIDEO_THREADS") or os.environ.get("AIOS_VOICE_THREADS", "")
    engine = WhisperEngine(os.environ.get("AIOS_VOICE_MODEL_DIR"), int(threads) if threads.isdigit() else 2)
    reader = VideoReader(links, engine.video)
    reader.installed = engine.installed
    return reader


def video_of(message):
    """The video of a message (a Telegram video, or a file sent as a video document), or None."""
    found = getattr(message, "video", None)
    if found is not None:
        return found
    document = getattr(message, "document", None)
    if document is not None and str(getattr(document, "mime_type", None) or "").startswith("video/"):
        return document
    return None


async def handle_video(update, reader):
    """True when a video was taken (also to say it is off); False for other messages."""
    message = getattr(update, "message", None)
    video = video_of(message) if message is not None else None
    if video is None:
        return False
    if reader is None:
        await message.reply_text(OFF, parse_mode=None)
        return True
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        refusal = await asyncio.to_thread(reader.allowed, actor)
    except Exception:
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    if refusal is not None:
        await message.reply_text(refusal, parse_mode=None)
        return True
    if (getattr(video, "file_size", None) or 0) > MAX_BYTES:
        await message.reply_text(TOO_LARGE, parse_mode=None)
        return True
    if not reader.start():
        await message.reply_text(BUSY, parse_mode=None)
        return True
    try:
        file = await video.get_file()
        data = bytes(await file.download_as_bytearray())
    except Exception:
        reader._busy.release()
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    name = str(getattr(video, "file_name", None) or "video")[:80]
    await message.reply_text(STARTED, parse_mode=None)
    bot = message.get_bot()

    async def listen():
        try:
            replies = await asyncio.to_thread(reader.read, actor, data, name)  # releases the reader
            await _deliver(bot, _split(replies))
        except Exception:
            # Never echo what was heard.
            try:
                await bot.send_message(chat.id, FAILURE, parse_mode=None)
            except Exception:
                pass

    task = asyncio.create_task(listen())
    _running.add(task)
    task.add_done_callback(_running.discard)
    return True
