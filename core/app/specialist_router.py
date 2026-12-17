"""Specialist Router (rencana R1b, docs/business/orkestrator.md).

One door for every input of the Owner: text, photo and mutasi. The Router
only decides where an input goes; the agents (Admin usaha, Keuangan, the
pengenal jenis foto Q1) keep doing their own work through their own paths.

Owner decisions 2026-12-17 for R1b:
1. A question that touches two parts (e.g. stok and keuangan) gets one
   combined answer.
2. Only the Owner may change data through the Router. Commands typed as
   today keep their own access rules.
3. When the Router is not sure it asks, with at most 4 buttons.
4. Text: Claude first, the local AI as fallback (as the Otak O1); a
   sentence about money is answered by the local AI only.
5. Business only: a general question gets one sentence that it is not
   available yet. Business advice is answered now (Owner 2026-12-17, "2
   iya") by the same models; it is told only the sentence, never business
   data, and it changes nothing.
6. No Chief of Staff.
7. Router answers go to the Owner only; changed by the Owner 2026-12-17
   ("rubah menjadi admin dan owner"): the Router serves the Owner and Admins,
   each answered in their own chat. Karyawan keep today's path.
8. Every decision is logged: the kind of input and the agent chosen. Never
   the sentence, an amount, an account or an address.
9. Memories (M2, `ingat <kata> = <arti>`) are read before a proposal.

Nothing here touches business data except reading the role and the memories.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
import re
import secrets
import threading
import time

from core.app import admin_brain, finance
from core.app.business_members import Reply, _private
from core.app.choice_memory import apply_to_sentence
from core.app.goods_receipt import _access

WIB = timezone(timedelta(hours=7))
MAX_SENTENCE = admin_brain.MAX_SENTENCE
MAX_COMMANDS = 2  # a combined answer joins at most two parts
MAX_BUTTONS = 4  # Owner decision 3, Batal included
KEEP_SECONDS = 600
MAX_PENDING = 50
TELEGRAM_LIMIT = 4000
BUTTON = re.compile(r"sr:([0-2]|b):([0-9a-f]{16})")

# Kinds of input and agents: the only words the decision log holds.
TEKS, FOTO, MUTASI = "teks", "foto", "mutasi"
ADMIN, KEUANGAN, PENGENAL, OTAK = "admin_usaha", "keuangan", "pengenal_foto", "otak"
AGENT_NAMES = {ADMIN: "📦 Admin usaha", KEUANGAN: "💰 Keuangan"}

THINKING = admin_brain.THINKING
BUSY = admin_brain.BUSY
FAILED = admin_brain.FAILED
GENERAL = "🧠 Pertanyaan umum belum tersedia; saat ini saya hanya melayani urusan usaha."
ADVICE_LEAD = "💡 Saran usaha (pendapat AI, tidak mengubah data):\n"
MAX_ADVICE = 1500
ADVICE_SCHEMA = {"type": "object", "properties": {"saran": {"type": "string"}}, "required": ["saran"]}
ADVICE_INSTRUCTIONS = (
    "Kamu penasihat untuk pemilik usaha kecil (pabrik dan toko kardus) di Indonesia. Jawab pertanyaan saran "
    "usaha dengan bahasa Indonesia sederhana, singkat (paling banyak 6 kalimat atau 5 butir), praktis, dan "
    "jujur bila ada risiko. Kamu tidak punya data usaha ini; jangan mengarang angka, nama, atau data. Bila "
    "perlu data, sarankan perintah yang bisa diketik (mis. laporan penjualan, hpp, piutang, dompet). Hanya "
    "urusan usaha. Jawab hanya JSON: {\"saran\": \"...\"}")
UNKNOWN = ("🧠 Maaf, saya belum paham maksudnya. Saya baru mengerti urusan Admin usaha dan Keuangan, mis.:\n"
           "- \"piutang siapa saja?\"\n- \"stok bahan sekarang\"\n- \"saldo dompet\"\nAtau pakai perintah biasa.")
STALE = "Tombol ini sudah tidak berlaku (lebih dari 10 menit atau sudah dipakai). Kirim kalimatnya lagi."
CANCELLED = "Dibatalkan. Tidak ada yang diubah."
USERS = {"owner", "admin"}
ONLY_USERS = "Specialist Router hanya untuk Owner dan Admin."
ONLY_OWNER = "Mengubah data lewat Specialist Router hanya bisa oleh Owner."
ADMIN_CHANGE = ("🧠 Maksud Anda:\n{command}\n\nPerintah ini mengubah data. Lewat Router hanya Owner yang bisa "
                "mengubah data. Bila Anda berhak, ketik sendiri perintahnya.")
COMBINED = "🧠 Jawaban gabungan"
NO_ANSWER = "(tidak ada jawaban)"
CHOOSE = "🧠 Saya belum yakin maksudnya. Pilih salah satu:"

FINANCE_READ = {"help", "wallets", "categories", "recent", "uncategorized", "report", "cashflow", "profit_loss"}
FINANCE_WRITE = {"entry", "move", "cancel", "recategorize"}

FINANCE_CATALOG = """\
Perintah KEUANGAN yang HANYA MELIHAT:
- dompet : saldo semua dompet dan ringkasan bulan ini
- catatan uang : catatan uang terakhir
- kategori : daftar kategori uang
- belum dikategorikan : catatan impor bank yang belum punya kategori
- laporan keuangan {year} : laba per tahun
- arus kas {year} : uang masuk dan keluar per tahun
- laba rugi {year} : rincian biaya per kategori
Perintah KEUANGAN yang MENGUBAH DATA:
- keluar <jumlah> <keterangan> dari <dompet> : catat uang keluar
- masuk <jumlah> <keterangan> ke <dompet> : catat uang masuk
- pindah <jumlah> dari <dompet> ke <dompet> : pindah uang antar dompet
- batal uang K-12 : batalkan satu catatan uang"""

EXAMPLES = """\
Contoh:
- "piutang siapa saja?" -> {"bagian": "perintah", "perintah": ["piutang"], "pilihan": []}
- "stok bahan dan saldo dompet sekarang" -> {"bagian": "perintah", "perintah": ["stok", "dompet"], "pilihan": []}
- "tanggal pesanan P-1 harusnya 3 Desember" ->
  {"bagian": "perintah", "perintah": ["ubah tanggal P-1 03-12-{year}"], "pilihan": []}
