"""Thin Telegram transport for the pengenal jenis foto (rencana Q1, docs/business/pengenal_jenis_foto.md).

Off unless AIOS_PHOTO_CLASSIFIER_ENABLED=1; off, a photo without a caption
is archived as before. On, a photo WITHOUT a caption from the Owner or an
active member is looked at by the LOCAL AI only (its own small Ollama model;
never Claude or AI Router: it may be a bank transfer). The guess comes with
Ya / Ubah / Batal; after Ya the photo goes through main's business chain as
if it carried the matching caption (`route`), so the existing reader reads
it and shows its own preview. The photo is not archived on this path.

For a surat jalan, nota or PO, Ya first gives "Maksud Anda" (rencana Q2):
the photo stays in WAITING until [Jalankan] hands back the caption, or
[Batal] drops it.
"""
import asyncio
import os

from core.adapters.telegram.admin_brain import CommandUpdate
from core.adapters.telegram.business_members import FAILURE, _deliver
from core.adapters.telegram.goods_receipt import (
    PHOTO_EXECUTOR, PHOTO_TASKS, PHOTO_TOO_LARGE, _has_picture, _picture,
)
from core.app.customer_registration import Actor
from core.app.goods_receipt_photo import MAX_PHOTO_BYTES
from core.app.photo_kind import PHOTO_KIND_INSTRUCTIONS, PHOTO_KIND_SCHEMA, PhotoKinds, is_callback

# Owner 2026-12-15: pick the quickest local model whose accuracy is enough. Naming the kind of paper needs
# no exact copying, so the small model the Otak already keeps loaded (qwen3.5:4b, reads images) is used on
# a smaller picture; the readers that copy amounts keep their own model.
DEFAULT_MODEL = "qwen3.5:4b"
MAX_SIDE = 768
KEEP_ALIVE = "60m"
LOOKING = "📷 Melihat jenis foto dengan AI lokal di server. Tunggu sebentar, tidak perlu kirim ulang."
REQUEST = "What kind of paper is this?"
WAITING = {}  # token -> the photo message, until a button is pressed (memory only; gone on restart)
MAX_WAITING = 30


class PhotoClassifier:
    """The service and its local reader, built together so no other reader can be passed in."""

    def __init__(self, service, reader):
        self.service, self.reader = service, reader


def configured_photo_kind():
    if os.environ.get("AIOS_PHOTO_CLASSIFIER_ENABLED") != "1" or os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") != "1":
        return None
    from core.adapters.ollama_goods_reader import OllamaDeliveryNoteReader
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    reader = OllamaDeliveryNoteReader(
        os.environ.get("AIOS_GOODS_RECEIPT_PHOTO_OLLAMA_URL"),
        os.environ.get("AIOS_PHOTO_CLASSIFIER_MODEL") or DEFAULT_MODEL,
        max_side=MAX_SIDE, think=False, keep_alive=os.environ.get("AIOS_BRAIN_KEEP_ALIVE") or KEEP_ALIVE)
    return PhotoClassifier(PhotoKinds(PostgresGoodsReceiptTransactions(
        os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL"))), reader)


class CaptionedPhoto:
    """The original photo message, carrying the caption of the kind the person chose."""

    def __init__(self, message, caption, user):
        self._message, self.caption, self.from_user = message, caption, user
        self.text = self.reply_to_message = None
        self.forward_origin = self.sender_chat = self.via_bot = None

    def __getattr__(self, name):
        return getattr(self._message, name)


def _uncaptioned_photo(message):
    caption = getattr(message, "caption", None)
    return (_has_picture(message) and _picture(message) is not None and not (caption or "").strip()
            and getattr(message, "forward_origin", None) is None and getattr(message, "sender_chat", None) is None
            and getattr(message, "via_bot", None) is None)


async def handle_photo_kind(update, classifier):
    """True when a photo without a caption is being looked at (main calls this after the business chain)."""
    message = getattr(update, "message", None)
    user, chat = getattr(update, "effective_user", None), getattr(update, "effective_chat", None)
    if classifier is None or message is None or user is None or chat is None or not _uncaptioned_photo(message):
        return False
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    try:
        allowed = await asyncio.to_thread(classifier.service.authorized, actor)
    except Exception:
        return False  # The general path still archives it, as before.
    if not allowed:
        return False
    photo = _picture(message)
    if (getattr(photo, "file_size", None) or 0) > MAX_PHOTO_BYTES:
        await message.reply_text(PHOTO_TOO_LARGE, parse_mode=None)
        return True
    task = asyncio.get_running_loop().create_task(_look(message, photo, actor, classifier))
    PHOTO_TASKS.add(task)
    task.add_done_callback(PHOTO_TASKS.discard)
    return True


async def _look(message, photo, actor, classifier):
    try:
        await message.reply_text(LOOKING, parse_mode=None)
        reading = None
        try:
            file = await photo.get_file()
            image = bytes(await file.download_as_bytearray())

            def read():
                return classifier.reader.read(image, instructions=PHOTO_KIND_INSTRUCTIONS, schema=PHOTO_KIND_SCHEMA,
                                              request=REQUEST)

            reading = await asyncio.get_running_loop().run_in_executor(PHOTO_EXECUTOR, read)
            del image
            print("Photo kind: looked at with local AI", flush=True)
        except Exception as error:
            # Journal only the kind of failure; the bot then asks (Owner decision 3).
            print(f"Photo kind: local AI unavailable ({type(error).__name__})", flush=True)
        token, reply = await asyncio.to_thread(classifier.service.guess, actor, reading)
        while len(WAITING) >= MAX_WAITING:
            WAITING.pop(next(iter(WAITING)))
        WAITING[token] = message
        await _deliver(message.get_bot(), [reply])
    except Exception:
        try:
            await message.reply_text(FAILURE, parse_mode=None)
        except Exception:
            pass


async def handle_photo_kind_callback(update, classifier, route):
    query = getattr(update, "callback_query", None)
    data = getattr(query, "data", None)
    if not is_callback(data):
        return False
    await query.answer()
    message, user = query.message, query.from_user
    chat = getattr(message, "chat", None)
    bot = query.get_bot()
    if classifier is None or user is None or chat is None:
        if chat is not None:
            await bot.send_message(chat.id, "Pengenal jenis foto belum aktif." if classifier is None
                                   else "Akses ditolak.", parse_mode=None)
        return True
    try:
        replies, token, caption = await asyncio.to_thread(classifier.service.press, Actor(user.id, chat.id,
                                                                                         chat.type, user.is_bot), data)
    except Exception:
        await bot.send_message(chat.id, FAILURE, parse_mode=None)
        return True
    photo = WAITING.pop(token, None) if token is not None else None
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass  # A stale keyboard is harmless: a choice is used once.
    if replies:
        await _deliver(bot, replies)
    if caption is None:
        return True
    if photo is None:
        await bot.send_message(chat.id, "Fotonya sudah tidak ada di memori bot. Kirim lagi dengan keterangan "
                                        f"{caption}.", parse_mode=None)
        return True
    # The same chain as a photo sent with that caption: the reader checks access and shows its preview.
    await route(CommandUpdate(CaptionedPhoto(photo, caption, user), user, chat))
    return True
