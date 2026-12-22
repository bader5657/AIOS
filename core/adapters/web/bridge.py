"""Pesan web sebagai pesan Telegram (rencana W1a, docs/business/web.md).

The web page reuses the bot's own handlers unchanged: a typed line becomes a private-chat
message and a pressed button a callback query, from the signed-in person. What the handlers
send to that person's chat lands on the page instead; a message for anyone else (for example
the Owner told of an Admin's change) still goes out through the real bot.
"""
import itertools
import time

from core.app.business_members import web_only

MAX_ENTRIES = 200
MAX_FILES = 20
# Every reader that works in the background first says this (sales, products, PO, transfer proof, photo
# kind, ...); while it is the newest bot message the page reloads itself until the result is there.
WAIT_MARK = "tidak perlu kirim ulang"
WAIT_SECONDS = 12 * 60
VIDEO_WAIT_SECONDS = 45 * 60  # I6: a video is heard and summarized on the CPU; it may take half an hour
UPLOAD_MARK = "📎 "
FIRST_ANSWER_SECONDS = 60


_last_number = 0


def message_number():
    """The message_id the handlers see for a web message: always rising, also across pages and restarts,
    and above any Telegram message id of the same chat. Handlers refuse a message older than the newest
    they saw ("Pesan lama tidak berlaku"), and Telegram's ids were larger than the page's own 1, 2, 3."""
    global _last_number
    _last_number = max(int(time.time() * 1000), _last_number + 1)
    return _last_number


class Page:
    """The conversation shown on one session's page: text, buttons and files, oldest first."""

    def __init__(self):
        self.entries = []  # dicts: id, who ("aku"/"bot"), text, rows, file
        self.files = {}  # file id -> (filename, bytes)
        self.held = None  # A file nobody read, until its kind is chosen (rencana Q1e; server.py).
        self._ids = itertools.count(1)

    def add(self, who, text, rows=(), file=None):
        entry = {"id": next(self._ids), "who": who, "text": text or "", "rows": rows, "file": file,
                 "at": time.monotonic(), "mid": message_number()}
        self.entries.append(entry)
        del self.entries[:-MAX_ENTRIES]
        return entry

    def waiting(self, now=None):
        """Whether the bot is still working on something in the background: its newest message here is a
        "wait, no need to send again", at most 12 minutes old."""
        now = time.monotonic() if now is None else now
        newest = self.entries[-1] if self.entries else None
        if newest is not None and newest["who"] == "aku" and newest["text"].startswith(UPLOAD_MARK):
            # Just sent: the reader may not have answered yet.
            return now - newest["at"] < FIRST_ANSWER_SECONDS
        last = next((entry for entry in reversed(self.entries) if entry["who"] == "bot"), None)
        limit = VIDEO_WAIT_SECONDS if last is not None and last["text"].startswith("🎬 Video diterima") else WAIT_SECONDS
        return last is not None and WAIT_MARK in last["text"] and now - last["at"] < limit

    def entry(self, entry_id):
        return next((entry for entry in self.entries if entry["id"] == entry_id), None)

    def add_file(self, filename, data, caption):
        file_id = str(next(self._ids))
        self.files[file_id] = (filename, data)
        while len(self.files) > MAX_FILES:
            del self.files[next(iter(self.files))]
        return self.add("bot", caption or filename, file=(file_id, filename))

    def clear(self):
        self.entries.clear()
        self.files.clear()
        self.held = None


def button_rows(markup):
    """Inline buttons as ((label, callback data), ...) rows; other keyboards show nothing."""
    rows = getattr(markup, "inline_keyboard", None) or ()
    return tuple(tuple((str(button.text), button.callback_data) for button in row
                       if type(getattr(button, "callback_data", None)) is str) for row in rows)


class WebChat:
    type = "private"

    def __init__(self, chat_id):
        self.id = chat_id


class WebUser:
    is_bot = False
    first_name, last_name, username = "Web", None, None

    def __init__(self, user_id):
        self.id = user_id


class _SentMessage:
    def __init__(self, entry, chat):
        self.message_id, self.chat = entry["mid"], chat


class WebBot:
    def __init__(self, page, chat_id, real_bot):
        self.page, self.chat_id, self.real = page, chat_id, real_bot

    async def send_message(self, chat_id, text, reply_markup=None, **options):
        if chat_id == self.chat_id:
            return _SentMessage(self.page.add("bot", text, button_rows(reply_markup)), WebChat(chat_id))
        if self.real is None or web_only(chat_id):
            return None
        return await self.real.send_message(chat_id, text, reply_markup=reply_markup, **options)

    async def send_document(self, chat_id, document=None, filename=None, caption=None, **options):
        if chat_id != self.chat_id:
            if self.real is None or web_only(chat_id):
                return None
            return await self.real.send_document(chat_id, document=document, filename=filename,
                                                 caption=caption, **options)
        data = document if isinstance(document, (bytes, bytearray)) else getattr(document, "input_file_content", b"")
        return _SentMessage(self.page.add_file(filename or "berkas", bytes(data), caption), WebChat(chat_id))


