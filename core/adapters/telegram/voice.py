"""Thin Telegram transport for Perintah suara (Masukan I3, docs/business/perintah_suara.md).

A voice message (Telegram's 🎤, the web page's 🎤 Rekam suara, or a sound file) from the Owner or an Admin is
heard on this server and then answered as if the heard sentence had been typed: the same menu, commands,
Specialist Router and Otak. On with AIOS_VOICE_ENABLED=1 (and barang masuk, for the role table).
"""
import asyncio
import os

from core.adapters.telegram.admin_brain import CommandMessage, CommandUpdate
from core.adapters.telegram.business_members import FAILURE
from core.app.customer_registration import Actor
from core.app.voice import (HEARD, LISTENING, MAX_BYTES, NOTHING, NOT_UNDERSTOOD, TOO_LARGE, Voice,
                            VoiceError)


def configured_voice():
    if os.environ.get("AIOS_VOICE_ENABLED") != "1" or os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") != "1":
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    from core.adapters.whisper_voice import WhisperEngine
    threads = os.environ.get("AIOS_VOICE_THREADS", "")
    engine = WhisperEngine(os.environ.get("AIOS_VOICE_MODEL_DIR"), int(threads) if threads.isdigit() else 2)
    voice = Voice(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")), engine)
    voice.installed = engine.installed
    return voice


def dictation(voice):
    """I3-b: the web's 🎤 next to a form field. `listen(user_id, sound)` -> (text, None) or (None, the answer);
    the heard words only fill the field (nothing runs or is saved until the person presses the form's button)."""
    def listen(user_id, data):
        if (len(data) if data else 0) > MAX_BYTES:
            return None, TOO_LARGE
        refusal = voice.allowed(Actor(user_id, user_id, "private", False))
        if refusal is not None:
            return None, refusal
        try:
            text = voice.hear(data)
        except VoiceError as error:
            return None, str(error)
        return (text, None) if text else (None, NOTHING)
    return listen


def sound_of(message):
    """The voice note, audio file, or sound document of a message, or None."""
    for name in ("voice", "audio"):
        found = getattr(message, name, None)
        if found is not None:
            return found
    document = getattr(message, "document", None)
    if document is not None and str(getattr(document, "mime_type", None) or "").startswith("audio/"):
        return document
    return None


class SpokenMessage(CommandMessage):
    """The voice message with the heard sentence as its text, and no sound left on it."""

    def __init__(self, message, text, user):
        super().__init__(message, text, user)
        self.voice = self.audio = None


async def handle_voice(update, voice, answer):
    """True when a voice message was taken; `answer(update)` runs the heard sentence like a typed one."""
    message = getattr(update, "message", None)
    if message is None or voice is None:
        return False
    sound = sound_of(message)
    if sound is None:
        return False
    user, chat = getattr(update, "effective_user", None), getattr(update, "effective_chat", None)
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        refusal = await asyncio.to_thread(voice.allowed, actor)
    except Exception:
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    if refusal is not None:
        await message.reply_text(refusal, parse_mode=None)
        return True
    if (getattr(sound, "file_size", None) or 0) > MAX_BYTES:
        await message.reply_text(TOO_LARGE, parse_mode=None)
        return True
    await message.reply_text(LISTENING, parse_mode=None)
    try:
        file = await sound.get_file()
        data = bytes(await file.download_as_bytearray())
        text = await asyncio.to_thread(voice.hear, data)
        del data
    except VoiceError as error:
        await message.reply_text(str(error), parse_mode=None)
        return True
    except Exception:
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    if not text:
        await message.reply_text(NOTHING, parse_mode=None)
        return True
    await message.reply_text(HEARD.format(text=text), parse_mode=None)
    if not await answer(CommandUpdate(SpokenMessage(message, text, user), user, chat)):
        await message.reply_text(NOT_UNDERSTOOD, parse_mode=None)
    return True
