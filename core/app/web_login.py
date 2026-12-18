"""Masuk ke web AIOS (rencana W1a dan W2, docs/business/web.md).

Owner 2026-12-18: "buat tanpa telegram sama sekali ... semua running di web". With migration 0036
everyone on the business (Owner, Admin, Karyawan) signs in with a username and a password; sessions
are kept in the database by the hash of their token, so a restart does not sign anyone out.

- The password is kept only as a scrypt hash. Five wrong passwords lock the account for 15 minutes;
  a wrong username costs the same time as a wrong password.
- The Owner gives each Admin and Karyawan a temporary password on the Pengguna page; they choose
  their own at the first sign-in. A new password ends every session of that person.
- `web` in a private chat with the bot still sends a one-time link (ten minutes): the way in before
  an account exists, and the way back in after a forgotten password.
- Every request checks the person's role again, so someone removed from the business is out at once.
"""
import hashlib
import hmac
import re
import secrets
import time
from dataclasses import dataclass, field

from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import ROLE_NAMES, _access, operator_reference

COMMANDS = frozenset({"web", "buka web", "masuk web", "/web"})
LINK_SECONDS = 600
SESSION_SECONDS = 12 * 3600
ROLES = ("owner", "admin", "karyawan")
ROLE_LABELS = {"owner": "Owner", **ROLE_NAMES}
MAX_LINKS = 50
MAX_SESSIONS = 200
LOCK_AFTER = 5
LOCK_MINUTES = 15
MIN_PASSWORD = 8
MAX_PASSWORD = 128
USERNAME = re.compile(r"[a-z0-9._-]{3,32}")
SCRYPT = (2 ** 14, 8, 1)

LINK_TEXT = ("🌐 Tautan masuk web AIOS (sekali pakai, berlaku 10 menit):\n{url}\n\n"
             "Buka di Chrome, lalu tekan Masuk. Jangan teruskan tautan ini ke orang lain.")
NO_ADDRESS = "Web AIOS belum dipasang di server (alamat web belum diisi)."
WRONG = "Nama pengguna atau kata sandi salah."
LOCKED = f"Terlalu banyak salah. Coba lagi {LOCK_MINUTES} menit lagi, atau masuk lewat `web` di bot."
NOT_READY = "Akun web belum dipasang di server (migrasi 0036)."


def command_kind(text):
    return "link" if type(text) is str and " ".join(text.split()).casefold() in COMMANDS else None


def hash_password(password, salt=None):
    salt = salt if salt is not None else secrets.token_bytes(16)
    n, r, p = SCRYPT
    digest = hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, dklen=32)
    return f"scrypt${n}${r}${p}${salt.hex()}${digest.hex()}"


def check_password(password, stored):
    try:
        _, n, r, p, salt, digest = stored.split("$")
        found = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p),
                               dklen=len(bytes.fromhex(digest)))
    except (ValueError, AttributeError):
        return False
    return hmac.compare_digest(found.hex(), digest)


_DUMMY = hash_password("bukan-kata-sandi", b"0" * 16)


def password_problem(password):
    if type(password) is not str or len(password) < MIN_PASSWORD:
        return f"Kata sandi paling sedikit {MIN_PASSWORD} huruf/angka."
    if len(password) > MAX_PASSWORD:
        return f"Kata sandi paling banyak {MAX_PASSWORD} huruf/angka."
    if password.isdigit() or len(set(password)) < 4:
        return "Kata sandi terlalu mudah ditebak; pakai campuran huruf dan angka."
    return None


def clean_username(username):
    name = (username or "").strip().casefold()
    return name if USERNAME.fullmatch(name) else None


def _person(tx, user_id):
    """(role, name) of someone on the business, read in the caller's transaction; else None."""
    if type(user_id) is not int or user_id <= 0:
        return None
    access = _access(tx, user_id)
    if access is None or access[0] not in ROLES:
        return None
    return access[0], access[1] or ROLE_LABELS[access[0]]


