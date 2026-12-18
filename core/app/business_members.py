"""Admin / Karyawan registration by the Owner ("sistem peran", tahap 3a).

Someone sends `daftar` in a private chat with the bot; the Owner gets the
request with buttons and allows it as Karyawan or Admin, or refuses it. The
Owner sends `pengguna` to see everyone and revoke access. Only the Owner
manages people (Owner decision 2026-12-05). The Owner row itself
(business_owner) is never written here.

One transaction per request; the replies are returned for the transport to
send after the transaction commits.
"""
from dataclasses import dataclass, field
from datetime import timedelta
import re
import secrets
import unicodedata

from core.app.customer_registration import Actor

ROLE_NAMES = {"karyawan": "Karyawan", "admin": "Admin"}
REQUEST_COMMANDS = {"daftar"}
LIST_COMMANDS = {"pengguna", "daftar pengguna"}
RETRY_AFTER = timedelta(hours=24)  # after a refusal or revocation
MAX_PENDING = 10  # requests waiting for the Owner, from everyone together
LIST_LIMIT = 20
NAME_LIMIT = 80
# Telegram callback_data is at most 64 bytes; the longest is 42. The last
# number is the request it belongs to, so an old button never acts on a new one.
CALLBACK = re.compile(r"pg:(karyawan|admin|tolak|cabut):([1-9][0-9]{0,18}):([1-9][0-9]{0,9})")
STALE = "Tombol ini sudah tidak berlaku. Ketik pengguna untuk melihat keadaan terbaru."
DENIED = "Akses ditolak."
WELCOME = ("Yang bisa dipakai: ketik catat barang masuk (atau kirim foto surat jalan dengan "
           "keterangan catat barang masuk), ketik stok untuk melihat stok, dan ketik "
           "catat pelanggan untuk mencatat pelanggan.")
PRIVATE_ONLY = "Pendaftaran hanya lewat chat pribadi dengan bot."


@dataclass(frozen=True)
class Reply:
    chat_id: int
    text: str
    # ((label, callback data), ...) on one row, or a tuple of such rows.
    buttons: tuple = field(default=())
    force_reply: bool = False  # Telegram opens a reply to this message


def command_kind(text):
    if type(text) is not str:
        return None
    command = " ".join(text.split()).casefold()
    if command in REQUEST_COMMANDS:
        return "request"
    if command in LIST_COMMANDS:
        return "list"
    return None


# Rencana W4: people added on the web have no Telegram account. Their number is taken from a range no
# Telegram account uses (Telegram's are below 2**52), so every rule keyed by the person number stays the
# same, and nothing is ever sent to them through Telegram.
WEB_ID_BASE = 9_000_000_000_000_000
WEB_ROLES = ("admin", "karyawan")


def web_only(user_id):
    """Whether a person number belongs to someone added on the web (no Telegram)."""
    return type(user_id) is int and user_id >= WEB_ID_BASE


def clean_name(name):
    """A display name safe to store and show: no control characters, bounded."""
    text = "".join(" " if unicodedata.category(c).startswith("C") else c for c in str(name or ""))
    text = " ".join(text.split())[:NAME_LIMIT].strip()
    return text or "Tanpa nama"


def _positive_id(value):
    return type(value) is int and 0 < value < 2**63


def _private(actor):
    return (isinstance(actor, Actor) and _positive_id(actor.user_id)
            and actor.chat_type == "private" and actor.chat_id == actor.user_id
            and actor.is_bot is False)


def pending_buttons(user_id, request_no):
    return (("✅ Izinkan Karyawan", f"pg:karyawan:{user_id}:{request_no}"),
            ("⭐ Izinkan Admin", f"pg:admin:{user_id}:{request_no}"),
            ("❌ Tolak", f"pg:tolak:{user_id}:{request_no}"))


def active_buttons(user_id, request_no):
    return (("🚫 Cabut akses", f"pg:cabut:{user_id}:{request_no}"),)


