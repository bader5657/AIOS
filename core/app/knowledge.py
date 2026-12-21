"""📚 Pengetahuan (Masukan I4, docs/business/baca_dokumen.md).

The Owner keeps Word, Excel, CSV, PDF and text files (journals, reading, data) as knowledge, and asks about them:
`tanya: <pertanyaan>`. Code reads the files and finds the parts that match the question (PostgreSQL full-text
search, migration 0042); only the local AI on this server writes the answer, from those parts alone, naming its
sources (Owner 2026-12-21: "Semua AI lokal saja"). Without the local AI the matching parts are shown as they are.
Owner only. A document is never rewritten; it can be hidden.
"""
import re

from core.app import document_text
from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import _access, operator_reference

ROLES = ("owner",)
ONLY = "Hanya Owner yang memakai Pengetahuan."
NOT_READY = "Pengetahuan belum dipasang di server (migrasi 0042)."
NONE_YET = ("📚 Pengetahuan masih kosong. Kirim berkas Word, Excel, CSV, PDF, atau teks dengan keterangan "
            "simpan pengetahuan (di web: 📚 Pengetahuan → 📎), lalu tanya: <pertanyaan>.")
NO_MATCH = ("Belum ada bagian di 📚 Pengetahuan yang cocok dengan pertanyaan ini. Coba kata yang ada di berkas, "
            "atau sebut nomornya, mis. tanya: ringkas P-1.")
ASK_HOW = ("Tulis pertanyaannya, mis. tanya: berapa gramatur yang cocok untuk kardus makanan? "
           "atau tanya: ringkas P-1.")
LISTED = 30
SHOWN_PARTS = 5
EXCERPT = 400
ANSWER_LIMIT = 1500
TITLE_LIMIT = 200
STOPWORDS = frozenset("""
apa apakah bagaimana gimana kenapa mengapa berapa kapan dimana mana siapa yang dan atau dari untuk dengan
pada dalam ini itu ada adalah ke di tidak bisa saya kami kita anda bapak ibu tolong mohon jelaskan sebutkan
tentang soal menurut seperti juga akan sudah belum lebih paling cara agar supaya jika kalau maka the and for
""".split())
# Words that ask about a whole document rather than name its content ("apa isi utama berkas ini?"): such a
# question reads the document's opening parts in order instead of searching for these words.
WHOLE = frozenset("""
isi isinya utama berkas dokumen file ringkas ringkasan ringkaslah rangkum rangkuman inti intinya pokok poin
penting bahas membahas dibahas kesimpulan simpulkan simpulan terakhir baru terbaru tadi barusan
""".split())
NAMED = re.compile(r"\bp-?(?P<number>[0-9]{1,6})\b", re.IGNORECASE)
# "ringkas P-1", "ringkasan p-2", "isi P-3": a summary of one file, without "tanya:".
SUMMARY = re.compile(r"(?:ringkas(?:an|kan)?|rangkum(?:an|kan)?|isi|inti)\s+p-?[0-9]{1,6}", re.IGNORECASE)

LIST = re.compile(r"pengetahuan", re.IGNORECASE)
SHOW = re.compile(r"pengetahuan\s+p-?(?P<number>[0-9]{1,6})", re.IGNORECASE)
HIDE = re.compile(r"sembunyikan\s+pengetahuan\s+p-?(?P<number>[0-9]{1,6})", re.IGNORECASE)
ASK = re.compile(r"tanya(?:\s+pengetahuan)?\s*[:,]?\s*(?P<question>.*)", re.IGNORECASE | re.DOTALL)
SAVE = re.compile(r"(?:simpan\s+)?(?:ke\s+)?pengetahuan(?:\s*:\s*(?P<title>.+))?", re.IGNORECASE | re.DOTALL)

INSTRUCTIONS = (
    "Kamu asisten pengetahuan usaha. Jawab pertanyaan Owner dalam bahasa Indonesia yang sederhana, HANYA dari "
    "kutipan bernomor yang diberikan. Jangan menambah fakta dari luar kutipan. Angka, nama, dan istilah disalin "
    "apa adanya. Bila kutipan tidak menjawab, katakan bahwa jawabannya belum ada di pengetahuan. Isi `sumber` "
    "dengan nomor kutipan yang dipakai. Bila Owner meminta isi atau ringkasan, ringkas poin penting dari "
    "kutipan. Paling banyak 8 kalimat.")
SCHEMA = {"type": "object",
          "properties": {"jawaban": {"type": "string"},
                         "sumber": {"type": "array", "items": {"type": "integer"}}},
          "required": ["jawaban", "sumber"]}


