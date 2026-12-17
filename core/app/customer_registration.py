"""Minimum private-chat customer workflow; transaction boundary is injected.

Only the Telegram adapter supplies Actor from a received Telegram update.
This object is transport evidence, never enrollment or an approval receipt.

Used by the Owner and by active Admin / Karyawan (docs/business/sistem_peran.md,
tahap 3b-2). Each person has their own draft sequence; when an Admin or
Karyawan saves, the reply carries a notice for the Owner.
"""
from dataclasses import dataclass
from datetime import timedelta
import json
import re
import secrets
from uuid import uuid4

from core.app.customer_application import CustomerApplication
from core.app.customer_draft import CustomerDraft
from core.app.customer_form import HOW, TEMPLATE, input_kind, parse_form
from core.domain.customer import CustomerId
from core.domain.exceptions import DomainValidationError

@dataclass(frozen=True)
class Actor:
    user_id: int
    chat_id: int
    chat_type: str
    is_bot: bool

def _positive_id(value):
    return type(value) is int and 0 < value < 2**63

ROLE_NAMES = {"admin": "Admin", "karyawan": "Karyawan"}

class Answer(str):
    """A reply, plus an optional notice (chat_id, text) for someone else.

    followups: texts sent after the reply in the same chat, each its own message.
    """
    notice = None
    followups = ()

def _access(tx, user_id):
    """None, or (role, name, owner_id, last draft message ID of this person).

    lock_owner() also serializes every customer request. An inactive Owner
    closes the capability for everyone.
    """
    owner = tx.lock_owner()
    if owner is None or owner[1] is not True:
        return None
    if owner[0] == user_id:
        return ("owner", None, owner[0], owner[2])
    member = tx.active_member(user_id)
    if member is None or member[0] not in ROLE_NAMES:
        return None
    return (member[0], member[1], owner[0], tx.member_last_draft(user_id))

def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result

def _snapshot(payload, form=False):
    data = parse_form(payload) if form else json.loads(payload, object_pairs_hook=_object)
    if type(data) is not dict or set(data) - {"name", "address", "city", "notes", "phone"}:
        raise ValueError("unexpected fields")
    snapshot = CustomerDraft(**data).snapshot()
    for value in snapshot.values():
        if isinstance(value, str):
            if "\u0000" in value:
                raise ValueError("NUL is not supported by PostgreSQL text/JSONB")
            value.encode("utf-8", errors="strict")
    return snapshot