- "laporan bulan ini" ->
  {"bagian": "tidak_jelas", "perintah": [], "pilihan": ["laporan penjualan", "laporan pembelian", "dompet"]}
- "sebaiknya harga produk dinaikkan?" -> {"bagian": "saran", "perintah": [], "pilihan": []}
- "cuaca hari ini bagaimana?" -> {"bagian": "umum", "perintah": [], "pilihan": []}"""

SCHEMA = {
    "type": "object",
    "properties": {
        "bagian": {"type": "string", "enum": ["perintah", "tidak_jelas", "saran", "umum"]},
        "perintah": {"type": "array", "items": {"type": "string"}},
        "pilihan": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["bagian", "perintah", "pilihan"],
}


def instructions(today):
    """What the model is told: rules, today, the command lists. Never business data."""
    year = str(today.year)
    return (
        "Kamu adalah Specialist Router untuk usaha kecil di Telegram. Tugasmu hanya mengarahkan kalimat "
        "pengguna ke perintah yang sudah ada, persis dengan bentuk yang ditulis. Jangan mengarang perintah.\n"
        f"Hari ini {today:%d-%m-%Y} (WIB). Tanggal ditulis DD-MM-YYYY, bulan ditulis MM-YYYY.\n"
        "- Bila kalimat jelas: bagian \"perintah\", isi satu perintah. Bila kalimat menanyakan DUA hal "
        "(mis. stok dan keuangan), isi dua perintah melihat.\n"
        "- Bila kalimat bisa berarti beberapa perintah: bagian \"tidak_jelas\", isi pilihan paling banyak "
        "3 perintah.\n"
        "- Bila kalimat meminta saran atau pendapat tentang usaha: bagian \"saran\".\n"
        "- Bila kalimat bukan urusan usaha: bagian \"umum\".\n"
        "Bila kalimat ingin MENGUBAH sebuah pesanan tetapi tidak menyebut nomornya, jawab dengan perintah "
        "melihat \"pesanan <nama pelanggan>\".\n\n"
        + admin_brain.CATALOG.replace("{year}", year)
        + "\n" + FINANCE_CATALOG.replace("{year}", year)
        + "\n\n" + EXAMPLES.replace("{year}", year)
        + "\n\nJawab hanya JSON: {\"bagian\": \"...\", \"perintah\": [...], \"pilihan\": [...]}"
    )


def check(command):
    """(agent, 'read' | 'write') for a command the Router may pass on, else None."""
    if type(command) is not str or "\n" in command:
        return None
    command = admin_brain._plain(command.strip().strip("`\"'"))
    if not command or len(command) > admin_brain.MAX_COMMAND:
        return None
    money = finance.command_kind(command)
    if money is not None:
        if money in FINANCE_READ:
            return KEUANGAN, "read"
        if money in FINANCE_WRITE:
            return KEUANGAN, "write"
        return None
    kind = admin_brain.classify(command)
    return (ADMIN, kind) if kind else None


def agent_for(text):
    """The agent a typed command belongs to (for the log): Keuangan or Admin usaha."""
    return KEUANGAN if finance.command_kind(text) is not None else ADMIN


def input_kind(text=None, caption=None, picture=False, pdf=False, transfer_caption=False):
    """teks, foto or mutasi. A PDF (bank e-Statement) or a photo captioned as a transfer is mutasi."""
    if pdf or transfer_caption:
        return MUTASI
    if picture:
        return FOTO
    return TEKS


def record(kind, agent):
    """The decision log (Owner decision 8): fixed words only, never the input itself."""
    print(f"Specialist router: input={kind} agent={agent}", flush=True)


def _commands(raw, limit):
    """The checked, distinct commands of a list from the model."""
    if not isinstance(raw, list):
        return []
    found = []
    for item in raw:
        if type(item) is not str:
            continue
        command = admin_brain._plain(item.strip().strip("`\"'"))
        if check(command) is not None and command.casefold() not in (c.casefold() for c in found):
            found.append(command)
        if len(found) >= limit:
            break
    return found


def parse(answer):
    """(bagian, commands, options, raw first command) from the model's answer; bagian None when unreadable."""
    if isinstance(answer, str):
        try:
            answer = json.loads(answer)
        except ValueError:
            return None, [], [], None
    if not isinstance(answer, dict) or answer.get("bagian") not in ("perintah", "tidak_jelas", "saran", "umum"):
        return None, [], [], None
    raw = answer.get("perintah")
    first = raw[0] if isinstance(raw, list) and raw and type(raw[0]) is str else None
    return (answer["bagian"], _commands(raw, MAX_COMMANDS), _commands(answer.get("pilihan"), MAX_BUTTONS - 1),
            first)


