"""Thin Telegram transport for the Otak Admin usaha (rencana O1).

`route(update)` is main's business chain: the command the Brain chose goes
through the same handlers as a typed one, in a message that carries the
command as its text and answers in the same chat.
"""
import asyncio
import os

from core.adapters.telegram.business_members import FAILURE, _deliver
from core.app.admin_brain import RUN, THINKING, AdminBrain, ModelChain
from core.app.customer_registration import Actor


def configured_admin_brain():
    # Needs the role tables (goods receipt) and the local Ollama container
    # (the fallback when an Anthropic key makes Claude answer first).
    if os.environ.get("AIOS_BRAIN_ENABLED") != "1" or os.environ.get("AIOS_GOODS_RECEIPT_ENABLED") != "1":
        return None
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    return AdminBrain(PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL")),
                      brain_model())


def brain_model():
    """The local model, behind Claude when an Anthropic key is set (also used by the Specialist Router)."""
    from core.adapters.ollama_admin_brain import OllamaAdminBrainModel
    model = OllamaAdminBrainModel(
        os.environ.get("AIOS_BRAIN_OLLAMA_URL") or os.environ.get("AIOS_GOODS_RECEIPT_PHOTO_OLLAMA_URL"),
        os.environ.get("AIOS_BRAIN_MODEL"), keep_alive=os.environ.get("AIOS_BRAIN_KEEP_ALIVE"))
    key = os.environ.get("AIOS_ANTHROPIC_API_KEY")
    if key:
        # Claude first (fast), the local model when Claude does not answer.
        from core.adapters.claude import ClaudeAdminBrainModel
        # Money talk stays on this server (keuangan, rencana K1-a): local model only.
        from core.app.finance import private_sentence
        model = ModelChain(ClaudeAdminBrainModel(key, os.environ.get("AIOS_ANTHROPIC_MODEL")), model,
                           keep_local=private_sentence)
    return model


class CommandMessage:
    """The original message with the chosen command as its text, from the person who asked."""

    def __init__(self, message, text, user):
        self._message, self.text, self.from_user = message, text, user
        self.caption = self.photo = self.document = self.reply_to_message = None
        self.forward_origin = self.sender_chat = self.via_bot = None

    def __getattr__(self, name):
        return getattr(self._message, name)


class CommandUpdate:
    def __init__(self, message, user, chat):
        self.message, self.effective_user, self.effective_chat = message, user, chat
        self.edited_message = self.callback_query = None
        self.effective_message = message


def _actor(user, chat):
    return Actor(user.id, chat.id, chat.type, user.is_bot)


def _plain_sentence(message):
    text = getattr(message, "text", None)
    return (type(text) is str and text.strip() and not text.lstrip().startswith("/")
            and getattr(message, "forward_origin", None) is None
            and getattr(message, "sender_chat", None) is None
            and getattr(message, "via_bot", None) is None)


async def handle_admin_brain(update, brain, route):
    """True when the Brain answered a sentence no command understood."""
    message = getattr(update, "message", None)
    user, chat = getattr(update, "effective_user", None), getattr(update, "effective_chat", None)
    if brain is None or message is None or user is None or chat is None or not _plain_sentence(message):
        return False
    actor = _actor(user, chat)
    try:
        refusal = await asyncio.to_thread(brain.allowed, actor)
    except Exception:
        return False  # The generic path still answers.
    if refusal is not None:
        return False  # Karyawan and others keep today's answer.
    await message.reply_text(THINKING, parse_mode=None)
    try:
        outcome = await asyncio.to_thread(brain.think, actor, message.text)
        await _deliver(message.get_bot(), list(outcome.replies))
    except Exception:
        await message.reply_text(FAILURE, parse_mode=None)
        return True
    if outcome.run:
        await route(CommandUpdate(CommandMessage(message, outcome.run, user), user, chat))
    return True


async def handle_admin_brain_callback(update, brain, route):
    query = getattr(update, "callback_query", None)
    data = getattr(query, "data", None)
    if type(data) is not str or not RUN.fullmatch(data):
        return False
    await query.answer()
    message, user = query.message, query.from_user
    chat = getattr(message, "chat", None)
    bot = query.get_bot()
    if brain is None or user is None or chat is None:
        if chat is not None:
            await bot.send_message(chat.id, "Otak belum aktif." if brain is None else "Akses ditolak.",
                                   parse_mode=None)
        return True
    try:
        outcome = await asyncio.to_thread(brain.press, _actor(user, chat), data)
        await _deliver(bot, list(outcome.replies))
    except Exception:
        await bot.send_message(chat.id, FAILURE, parse_mode=None)
        return True
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass  # A stale keyboard is harmless: a token is used once.
    if outcome.run:
        await route(CommandUpdate(CommandMessage(message, outcome.run, user), user, chat))
    return True