def command_kind(text):
    """("list",), ("show", n), ("hide", n), ("ask", question) or None."""
    if type(text) is not str:
        return None
    text = " ".join(text.split()) if not text.lower().lstrip().startswith("tanya") else text.strip()
    if LIST.fullmatch(text):
        return ("list",)
    found = SHOW.fullmatch(text)
    if found:
        return ("show", int(found.group("number")))
    found = HIDE.fullmatch(text)
    if found:
        return ("hide", int(found.group("number")))
    found = ASK.fullmatch(text)
    if found and (re.match(r"tanya\s*[:,]|tanya\s+pengetahuan\b", text, re.IGNORECASE)
                  or (re.match(r"tanya\s", text, re.IGNORECASE) and _about_files(found.group("question")))):
        return ("ask", " ".join(found.group("question").split())[:500])
    if SUMMARY.fullmatch(text):
        return ("ask", " ".join(text.split())[:500])
    return None


def _about_files(question):
    """A question without the colon that is still about the files: it names one (P-n) or starts with
    isi / ringkas / inti ... (so "tanya ringkas P-1" is not taken by the Penasihat usaha)."""
    words = re.findall(r"[0-9a-zà-ÿ]+", (question or "").lower())
    return NAMED.search(question or "") is not None or (bool(words) and words[0] in WHOLE)


def is_save(caption):
    """Whether a file's caption asks to keep it as knowledge; the title asked for, or "" for the file's name."""
    found = SAVE.fullmatch(" ".join((caption or "").split()))
    if found is None:
        return None
    return " ".join((found.group("title") or "").split())[:TITLE_LIMIT]


def words_of(question):
    """The search words of a question: letters and digits only, without question words; at most 12."""
    found = []
    for word in re.findall(r"[0-9a-zà-ÿ]+", NAMED.sub(" ", (question or "").lower())):
        if (len(word) >= 3 or word.isdigit()) and word not in STOPWORDS | WHOLE and word not in found:
            found.append(word)
    return found[:12]


def _title(file_name, asked):
    if asked:
        return asked
    name = re.sub(r"\.[A-Za-z0-9]{1,5}$", "", file_name or "").replace("_", " ").strip()
    return (name or "Dokumen tanpa nama")[:TITLE_LIMIT]


def _when(moment):
    return moment.strftime("%d-%m-%Y") if moment else "-"


def _source(hit):
    return f"P-{hit['number']} \"{hit['title']}\", bagian {hit['position']}"


def excerpts(hits, heading):
    lines = [heading]
    for hit in hits:
        body = " ".join(hit["body"].split())
        lines.append(f"• {_source(hit)}:\n  {body[:EXCERPT]}{'…' if len(body) > EXCERPT else ''}")
    return "\n".join(lines)