class BusinessMembers:
    def __init__(self, transactions):
        self._transactions = transactions

    def handle(self, actor, text, name=None):
        """Replies for `daftar` / `pengguna`; None for any other text."""
        kind = command_kind(text)
        if kind is None:
            return None
        if not _private(actor):
            chat = getattr(actor, "chat_id", None)
            return [Reply(chat, PRIVATE_ONLY)] if type(chat) is int else []
        with self._transactions() as tx:
            owner_id = self._owner(tx)
            if kind == "list":
                if actor.user_id != owner_id:
                    return [Reply(actor.chat_id, DENIED)]
                return self._list(tx, owner_id)
            return self._request(tx, actor, owner_id, clean_name(name))

    def decide(self, actor, data):
        """Replies for an Owner button press; None if the data is not ours."""
        match = CALLBACK.fullmatch(data) if type(data) is str else None
        if match is None or not _positive_id(int(match.group(2))) or int(match.group(3)) >= 2**31:
            return None
        action, user_id, request_no = match.group(1), int(match.group(2)), int(match.group(3))
        if not _private(actor):
            return [Reply(actor.chat_id, DENIED)] if type(getattr(actor, "chat_id", None)) is int else []
        with self._transactions() as tx:
            if actor.user_id != self._owner(tx):
                return [Reply(actor.chat_id, DENIED)]
            member = tx.member(user_id)
            if member is None:
                return [Reply(actor.chat_id, "Pengguna tidak ditemukan.")]
            if member["request_no"] != request_no:
                return [Reply(actor.chat_id, STALE)]
            name = member["display_name"]
            if action == "cabut":
                if member["status"] != "active":
                    return [Reply(actor.chat_id, f"{name}: {self._state(member)}. Tidak ada yang diubah.")]
                tx.decide(user_id, "revoked", member["role"])
                tx.event(user_id, "revoke", member["role"], actor.user_id)
                return [Reply(actor.chat_id, f"Akses {name} sudah dicabut."),
                        Reply(user_id, "Akses Anda ke AIOS sudah dicabut oleh Owner.")]
            if member["status"] != "pending":
                return [Reply(actor.chat_id, f"{name}: {self._state(member)}. Tidak ada yang diubah.")]
            if action == "tolak":
                tx.decide(user_id, "rejected", None)
                tx.event(user_id, "reject", None, actor.user_id)
                return [Reply(actor.chat_id, f"Permintaan {name} ditolak."),
                        Reply(user_id, "Permintaan akses Anda ditolak oleh Owner.")]
            role = ROLE_NAMES[action]
            tx.decide(user_id, "active", action)
            tx.event(user_id, "approve", action, actor.user_id)
            return [Reply(actor.chat_id, f"{name} sekarang terdaftar sebagai {role}."),
                    Reply(user_id, f"Akses Anda disetujui Owner. Anda terdaftar sebagai {role}.\n" + WELCOME)]

    # ---- The web's Pengguna page (W4) ----
    def add_web_person(self, owner_user_id, name, role):
        """The Owner adds an Admin or Karyawan who has no Telegram. (person number, None) or (None, problem)."""
        name = clean_name(name)
        if role not in WEB_ROLES:
            return None, "Pilih peran: Admin atau Karyawan."
        if name == "Tanpa nama" or len(name) < 2:
            return None, "Isi nama orangnya."
        with self._transactions() as tx:
            if owner_user_id != self._owner(tx):
                return None, DENIED
            user_id = None
            for _ in range(5):
                found = WEB_ID_BASE + secrets.randbelow(10 ** 14)
                if tx.member(found) is None:
                    user_id = found
                    break
            if user_id is None:
                return None, "Coba lagi."
            tx.save_request(user_id, name)
            tx.event(user_id, "request", None, owner_user_id)
            tx.decide(user_id, "active", role)
            tx.event(user_id, "approve", role, owner_user_id)
        return user_id, None

    def revoke(self, owner_user_id, user_id):
        """The Owner removes someone's access (as Cabut in the chat). None, or the problem."""
        with self._transactions() as tx:
            if owner_user_id != self._owner(tx):
                return DENIED
            member = tx.member(user_id) if _positive_id(user_id) else None
            if member is None or member["status"] != "active":
                return "Orang itu tidak aktif."
            tx.decide(user_id, "revoked", member["role"])
            tx.event(user_id, "revoke", member["role"], owner_user_id)
        return None

    @staticmethod
    def _owner(tx):
        owner = tx.owner()
        return owner[0] if owner is not None and owner[1] is True else None

    @staticmethod
    def _state(member):
        if member["status"] == "active":
            return "sudah terdaftar sebagai " + ROLE_NAMES[member["role"]]
        return {"pending": "masih menunggu persetujuan", "rejected": "permintaannya sudah ditolak",
                "revoked": "aksesnya sudah dicabut"}[member["status"]]

    def _request(self, tx, actor, owner_id, name):
        if owner_id is None:
            return [Reply(actor.chat_id, "Pendaftaran belum bisa diproses. Hubungi Owner.")]
        if actor.user_id == owner_id:
            return [Reply(actor.chat_id, "Anda adalah Owner, tidak perlu mendaftar. "
                                         "Ketik pengguna untuk melihat daftar pengguna.")]
        member = tx.member(actor.user_id)
        if member is not None and member["status"] == "active":
            return [Reply(actor.chat_id, f"Anda sudah terdaftar sebagai {ROLE_NAMES[member['role']]}.")]
        if member is not None and member["status"] == "pending":
            return [Reply(actor.chat_id, "Permintaan Anda masih menunggu persetujuan Owner.")]
        now = tx.clock()
        if member is not None and now - member["decided_at"] < RETRY_AFTER:
            return [Reply(actor.chat_id, "Permintaan Anda belum bisa dikirim lagi. Coba lagi besok.")]
        if tx.pending_count() >= MAX_PENDING:
            return [Reply(actor.chat_id, "Sedang banyak permintaan yang menunggu. Coba lagi nanti.")]
        request_no = tx.save_request(actor.user_id, name)
        tx.event(actor.user_id, "request", None, actor.user_id)
        return [Reply(actor.chat_id, "Permintaan akses sudah dikirim ke Owner. Tunggu persetujuannya."),
                Reply(owner_id, f"Permintaan akses baru dari: {name}\nPilih perannya, atau tolak.",
                      pending_buttons(actor.user_id, request_no))]

    def _list(self, tx, owner_id):
        members = tx.members()
        if not members:
            return [Reply(owner_id, "Belum ada pengguna lain. Karyawan bisa mendaftar dengan "
                                    "mengirim: daftar (lewat chat pribadi dengan bot).")]
        active = sum(1 for m in members if m["status"] == "active")
        replies = [Reply(owner_id, f"Pengguna AIOS: {active} aktif, {len(members) - active} menunggu.")]
        for member in members[:LIST_LIMIT]:
            name, user_id, number = member["display_name"], member["telegram_user_id"], member["request_no"]
            if member["status"] == "active":
                replies.append(Reply(owner_id, f"{name} — {ROLE_NAMES[member['role']]}",
                                     active_buttons(user_id, number)))
            else:
                replies.append(Reply(owner_id, f"{name} — menunggu persetujuan",
                                     pending_buttons(user_id, number)))
        if len(members) > LIST_LIMIT:
            replies.append(Reply(owner_id, f"... dan {len(members) - LIST_LIMIT} lainnya."))
        return replies
