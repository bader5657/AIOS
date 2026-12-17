"""Thin Telegram transport for memori pilihan (rencana M2).

- `ingatan`, `lupa <kata>` and `ingat <kata> = <arti>` are commands.
- `recall_then` sits between a photo reading (surat jalan, nota, PO) and its
  preview: when the reading holds remembered words, it first asks "Saya
  ingat: ... Pakai ini?" with [Ya] [Ubah] and goes on after the press.
- `remember_reading` keeps the last reading per chat for a while (in this
  process only, never in the database); when the Owner then sends the
  corrected form, `offer_choices` asks once per changed word whether to
  remember it. Nothing is remembered without a Ya press.
"""
import asyncio
import os
import re
import secrets
import time

from core.adapters.telegram.business_members import FAILURE, _deliver
from core.app.business_members import Reply
from core.app.choice_memory import EDIT, PROPOSAL, ChoiceMemory, apply, command_kind, question
from core.app.customer_registration import Actor

DISABLED = "Memori pilihan belum aktif."
# mu:y / mu:u: use the memories (Ya) or keep the reading as read (Ubah).
USE = re.compile(r"mu:([yu]):([0-9a-f]{24})")
STALE_USE = "Tombol ini sudah tidak berlaku. Kirim fotonya lagi bila perlu."
KEPT = ("Baik, ingatan tidak dipakai; hasil baca tetap seperti terbaca. "
        "Kalau ada yang salah: salin teksnya, perbaiki, lalu kirim. Bot akan bertanya apakah perbaikan itu diingat.")
WAIT_SECONDS = 6 * 3600  # a question waiting for Ya / Ubah
READING_SECONDS = 2 * 3600  # a corrected form must follow its reading within this time
LIMIT = 100

_WAITING = {}  # token -> (user id, form, found, go coroutine function, created)
_READINGS = {}  # chat id -> (photo message id, form, created): the newest photo's reading


def configured_choice_memory():
    """On with barang masuk (the same database role); answers "belum dipasang" until migration 0031."""
    if os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") != "1":
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    return ChoiceMemory(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")))


def _prune(table, seconds):
    now = time.monotonic()
    for name, value in list(table.items()):
        if now - value[-1] > seconds:
            del table[name]
    while len(table) >= LIMIT:
        del table[next(iter(table))]


def remember_reading(chat_id, form, photo_id=0):
    """Keep the form a photo reading became, to compare with a corrected copy.

    Two photos read at once in one chat: only the newer photo's reading is kept,
    whichever finishes last, so a correction is never compared with another photo.
    """
    _prune(_READINGS, READING_SECONDS)
    held = _READINGS.get(chat_id)
    if held is not None and held[0] > photo_id:
        return
    _READINGS[chat_id] = (photo_id, form, time.monotonic())


async def recall_then(message, actor, memory, form, go, photo_id=None):
    """Run go(form) now, or after the Ya / Ubah press when the reading holds remembered words."""
    if photo_id is None:
        photo_id = getattr(message, "message_id", None)
    photo_id = photo_id if type(photo_id) is int else 0
    found = []
    if memory is not None:
        try:
            found = await asyncio.to_thread(memory.recall, actor, form)
        except Exception:
            found = []  # memories are a help; the reading goes on without them
    if not found:
        remember_reading(actor.chat_id, form, photo_id)
        await go(form)
        return
    _prune(_WAITING, WAIT_SECONDS)
    token = secrets.token_hex(12)
    _WAITING[token] = (actor.user_id, form, found, go, photo_id, time.monotonic())
    await _deliver(message.get_bot(), [Reply(actor.chat_id, question(found),
                                             (("✅ Ya", f"mu:y:{token}"), ("✏️ Ubah", f"mu:u:{token}")))])


def _actor(update, message):
    user, chat = update.effective_user, update.effective_chat
    if (user is None or chat is None or getattr(message, "forward_origin", None)
            or getattr(message, "sender_chat", None) or getattr(message, "via_bot", None)):
        return None
    return Actor(user.id, chat.id, chat.type, user.is_bot)


async def handle_choice_memory(update, memory):
    message = getattr(update, "message", None)
    if message is None or command_kind(getattr(message, "text", None)) is None:
        return False
    if memory is None:
        await message.reply_text(DISABLED, parse_mode=None)
        return True
    actor = _actor(update, message)
    if actor is None:
        await message.reply_text("Akses ditolak.", parse_mode=None)
        return True
    try:
        replies = await asyncio.to_thread(memory.handle, actor, message.text)
    except Exception:
        # Do not disclose database addresses or business data.
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    await _deliver(message.get_bot(), replies)
    return True


async def offer_choices(update, memory):
    """After a typed form: ask about each word the Owner corrected in the chat's last photo reading."""
    message = getattr(update, "message", None)
    text = getattr(message, "text", None)
    chat = getattr(update, "effective_chat", None)
    if memory is None or type(text) is not str or "\n" not in text.strip() or chat is None:
        return
    _prune(_READINGS, READING_SECONDS)
    reading = _READINGS.get(chat.id)
    if reading is None:
        return
    actor = _actor(update, message)
    if actor is None:
        return
    try:
        replies = await asyncio.to_thread(memory.offer, actor, reading[1], text)
    except Exception:
        return  # the form itself was already handled
    if replies:
        _READINGS.pop(chat.id, None)  # asked once per reading
        try:
            await _deliver(message.get_bot(), replies)
        except Exception:
            pass


async def handle_choice_memory_callback(update, memory):
    query = getattr(update, "callback_query", None)
    data = getattr(query, "data", None)
    if type(data) is not str:
        return False
    use, proposal, edit = USE.fullmatch(data), PROPOSAL.fullmatch(data), EDIT.fullmatch(data)
    if use is None and proposal is None and edit is None:
        return False
    await query.answer()
    message, user = query.message, query.from_user
    chat = getattr(message, "chat", None)
    bot = query.get_bot()
    if memory is None or user is None or chat is None:
        if chat is not None:
            await bot.send_message(chat.id, DISABLED if memory is None else "Akses ditolak.", parse_mode=None)
        return True
    actor = Actor(user.id, chat.id, chat.type, user.is_bot)
    if proposal is not None or edit is not None:
        try:
            replies = await asyncio.to_thread(memory.press, actor, data)
        except Exception:
            await bot.send_message(chat.id, FAILURE, parse_mode=None)
            return True  # the keyboard stays, so Ya can be pressed again
        await _deliver(bot, replies)
    else:
        waiting = _WAITING.get(use.group(2))
        if waiting is None or waiting[0] != actor.user_id or time.monotonic() - waiting[-1] > WAIT_SECONDS:
            await bot.send_message(chat.id, STALE_USE, parse_mode=None)
            return True
        del _WAITING[use.group(2)]
        _, form, found, go, photo_id, _ = waiting
        if use.group(1) == "y":
            form = apply(form, found)
            try:
                await asyncio.to_thread(memory.used, actor, found)
            except Exception:
                pass  # only the count; the reading goes on
        else:
            await bot.send_message(chat.id, KEPT, parse_mode=None)
        remember_reading(actor.chat_id, form, photo_id)
        await go(form)
    if edit is not None and edit.group(1) in "fu":
        return True  # a list of memories: another one may be picked
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass  # a stale keyboard is harmless: every press is rechecked
    return True
