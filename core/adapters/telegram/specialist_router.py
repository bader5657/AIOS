"""Thin Telegram transport for the Specialist Router (rencana R1b, docs/business/orkestrator.md).

Off unless AIOS_ROUTER_ENABLED=1 (and the Otak, AIOS_BRAIN_ENABLED=1, which
it shares its models with). Off, every input goes exactly as today.

On, every input of the Owner or an Admin in a private chat comes through
`handle_router` first (Owner 2026-12-17: "admin dan owner"); Karyawan and
others keep today's path. Only the Owner changes data through the Router. The Router only
directs:
- a typed command, a captioned photo, a bank PDF or a transfer receipt goes
  through main's business chain as today (`business`); a mutasi or transfer
  receipt there is read by the local AI only (Keuangan);
- a photo without a caption goes to the pengenal jenis foto Q1 (`photo`),
  unchanged; after Ya it follows Q1/Q2's own path;
- any other sentence goes to the Router's model (Claude first, the local AI as
  fallback; money talk local only). The commands it picks go through the same
  business chain; two read commands come back as one combined answer.
"""
import asyncio
import os

from core.adapters.telegram.admin_brain import CommandMessage, CommandUpdate, _plain_sentence, brain_model
from core.adapters.telegram.business_members import FAILURE, _deliver
from core.adapters.telegram.finance_import import _pdf
from core.adapters.telegram.goods_receipt import _has_picture, _picture
from core.app.customer_registration import Actor
from core.app.specialist_router import (
    BUTTON, FOTO, KEUANGAN, MUTASI, PENGENAL, TEKS, THINKING, SpecialistRouter, agent_for, combined_messages, input_kind,
    record,
)
from core.app.transfer_proof import caption_direction, is_photo_request


def configured_specialist_router(memory=None):
    """Needs the Otak (its models and role tables); `memory` is the M2 choice memory, read before a proposal."""
    if (os.environ.get("AIOS_ROUTER_ENABLED") != "1" or os.environ.get("AIOS_BRAIN_ENABLED") != "1"
            or os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") != "1"):
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    return SpecialistRouter(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")),
                            brain_model(), memory)


def _actor(user, chat):
    return Actor(user.id, chat.id, chat.type, user.is_bot)


async def router_user(update, router):
    """True when the Router takes this update: it is on and the sender is the Owner or an Admin in a private chat."""
    message = getattr(update, "message", None)
    user, chat = getattr(update, "effective_user", None), getattr(update, "effective_chat", None)
    if router is None or message is None or user is None or chat is None:
        return False
    try:
        return await asyncio.to_thread(router.serves, _actor(user, chat)) is True
    except Exception:
        return False  # today's path still answers


def kind_of(message):
    """teks, foto or mutasi, for the decision log and the route."""
    caption = getattr(message, "caption", None)
    return input_kind(
        text=getattr(message, "text", None), caption=caption,
        picture=_has_picture(message) and _picture(message) is not None,
        pdf=_pdf(message) is not None,
        transfer_caption=is_photo_request(caption) or caption_direction(caption) is not None)


async def handle_router(update, router, business, photo):
    """True when the Router passed the input on (call `router_user` first).

    business(update) -> bool: main's business chain; photo(update) -> bool: the pengenal jenis foto Q1."""
    message, user, chat = update.message, update.effective_user, update.effective_chat
    kind = kind_of(message)
    if await business(update):
        text = getattr(message, "text", None) or getattr(message, "caption", None) or ""
        record(kind, KEUANGAN if kind == MUTASI else agent_for(text))
        return True
    if kind == FOTO and await photo(update):
        record(FOTO, PENGENAL)
        return True
    if kind != TEKS or not _plain_sentence(message):
        return False  # archived as today; a mutasi is never sent to an AI here
    await message.reply_text(THINKING, parse_mode=None)
    try:
        outcome = await asyncio.to_thread(router.think, _actor(user, chat), message.text)
        await _deliver(message.get_bot(), list(outcome.replies))
    except Exception:
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    await run(outcome, message, user, chat, business)
    return True


class Capture:
    """A bot that keeps plain answers for the combined message; buttons and files still go out at once."""

    def __init__(self, bot):
        self._bot, self.texts = bot, []

    async def send_message(self, chat_id, text, reply_markup=None, **options):
        if reply_markup is None:
            self.texts.append(text)
            return None
        return await self._bot.send_message(chat_id, text, reply_markup=reply_markup, **options)

    def __getattr__(self, name):
        return getattr(self._bot, name)


class CapturedMessage(CommandMessage):
    def __init__(self, message, text, user, capture):
        super().__init__(message, text, user)
        self._capture = capture

    async def reply_text(self, text, reply_markup=None, **options):
        if reply_markup is None:
            self._capture.texts.append(text)
            return None
        return await self._message.reply_text(text, reply_markup=reply_markup, **options)

    def get_bot(self):
        return self._capture


async def run(outcome, message, user, chat, business):
    """Put the chosen commands through the business chain; two read commands become one message."""
    if not outcome.runs:
        return
    if not outcome.combine:
        for command in outcome.runs:
            await business(CommandUpdate(CommandMessage(message, command, user), user, chat))
        return
    bot = message.get_bot()
    parts = []
    for command, agent in zip(outcome.runs, outcome.agents):
        capture = Capture(bot)
        try:
            handled = await business(CommandUpdate(CapturedMessage(message, command, user, capture), user, chat))
        except Exception:
            handled = False
        parts.append((agent, command, capture.texts if handled else []))
    for text in combined_messages(parts):
        await bot.send_message(chat.id, text, parse_mode=None)


async def handle_router_callback(update, router, business):
    query = getattr(update, "callback_query", None)
    data = getattr(query, "data", None)
    if type(data) is not str or not BUTTON.fullmatch(data):
        return False
    await query.answer()
    message, user = query.message, query.from_user
    chat = getattr(message, "chat", None)
    bot = query.get_bot()
    if router is None or user is None or chat is None:
        if chat is not None:
            await bot.send_message(chat.id, "Specialist Router belum aktif." if router is None else "Akses ditolak.",
                                   parse_mode=None)
        return True
    try:
        outcome = await asyncio.to_thread(router.press, _actor(user, chat), data)
        await _deliver(bot, list(outcome.replies))
    except Exception:
        await bot.send_message(chat.id, FAILURE, parse_mode=None)
        return True
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass  # a stale keyboard is harmless: a token is used once
    await run(outcome, message, user, chat, business)
    return True