class CustomerRegistration:
    """One transaction per message; reply only after the context commits."""

    def __init__(self, transactions):
        self._transactions = transactions

    def handle(self, actor, message_id, text):
        if type(text) is not str:
            return None
        kind = input_kind(text)
        command, _, payload = text.partition(" ")
        if kind is None:
            return None
        if (
            not isinstance(actor, Actor)
            or not _positive_id(actor.user_id)
            or not _positive_id(actor.chat_id)
            or not _positive_id(message_id)
            or actor.chat_type != "private"
            or actor.chat_id != actor.user_id
            or actor.is_bot is not False
        ):
            return "Akses ditolak."
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None:
                return "Akses ditolak."
            last = access[3]
            if kind in ("start", "cancel"):
                if message_id < last:
                    return "Pesan lama tidak berlaku; gunakan pesan baru."
                if message_id > last:
                    tx.advance_draft(actor.user_id, message_id, access[0] == "owner")
                if kind == "start":
                    # Cara first, then the form alone in its own message (easy to copy).
                    reply = Answer(HOW)
                    reply.followups = (TEMPLATE,)
                else:
                    reply = "Draft pelanggan dibatalkan."
            elif command == "catat_pelanggan" or kind == "form":
                reply = self._prepare(tx, actor, message_id, text if kind == "form" else payload, last,
                                      form=kind == "form", owner=access[0] == "owner")
            else:
                reply = self._confirm(tx, actor, message_id, payload, access)
        return reply

    def invalidate_edit(self, actor, message_id):
        if (not isinstance(actor, Actor) or not _positive_id(actor.user_id)
                or not _positive_id(actor.chat_id) or not _positive_id(message_id)
                or actor.chat_type != "private" or actor.chat_id != actor.user_id
                or actor.is_bot is not False):
            return "Akses ditolak."
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
            if access is None:
                return "Akses ditolak."
            if message_id == access[3]:
                tx.advance_draft(actor.user_id, message_id, access[0] == "owner")
        return "Edit tidak disimpan. Konfirmasi draft terkait dibatalkan; kirim draft baru."

    def _prepare(self, tx, actor, message_id, payload, last_message_id, form=False, owner=True):
        # Telegram message IDs are monotonic within this private chat.
        # Stale deliveries must never invalidate a newer draft.
        previous = tx.by_request(actor.user_id, message_id)
        if message_id <= last_message_id:
            if previous and message_id == last_message_id:
                try:
                    same_snapshot = previous["snapshot"] == _snapshot(payload, form=form)
                except (ValueError, TypeError, RecursionError, DomainValidationError):
                    same_snapshot = False
                if same_snapshot and previous["state"] == "consumed":
                    return self._receipt(previous["customer_id"])
                if same_snapshot and previous["state"] == "pending" and tx.clock() < previous["expires_at"]:
                    return self._preview(previous)
            return "Draft lama tidak berlaku; kirim pesan catat_pelanggan baru."
        # A malformed replacement is still an edit and cancels the old prompt.
        tx.advance_draft(actor.user_id, message_id, owner)
        try:
            if len(payload) > 3500:
                raise ValueError("payload too large")
            snapshot = _snapshot(payload, form=form)
            if len(json.dumps(snapshot, ensure_ascii=False)) > 3000:
                raise ValueError("preview too large")
        except (ValueError, TypeError, RecursionError, DomainValidationError):
            return ("Data tidak valid. Nama dan Kota minimal 2 karakter; Alamat minimal 5. "
                    "No. Telp opsional: angka, + di awal, spasi, kurung atau tanda hubung; maksimal 64 karakter. "
                    "Gunakan satu baris per field; jangan ulangi label.\n\n" + TEMPLATE)
        now = tx.clock()
        row = dict(
            token=secrets.token_hex(32), owner_id=actor.user_id,
            chat_id=actor.chat_id, message_id=message_id, snapshot=snapshot,
            created_at=now, expires_at=now + timedelta(minutes=10),
            state="pending", customer_id=None,
        )
        tx.add_confirmation(row)
        return self._preview(row)

    def _confirm(self, tx, actor, message_id, token, access):
        if not re.fullmatch(r"[0-9a-f]{64}", token):
            return "Konfirmasi tidak valid."
        row = tx.by_token(token)
        if row is None:
            return "Konfirmasi tidak valid."
        if (row["owner_id"], row["chat_id"]) != (actor.user_id, actor.chat_id) or message_id <= row["message_id"]:
            return "Akses ditolak."
        if row["state"] == "consumed":
            return self._receipt(row["customer_id"])
        if row["state"] != "pending":
            return "Konfirmasi tidak berlaku; kirim draft baru."
        if tx.clock() >= row["expires_at"]:
            return "Konfirmasi kedaluwarsa; kirim draft baru."
        customer_id = "tg-customer-" + token
        customer = CustomerApplication().create_customer_from_draft(
            CustomerDraft(**row["snapshot"]), CustomerId(customer_id),
            event_id_source=lambda: str(uuid4()), occurred_at_source=tx.clock,
        )
        tx.save_customer(customer)
        tx.audit(row, customer_id)
        tx.consume(token, customer_id)
        answer = Answer(self._receipt(customer_id))
        role, name, owner_id, _ = access
        if role != "owner":
            # Only a new save is announced; a repeated press is not.
            snapshot = row["snapshot"]
            answer.notice = (owner_id, (
                f"ℹ️ {name} ({ROLE_NAMES[role]}) mencatat pelanggan baru.\n"
                # JSON escapes, as in the preview: data cannot forge notice lines.
                "Nama: " + json.dumps(snapshot["name"], ensure_ascii=False)
                + "\nKota: " + json.dumps(snapshot["city"], ensure_ascii=False)
                + "\nID: " + customer_id))
        return answer

    @staticmethod
    def _preview(row):
        # Plain text; JSON escapes prevent notes from impersonating instructions.
        labels = (("Nama", "name"), ("Alamat", "address"), ("Kota", "city"),
                  ("No. Telp", "phone"), ("Ket", "notes"))
        snapshot = "\n".join(label + ": " + json.dumps(row["snapshot"].get(key), ensure_ascii=False)
                             for label, key in labels)
        return ("Periksa data pelanggan:\n" + snapshot +
                "\nBerlaku paling lama 600 detik sejak dibuat (retry tidak memperpanjang)." +
                "\nKirim: konfirmasi_pelanggan " + row["token"])

    @staticmethod
    def _receipt(customer_id):
        return "Pelanggan tersimpan. ID: " + customer_id
