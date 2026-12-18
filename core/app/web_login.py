"""Masuk ke web AIOS lewat Telegram (rencana W1a, Owner 2026-12-18: "buat lewat web saja",
dibuka di browser biasa; docs/business/web.md).

No new password: the Owner or an Admin types `web` to the bot in a private chat and gets a
link that works once, for ten minutes. Opening it starts a web session of twelve hours. Each
request checks the role again, so an Admin who is removed loses the web at once. Links and
sessions live only in memory: a restart signs everyone out, nothing is stored in the database.
"""
import secrets
import time
from dataclasses import dataclass, field

from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import _access

COMMANDS = frozenset({"web", "buka web", "masuk web", "/web"})
LINK_SECONDS = 600
SESSION_SECONDS = 12 * 3600
ROLES = ("owner", "admin")
MAX_LINKS = 50
MAX_SESSIONS = 50

LINK_TEXT = ("🌐 Tautan masuk web AIOS (sekali pakai, berlaku 10 menit):\n{url}\n\n"
             "Buka di Chrome, lalu tekan Masuk. Jangan teruskan tautan ini ke orang lain.")
NO_ADDRESS = "Web AIOS belum dipasang di server (alamat web belum diisi)."


def command_kind(text):
    return "link" if type(text) is str and " ".join(text.split()).casefold() in COMMANDS else None


@dataclass
class Session:
    sid: str
    user_id: int
    csrf: str
    expires: float
    state: dict = field(default_factory=dict)  # Pesan dan berkas halaman (adapter web).


class WebLogin:
    def __init__(self, transactions, base_url, clock=time.monotonic):
        self._transactions = transactions
        self._base_url = (base_url or "").rstrip("/")
        self._clock = clock
        self._links = {}  # token -> (user_id, expires)
        self._sessions = {}  # sid -> Session

    def handle(self, actor, text):
        """The sign-in link for `web`; None for any other text."""
        if command_kind(text) is None:
            return None
        if not _private(actor):
            chat = getattr(actor, "chat_id", None)
            return [Reply(chat, DENIED)] if type(chat) is int else []
        if not self.allowed(actor.user_id):
            return [Reply(actor.chat_id, DENIED)]
        if not self._base_url.startswith("https://"):
            return [Reply(actor.chat_id, NO_ADDRESS)]
        now = self._clock()
        self._drop_old(now)
        for token in [token for token, (user, _) in self._links.items() if user == actor.user_id]:
            del self._links[token]  # Only the newest link works.
        while len(self._links) >= MAX_LINKS:
            del self._links[next(iter(self._links))]
        token = secrets.token_urlsafe(32)
        self._links[token] = (actor.user_id, now + LINK_SECONDS)
        return [Reply(actor.chat_id, LINK_TEXT.format(url=f"{self._base_url}/masuk?t={token}"))]

    def allowed(self, user_id):
        if type(user_id) is not int or user_id <= 0:
            return False
        with self._transactions() as tx:
            access = _access(tx, user_id)
        return access is not None and access[0] in ROLES

    def redeem(self, token):
        """A new session for a valid, unused link; None otherwise. The link is spent either way."""
        now = self._clock()
        self._drop_old(now)
        found = self._links.pop(token, None) if type(token) is str else None
        if found is None or found[1] <= now or not self.allowed(found[0]):
            return None
        while len(self._sessions) >= MAX_SESSIONS:
            del self._sessions[min(self._sessions, key=lambda sid: self._sessions[sid].expires)]
        session = Session(secrets.token_urlsafe(32), found[0], secrets.token_urlsafe(24), now + SESSION_SECONDS)
        self._sessions[session.sid] = session
        return session

    def session(self, sid):
        """The live session of a person who may still use the web; None otherwise."""
        now = self._clock()
        session = self._sessions.get(sid) if type(sid) is str else None
        if session is None:
            return None
        if session.expires <= now or not self.allowed(session.user_id):
            self._sessions.pop(sid, None)
            return None
        return session

    def end(self, sid):
        self._sessions.pop(sid, None)

    def _drop_old(self, now):
        for token in [token for token, (_, expires) in self._links.items() if expires <= now]:
            del self._links[token]
        for sid in [sid for sid, session in self._sessions.items() if session.expires <= now]:
            del self._sessions[sid]
