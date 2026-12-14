"""Thin Telegram transport for the pengenal jenis foto (rencana Q1a).

A photo without a caption is still archived exactly as before; next to that,
the Owner or an Admin gets a guess of its kind with [Ya] / [Ubah], then a
recommendation (rencana Q2). [Jalankan] puts an existing command through
main's business chain as a reply to the photo, exactly as if the person had
replied to the photo with that command.

Hard rule (Owner 2026-12-15): the recognizer reads every photo ONLY with the
local AI on this server (Ollama). This module never builds the Claude or the
AI Router reader, whatever keys runtime.env holds.
"""
import asyncio
import os

from core.adapters.telegram.business_members import FAILURE, _deliver
from core.adapters.telegram.goods_receipt import IMAGE_TYPES, PHOTO_EXECUTOR
from core.app.customer_registration import Actor
from core.app.goods_receipt_photo import MAX_PHOTO_BYTES
from core.app.photo_kind import DATA, KIND_INSTRUCTIONS, KIND_SCHEMA, LOOKING, PhotoKinds

TASKS = set()  # Strong references until each background guess ends.


class LocalKindReader:
    """The local Ollama vision model, asked only for the kind of paper."""

    name = "AI lokal"

    def __init__(self, ollama):
        self._ollama = ollama

    def read(self, image):
        return self._ollama.read(image, KIND_INSTRUCTIONS, KIND_SCHEMA)


def configured_photo_kinds():
    # Needs the role tables (goods receipt) and the local Ollama container.
    if os.environ.get("AIOS_PHOTO_KIND_ENABLED") != "1" or os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") != "1":
        return None
    from core.adapters.ollama_goods_reader import OllamaDeliveryNoteReader
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    # Local only: OllamaDeliveryNoteReader refuses an address that is not local or private.
    ollama = OllamaDeliveryNoteReader(
        os.environ.get("AIOS_PHOTO_KIND_OLLAMA_URL") or os.environ.get("AIOS_GOODS_RECEIPT_PHOTO_OLLAMA_URL"),
        os.environ.get("AIOS_PHOTO_KIND_MODEL") or os.environ.get("AIOS_GOODS_RECEIPT_PHOTO_MODEL"))
    return PhotoKinds(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")),
                      LocalKindReader(ollama))


def _picture(message):
    """The largest photo size, or a JPG / PNG sent as a file; None otherwise."""
    if getattr(message, "photo", None):
        return message.photo[-1]
    document = getattr(message, "document", None)
    if document is not None and getattr(document, "mime_type", None) in IMAGE_TYPES:
        return document
    return None


def _uncaptioned_photo(message):
    caption = getattr(message, "caption", None)
    return (_picture(message) is not None and (caption is None or (type(caption) is str and not caption.strip()))
            and getattr(message, "forward_origin", None) is None
            and getattr(message, "sender_chat", None) is None
            and getattr(message, "via_bot", None) is None)


def start_photo_kind(update, kinds):
    """Start a guess for an uncaptioned photo in the background; True when started.

    Never answers in place of the archive: the caller goes on archiving the
    photo exactly as before.
    """
    message = getattr(update, "message", None)
    user, chat = getattr(update, "effective_user", None), getattr(update, "effective_chat", None)
    if kinds is None or message is None or user is None or chat is None or not _uncaptioned_photo(message):
        return False
    task = asyncio.get_running_loop().create_task(_guess(message, Actor(user.id, chat.id, chat.type, user.is_bot),
                                                         kinds))
    TASKS.add(task)
    task.add_done_callback(TASKS.discard)
    return True


async def _guess(message, actor, kinds):
    try:
        if await asyncio.to_thread(kinds.allowed, actor) is not None:
            return  # Karyawan and others keep today's answer (archive only).
        photo = _picture(message)
        if (getattr(photo, "file_size", None) or 0) > MAX_PHOTO_BYTES:
            return
        await message.reply_text(LOOKING, parse_mode=None)
        file = await photo.get_file()
        image = bytes(await file.download_as_bytearray())
        # The same single worker as the local photo reader: one CPU job at a time.
        outcome = await asyncio.get_running_loop().run_in_executor(PHOTO_EXECUTOR, kinds.recognize, actor, image,
                                                                   message)
        await _deliver(message.get_bot(), list(outcome.replies))
    except Exception:
        pass  # A guess is optional; the photo is archived and nothing was stored.


class ReplyToPhoto:
    """The pressed message with the chosen command as its text, replying to the kept photo."""

    def __init__(self, message, text, user, photo):
        self._message, self.text, self.from_user, self.reply_to_message = message, text, user, photo
        self.caption = self.photo = self.document = None
        self.forward_origin = self.sender_chat = self.via_bot = None

    def __getattr__(self, name):
        return getattr(self._message, name)


class CommandUpdate:
    def __init__(self, message, user, chat):
        self.message, self.effective_user, self.effective_chat = message, user, chat
        self.edited_message = self.callback_query = None
        self.effective_message = message


async def handle_photo_kind_callback(update, kinds, route=None):
    """route(update): main's business chain, for the command a [Jalankan] chose."""
    query = getattr(update, "callback_query", None)
    data = getattr(query, "data", None)
    if type(data) is not str or not DATA.fullmatch(data):
        return False
    await query.answer()
    message, user = query.message, query.from_user
    chat = getattr(message, "chat", None)
    bot = query.get_bot()
    if kinds is None or user is None or chat is None:
        if chat is not None:
            await bot.send_message(chat.id, "Pengenal jenis foto belum aktif." if kinds is None
                                   else "Akses ditolak.", parse_mode=None)
        return True
    try:
        outcome = await asyncio.to_thread(kinds.press, Actor(user.id, chat.id, chat.type, user.is_bot), data)
        if outcome is None:
            return True
        await _deliver(bot, list(outcome.replies))
    except Exception:
        await bot.send_message(chat.id, FAILURE, parse_mode=None)
        return True
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass  # A stale keyboard is harmless: a token is used once.
    if outcome.run and outcome.photo is not None and route is not None:
        # The existing command answers (reading, preview, Simpan / Batal) as if typed.
        await route(CommandUpdate(ReplyToPhoto(message, outcome.run, user, outcome.photo), user, chat))
    return True