class Knowledge:
    """`model`: the local AI (answer_local(instructions, sentence, schema) -> dict) or None.
    `pdf_lines`: bytes -> text lines (core.adapters.pdf_text) or None."""

    def __init__(self, transactions, model=None, pdf_lines=None):
        self._transactions = transactions
        self._model = model
        self._pdf_lines = pdf_lines

    @property
    def has_model(self):
        return self._model is not None

    def _refused(self, tx, actor):
        access = _access(tx, actor.user_id)
        if access is None:
            return DENIED
        if access[0] not in ROLES:
            return ONLY
        if not tx.knowledge_ready():
            return NOT_READY
        return None

    def save(self, actor, file_name, data, caption):
        """Keep an uploaded file as knowledge; Replies."""
        if not _private(actor):
            return [Reply(actor.chat_id, DENIED)]
        with self._transactions() as tx:
            refused = self._refused(tx, actor)
        if refused:
            return [Reply(actor.chat_id, refused)]
        kind = document_text.kind_of(file_name, data)
        if kind is None:
            return [Reply(actor.chat_id, document_text.why_not(file_name, data))]
        try:
            parts = document_text.parts_of(document_text.text_of(kind, data, self._pdf_lines))
        except document_text.DocumentError as error:
            return [Reply(actor.chat_id, f"Berkas tidak disimpan: {error}")]
        title = _title(file_name, is_save(caption) or "")
        name = (file_name or "").strip()[:120] or None
        with self._transactions() as tx:
            number = tx.add_knowledge(title, kind, name, parts, operator_reference(actor.user_id))
        size = sum(len(part) for part in parts)
        return [Reply(actor.chat_id,
                      f"📚 Disimpan ke Pengetahuan: P-{number} \"{title}\" ({document_text.KIND_LABELS[kind]}, "
                      f"{len(parts)} bagian, sekitar {max(1, size // 1800)} halaman).\n"
                      "Tanya isinya: tanya: <pertanyaan>. Jawaban disusun AI lokal di server ini saja.")]

    def handle(self, actor, text):
        kind = command_kind(text)
        if kind is None:
            return []
        if not _private(actor):
            return [Reply(actor.chat_id, DENIED)]
        with self._transactions() as tx:
            refused = self._refused(tx, actor)
            if refused:
                return [Reply(actor.chat_id, refused)]
            if kind[0] == "list":
                return [Reply(actor.chat_id, self._list(tx.knowledge_documents(LISTED)))]
            if kind[0] == "show":
                found = tx.knowledge_document(kind[1])
                if found is None:
                    return [Reply(actor.chat_id, f"Pengetahuan P-{kind[1]} tidak ada.")]
                return [Reply(actor.chat_id, self._shown(found))]
            if kind[0] == "hide":
                if not tx.hide_knowledge(kind[1], operator_reference(actor.user_id)):
                    return [Reply(actor.chat_id, f"Pengetahuan P-{kind[1]} tidak ada atau sudah disembunyikan.")]
                return [Reply(actor.chat_id, f"P-{kind[1]} disembunyikan: tidak dipakai lagi untuk menjawab. "
                                             "Isinya tetap tersimpan di server.")]
            if not kind[1]:
                return [Reply(actor.chat_id, ASK_HOW)]
            hits = self._find(tx, kind[1])
        if hits is None:
            return [Reply(actor.chat_id, NONE_YET)]
        if not hits:
            return [Reply(actor.chat_id, NO_MATCH)]
        return [Reply(actor.chat_id, self._answer(kind[1], hits))]

    @staticmethod
    def _find(tx, question):
        """The parts for a question: a named document (P-n) or, for a question about the whole document
        without other words, the newest one, read from its start; otherwise the best search matches.
        None when there is no document at all."""
        named = NAMED.search(question)
        words = words_of(question)
        if named:
            return tx.knowledge_parts(int(named.group("number")), SHOWN_PARTS)
        hits = tx.search_knowledge(words, SHOWN_PARTS) if words else []
        if hits or (words and not set(re.findall(r"[0-9a-zà-ÿ]+", question.lower())) & WHOLE):
            return hits
        documents = tx.knowledge_documents(1)
        if not documents:
            return None
        return tx.knowledge_parts(documents[0]["number"], SHOWN_PARTS)

    def _answer(self, question, hits):
        if self._model is None:
            return excerpts(hits, "📚 Bagian yang paling cocok (AI lokal belum aktif, jadi ditampilkan apa adanya):")
        sentence = f"Pertanyaan: {question}\n\nKutipan:\n" + "\n\n".join(
            f"[{i}] ({_source(hit)})\n{hit['body']}" for i, hit in enumerate(hits, 1))
        try:
            found = self._model.answer_local(INSTRUCTIONS, sentence, SCHEMA)
            answer = " ".join(str(found["jawaban"]).split())[:ANSWER_LIMIT]
            used = [n for n in found.get("sumber", []) if type(n) is int and 1 <= n <= len(hits)]
        except Exception:
            return excerpts(hits, "📚 AI lokal tidak menjawab kali ini. Bagian yang paling cocok:")
        if not answer:
            return excerpts(hits, "📚 AI lokal tidak menjawab kali ini. Bagian yang paling cocok:")
        sources = [hits[n - 1] for n in dict.fromkeys(used)] or hits[:1]
        return (f"📚 {answer}\n\nSumber: " + "; ".join(_source(hit) for hit in sources)
                + "\n(Disusun AI lokal dari Pengetahuan; periksa sumbernya bila penting.)")

    @staticmethod
    def _list(documents):
        if not documents:
            return NONE_YET
        lines = [f"📚 Pengetahuan ({len(documents)} terbaru):"]
        for found in documents:
            lines.append(f"P-{found['number']} · {found['title']} · {document_text.KIND_LABELS.get(found['kind'], '')}"
                         f" · {found['parts']} bagian · {_when(found['created_at'])}")
        lines.append("Lihat: pengetahuan P-1 · Tanya: tanya: <pertanyaan> · Sembunyikan: sembunyikan pengetahuan P-1")
        return "\n".join(lines)

    @staticmethod
    def _shown(found):
        body = found["first"]
        return (f"📚 P-{found['number']} \"{found['title']}\"\n"
                f"Jenis: {document_text.KIND_LABELS.get(found['kind'], '')} · {found['parts']} bagian · "
                f"disimpan {_when(found['created_at'])}"
                + (f" · berkas {found['file_name']}" if found.get("file_name") else "")
                + f"\n\nAwal isi:\n{body[:EXCERPT * 2]}{'…' if len(body) > EXCERPT * 2 else ''}")