class WebFile:
    """An uploaded photo, PDF or document, read the way the handlers read a Telegram file."""

    def __init__(self, data, file_name=None, mime_type=None):
        self._data, self.file_name, self.mime_type = bytes(data), file_name, mime_type
        self.file_size = len(self._data)

    async def get_file(self):
        return self

    async def download_as_bytearray(self):
        return bytearray(self._data)


class WebMessage:
    """A message on the page: what the person typed, or the bot's message a button sits on."""

    caption = photo = document = voice = audio = video = reply_to_message = None
    forward_origin = sender_chat = via_bot = None

    def __init__(self, bot, user, text, message_id=0, photo=None, document=None):
        self._bot, self.from_user, self.text, self.message_id = bot, user, text, message_id
        self.chat = WebChat(user.id)
        if photo is not None or document is not None:
            # As in Telegram: a photo or file carries its words as a caption, not as text.
            self.photo, self.document, self.caption, self.text = photo, document, text or None, None

    def get_bot(self):
        return self._bot

    async def reply_text(self, text, reply_markup=None, **options):
        return await self._bot.send_message(self.chat.id, text, reply_markup=reply_markup, **options)

    async def reply_document(self, document=None, filename=None, caption=None, **options):
        return await self._bot.send_document(self.chat.id, document=document, filename=filename, caption=caption)


class WebQuery:
    def __init__(self, bot, user, data, entry):
        self._bot, self.from_user, self.data, self._entry = bot, user, data, entry
        self.message = WebMessage(bot, user, entry["text"], entry["mid"])

    def get_bot(self):
        return self._bot

    async def answer(self, *args, **options):
        return True

    async def edit_message_text(self, text, reply_markup=None, **options):
        self._entry["text"], self._entry["rows"] = text, button_rows(reply_markup)
        return True

    async def edit_message_reply_markup(self, reply_markup=None, **options):
        self._entry["rows"] = button_rows(reply_markup)
        return True


class WebUpdate:
    edited_message = None

    def __init__(self, user, message=None, query=None):
        self.effective_user, self.message, self.callback_query = user, message, query
        self.effective_chat = message.chat if message is not None else query.message.chat
        self.effective_message = message if message is not None else query.message


def typed(page, user_id, text, real_bot):
    """The update for a typed line; the line shows on the page first."""
    bot, user = WebBot(page, user_id, real_bot), WebUser(user_id)
    entry = page.add("aku", text)
    return WebUpdate(user, message=WebMessage(bot, user, text, entry["mid"])), bot


def uploaded(page, user_id, file, caption, real_bot):
    """The update for an uploaded photo (a JPG/PNG/WEBP picture), PDF or other file (Word, Excel, CSV, text; I4),
    with its caption."""
    bot, user = WebBot(page, user_id, real_bot), WebUser(user_id)
    mime = file.mime_type or ""
    if mime.startswith("video/"):
        # I6: a video file, for 🎬 Memahami video.
        entry = page.add("aku", f"{UPLOAD_MARK}🎬 {file.file_name}")
        message = WebMessage(bot, user, None, entry["mid"])
        message.video = file
        return WebUpdate(user, message=message), bot
    if mime.startswith("audio/"):
        # I3: a recording from 🎤 Rekam suara (or a sound file) is a voice message, heard as a typed line.
        entry = page.add("aku", f"{UPLOAD_MARK}🎤 Pesan suara")
        message = WebMessage(bot, user, None, entry["mid"])
        message.voice = file
        return WebUpdate(user, message=message), bot
    entry = page.add("aku", f"{UPLOAD_MARK}{file.file_name}" + (f"\n{caption}" if caption else ""))
    picture = mime.startswith("image/")
    message = WebMessage(bot, user, caption, entry["mid"], photo=[file] if picture else None,
                         document=None if picture else file)
    return WebUpdate(user, message=message), bot


def pressed(page, user_id, entry_id, data, real_bot):
    """The update for a pressed button, or None when that button is no longer on the page."""
    entry = page.entry(entry_id)
    if entry is None or not any(data == value for row in entry["rows"] for _, value in row):
        return None, None
    bot, user = WebBot(page, user_id, real_bot), WebUser(user_id)
    return WebUpdate(user, query=WebQuery(bot, user, data, entry)), bot