def _hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass
class Session:
    sid: str
    user_id: int
    csrf: str
    expires: float
    role: str = "owner"
    name: str = ""
    must_change: bool = False
    stored: bool = False  # In the database (0036), not only in memory.
    state: dict = field(default_factory=dict)  # Pesan dan berkas halaman (adapter web).


class WebLogin:
    def __init__(self, transactions, base_url, clock=time.monotonic):
        self._transactions = transactions
        self._base_url = (base_url or "").rstrip("/")
        self._clock = clock
        self._links = {}  # token -> (user_id, expires)
        self._sessions = {}  # sid -> Session: link sessions, and the page state of stored ones

    # ---- `web` in the chat ----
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

    # ---- Who may use the web ----
    def person(self, user_id):
        """(role, name) of someone on the business, else None."""
        if type(user_id) is not int or user_id <= 0:
            return None
        with self._transactions() as tx:
            return _person(tx, user_id)

    def allowed(self, user_id):
        return self.person(user_id) is not None

    def ready(self):
        with self._transactions() as tx:
            return tx.web_accounts_ready()

    # ---- Signing in ----
    def redeem(self, token):
        """A session for a valid, unused link; None otherwise. The link is spent either way."""
        now = self._clock()
        self._drop_old(now)
        found = self._links.pop(token, None) if type(token) is str else None
        if found is None or found[1] <= now:
            return None
        person = self.person(found[0])
        if person is None:
            return None
        with self._transactions() as tx:
            ready = tx.web_accounts_ready()
            account = tx.web_account(user_id=found[0]) if ready else None
            if account is not None:
                return self._stored(tx, found[0], person, account[3])
        # No account yet: a session in memory, sent to Akun saya to choose a username and a password.
        return self._remember(Session(secrets.token_urlsafe(32), found[0], secrets.token_urlsafe(24),
                                      now + SESSION_SECONDS, person[0], person[1], must_change=ready))

    def login(self, username, password):
        """(session, None) or (None, the reason shown)."""
        name = clean_username(username)
        with self._transactions() as tx:
            if not tx.web_accounts_ready():
                return None, NOT_READY
            account = tx.web_account(username=name) if name else None
            if account is None:
                check_password(password or "", _DUMMY)  # The same time as a wrong password.
                return None, WRONG
            if account[5]:
                return None, LOCKED
            if not check_password(password or "", account[2]):
                tx.web_login_failed(account[0], LOCK_AFTER, LOCK_MINUTES)
                return None, WRONG
            # The same transaction: every transaction holds one lock, so a second one here would wait
            # for this one forever (and with it the bot).
            person = _person(tx, account[0])
            if person is None:
                return None, WRONG
            tx.web_login_passed(account[0])
            return self._stored(tx, account[0], person, account[3]), None

    def _stored(self, tx, user_id, person, must_change):
        sid, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
        tx.add_web_session(_hash_token(sid), user_id, csrf, SESSION_SECONDS)
        return self._remember(Session(sid, user_id, csrf, self._clock() + SESSION_SECONDS, person[0], person[1],
                                      must_change, stored=True))

    def _remember(self, session):
        while len(self._sessions) >= MAX_SESSIONS:
            del self._sessions[min(self._sessions, key=lambda sid: self._sessions[sid].expires)]
        self._sessions[session.sid] = session
        return session

    def session(self, sid):
        """The live session of a person who may still use the web; None otherwise."""
        if type(sid) is not str or not sid or len(sid) > 100:
            return None
        now = self._clock()
        session = self._sessions.get(sid)
        if session is not None and session.expires <= now:
            self._sessions.pop(sid, None)
            return None
        if session is None or session.stored:
            with self._transactions() as tx:
                found = tx.web_session(_hash_token(sid)) if tx.web_accounts_ready() else None
            if found is None:
                self._sessions.pop(sid, None)
                return None
            if session is None:
                session = self._remember(Session(sid, found[0], found[1], now + SESSION_SECONDS, stored=True))
            session.must_change = found[2]
        person = self.person(session.user_id)
        if person is None:
            self.end(sid)
            return None
        session.role, session.name = person
        return session

    def end(self, sid):
        session = self._sessions.pop(sid, None)
        if type(sid) is str and (session is None or session.stored):
            with self._transactions() as tx:
                if tx.web_accounts_ready():
                    tx.end_web_session(_hash_token(sid))

    # ---- Accounts ----
    def account(self, user_id):
        """(username, must_change) of a person's account, else None."""
        with self._transactions() as tx:
            if not tx.web_accounts_ready():
                return None
            found = tx.web_account(user_id=user_id)
        return None if found is None else (found[1], found[3])

    def set_own(self, session, username, current, new, repeat):
        """A person chooses their username and password. Returns (new session or None, problem or None)."""
        name = clean_username(username)
        if name is None:
            return None, "Nama pengguna 3–32 huruf kecil, angka, titik, minus atau garis bawah."
        if new != repeat:
            return None, "Kata sandi baru dan ulangannya tidak sama."
        problem = password_problem(new)
        if problem:
            return None, problem
        with self._transactions() as tx:
            if not tx.web_accounts_ready():
                return None, NOT_READY
            account = tx.web_account(user_id=session.user_id)
            # Someone already signed in with a password proves it again; a link session or a
            # temporary password does not need to.
            if account is not None and not account[3] and session.stored and not check_password(current or "",
                                                                                                    account[2]):
                return None, "Kata sandi sekarang salah."
            if tx.username_taken(name, session.user_id):
                return None, "Nama pengguna itu sudah dipakai orang lain."
            tx.save_web_account(session.user_id, name, hash_password(new), False,
                                operator_reference(session.user_id))
            person = _person(tx, session.user_id)
            if person is None:
                return None, DENIED
            self._sessions.pop(session.sid, None)
            fresh = self._stored(tx, session.user_id, person, False)
        fresh.state = session.state
        return fresh, None

    def people(self, session):
        """[(user_id, role label, name, username or None)] for the Owner's Pengguna page."""
        if session.role != "owner":
            return []
        with self._transactions() as tx:
            ready = tx.web_accounts_ready()
            rows = []
            for user_id, role, name in tx.web_people():
                account = tx.web_account(user_id=user_id) if ready else None
                rows.append((user_id, ROLE_LABELS.get(role, role), name, account[1] if account else None))
        return rows

    def give_password(self, session, user_id, username):
        """The Owner gives someone a temporary password. Returns (password, None) or (None, problem)."""
        if session.role != "owner":
            return None, DENIED
        name = clean_username(username)
        if name is None:
            return None, "Nama pengguna 3–32 huruf kecil, angka, titik, minus atau garis bawah."
        if user_id == session.user_id:
            return None, "Kata sandi Owner diganti di Akun saya."
        if self.person(user_id) is None:
            return None, "Orang itu tidak terdaftar sebagai Admin atau Karyawan."
        password = "-".join(secrets.token_hex(2) for _ in range(3))
        with self._transactions() as tx:
            if not tx.web_accounts_ready():
                return None, NOT_READY
            if tx.username_taken(name, user_id):
                return None, "Nama pengguna itu sudah dipakai orang lain."
            tx.save_web_account(user_id, name, hash_password(password), True, operator_reference(session.user_id))
        for sid in [sid for sid, kept in self._sessions.items() if kept.user_id == user_id]:
            del self._sessions[sid]
        return password, None

    def _drop_old(self, now):
        for token in [token for token, (_, expires) in self._links.items() if expires <= now]:
            del self._links[token]
        for sid in [sid for sid, session in self._sessions.items() if session.expires <= now]:
            del self._sessions[sid]