@dataclass(frozen=True)
class Outcome:
    """replies: send these; runs: put these commands through the normal handlers;
    combine: send the answers of `runs` as one message; agents: for the log."""
    replies: tuple = ()
    runs: tuple = ()
    combine: bool = False
    agents: tuple = ()


def combined_messages(parts):
    """The combined answer from [(agent, command, [texts])], as few messages of Telegram's size as needed.

    Nothing is cut: a section that does not fit starts a new message, and a section longer than one
    message is split over several."""
    messages, current = [], COMBINED
    for agent, command, texts in parts:
        body = "\n".join(text for text in texts if text) or NO_ANSWER
        section = f"{AGENT_NAMES.get(agent, agent)} ({command}):\n{body}"
        if len(current) + 2 + len(section) <= TELEGRAM_LIMIT:
            current += "\n\n" + section
            continue
        messages.append(current)
        while len(section) > TELEGRAM_LIMIT:
            messages.append(section[:TELEGRAM_LIMIT])
            section = section[TELEGRAM_LIMIT:]
        current = section
    messages.append(current)
    return messages


class SpecialistRouter:
    def __init__(self, transactions, model, memory=None, today=None, clock=time.monotonic):
        self._transactions = transactions
        self._model = model
        self._memory = memory
        self._today = today or (lambda: datetime.now(WIB).date())
        self._clock = clock
        self._pending = {}
        self._lock = threading.Lock()
        self._thinking = threading.Lock()  # one sentence at a time, like the Otak

    def role(self, actor):
        """'owner' or 'admin' for someone the Router serves in a private chat, else None (decision 7)."""
        if not _private(actor):
            return None
        with self._transactions() as tx:
            access = _access(tx, actor.user_id)
        return access[0] if access is not None and access[0] in USERS else None

    def serves(self, actor):
        """True for the Owner and Admins in a private chat."""
        return self.role(actor) is not None

    def owner(self, actor):
        """True for the Owner only: the only one who changes data through the Router (decision 2)."""
        return self.role(actor) == "owner"

    def _recall(self, actor, sentence):
        if self._memory is None:
            return []
        try:
            return self._memory.recall_sentence(actor, sentence)
        except Exception:
            return []  # memories are a help; the sentence goes on without them

    def think(self, actor, text):
        """Outcome for a sentence no command understood (call `serves` first)."""
        sentence = admin_brain._plain(text or "")[:MAX_SENTENCE]
        # Decided on the sentence as written, before memories change any word: money talk stays here.
        private = finance.private_sentence(sentence)
        if not sentence:
            record(TEKS, "tidak_paham")
            return Outcome((Reply(actor.chat_id, UNKNOWN),))
        # Owner decision 9: memories first, so the proposal uses the chosen meaning and says so.
        found = self._recall(actor, sentence)
        sentence = apply_to_sentence(sentence, found)
        note = ""
        if found:
            note = "🧠 Saya ingat: " + "; ".join(f"\"{item.read_text}\" = \"{item.chosen_text}\""
                                               for item in found) + "\n"
        if not self._thinking.acquire(blocking=False):
            return Outcome((Reply(actor.chat_id, BUSY),))
        try:
            answer = self._model_answer(instructions(self._today()), sentence, SCHEMA, private)
            part, commands, options, first = parse(answer)
            if part == "saran":
                advice = self._model_answer(ADVICE_INSTRUCTIONS, sentence, ADVICE_SCHEMA, private)
        except Exception as error:
            print(f"Specialist router: model failed ({type(error).__name__})", flush=True)
            record(TEKS, "gagal")
            return Outcome((Reply(actor.chat_id, FAILED),))
        finally:
            self._thinking.release()
        if part == "umum":
            record(TEKS, "umum")
            return Outcome((Reply(actor.chat_id, GENERAL),))
        if part == "saran":
            text = advice.get("saran") if isinstance(advice, dict) else None
            if type(text) is not str or not text.strip():
                record(TEKS, "gagal")
                return Outcome((Reply(actor.chat_id, FAILED),))
            text = text.strip()
            if len(text) > MAX_ADVICE:
                text = text[:MAX_ADVICE - 1] + "…"
            record(TEKS, "penasihat")
            return Outcome((Reply(actor.chat_id, note + ADVICE_LEAD + text),))
        if part == "perintah" and commands:
            return self._commands(actor, commands, note)
        if part == "perintah" and first is not None:
            shown = admin_brain.by_name(first)
            if shown is not None:
                record(TEKS, ADMIN)
                return Outcome((Reply(actor.chat_id, f"{note}🧠 Saya jalankan: {shown}\n"
                                      + admin_brain.WHICH_ORDER.format(name=shown[len("pesanan "):])),),
                               runs=(shown,), agents=(ADMIN,))
        if options:
            return self._ask(actor, options, note)
        record(TEKS, "tidak_paham")
        return Outcome((Reply(actor.chat_id, note + UNKNOWN),))

    def _model_answer(self, instructions, sentence, schema, private):
        """The model's answer; a sentence about money goes to the local model only (decision 4)."""
        started = self._clock()
        ask = self._model.answer
        if private and hasattr(self._model, "answer_local"):
            ask = self._model.answer_local
        answer = ask(instructions, sentence, schema)
        print(f"Specialist router: answered in {self._clock() - started:.0f} s", flush=True)
        if isinstance(answer, str):
            try:
                answer = json.loads(answer)
            except ValueError:
                return None
        return answer

    def _commands(self, actor, commands, note):
        checked = [(command,) + check(command) for command in commands]
        agents = tuple(dict.fromkeys(agent for _, agent, _ in checked))
        if len(checked) == 1:
            command, agent, kind = checked[0]
            if kind == "read":
                record(TEKS, agent)
                return Outcome((Reply(actor.chat_id, f"{note}🧠 Saya jalankan: {command}"),), runs=(command,),
                               agents=(agent,))
            return self._propose(actor, command, agent, note)
        if all(kind == "read" for _, _, kind in checked):
            # Owner decision 1: two parts, one combined answer.
            record(TEKS, "+".join(agents))
            return Outcome((Reply(actor.chat_id, note + "🧠 Saya jalankan: " + " dan ".join(commands)),),
                           runs=tuple(commands), combine=True, agents=tuple(agent for _, agent, _ in checked))
        # A change mixed with another command: not sure, so ask (decision 3).
        return self._ask(actor, commands, note)

    def _propose(self, actor, command, agent, note):
        record(TEKS, agent)
        if not self.owner(actor):
            # Owner decision 2: an Admin sees the command but gets no [Jalankan] here.
            return Outcome((Reply(actor.chat_id, note + ADMIN_CHANGE.format(command=command)),), agents=(agent,))
        token = self._keep(actor, ("jalan", (command,)))
        return Outcome((Reply(
            actor.chat_id,
            f"{note}🧠 Maksud Anda:\n{command}\n\nPerintah ini mengubah data. Tekan Jalankan bila benar, "
            "atau Batal. (berlaku 10 menit)",
            ((("✅ Jalankan", f"sr:0:{token}"), ("❌ Batal", f"sr:b:{token}")),)),), agents=(agent,))

    def _ask(self, actor, options, note):
        options = list(options)[:MAX_BUTTONS - 1]
        record(TEKS, "tidak_yakin")
        token = self._keep(actor, ("pilih", tuple(options)))
        rows = tuple(((option, f"sr:{number}:{token}"),) for number, option in enumerate(options))
        return Outcome((Reply(actor.chat_id, f"{note}{CHOOSE}", rows + ((("❌ Batal", f"sr:b:{token}"),),)),))

    def _keep(self, actor, held):
        now = self._clock()
        with self._lock:
            for key in [k for k, v in self._pending.items() if v[3] <= now]:
                del self._pending[key]
            while len(self._pending) >= MAX_PENDING:
                del self._pending[min(self._pending, key=lambda k: self._pending[k][3])]
            token = secrets.token_hex(8)
            self._pending[token] = (actor.user_id, actor.chat_id, held, now + KEEP_SECONDS)
        return token

    def press(self, actor, data):
        """Outcome for a Router button; None for other buttons. The Owner is checked again here."""
        match = BUTTON.fullmatch(data) if type(data) is str else None
        if match is None:
            return None
        with self._lock:
            kept = self._pending.get(match.group(2))
            if (kept is None or kept[3] <= self._clock() or kept[0] != actor.user_id
                    or kept[1] != actor.chat_id):
                return Outcome((Reply(actor.chat_id, STALE),))
            mode, commands = kept[2]
            number = None if match.group(1) == "b" else int(match.group(1))
            if number is not None and number >= len(commands):
                return Outcome((Reply(actor.chat_id, STALE),))
            del self._pending[match.group(2)]
        if number is None:
            return Outcome((Reply(actor.chat_id, CANCELLED),))
        role = self.role(actor)
        if role is None:
            return Outcome((Reply(actor.chat_id, ONLY_USERS),))
        command = commands[number]
        checked = check(command)
        if checked is None:
            return Outcome((Reply(actor.chat_id, STALE),))
        agent, kind = checked
        if kind == "write" and role != "owner":
            return Outcome((Reply(actor.chat_id, ONLY_OWNER),))  # Owner decision 2
        if mode == "pilih" and kind == "write":
            # A chosen change is still shown first with [Jalankan].
            return self._propose(actor, command, agent, "")
        record(TEKS, agent)
        return Outcome(runs=(command,), agents=(agent,))
