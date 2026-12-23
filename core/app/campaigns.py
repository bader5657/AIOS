"""Creative Agent CR1: rencana kampanye (docs/business/creative_agent.md).

Blueprint v1 "Short-Term Priorities" 4 and the Initial Specialist "Creative"; Owner 2026-12-21: CR1–CR3
"Setuju dibuat", the moments list "Sudah cocok". Pembuat Konten (KT1) writes one draft and Pembuat Gambar
(AS1–AS4) makes one picture; this plans what to post, week by week, for a month or for one week, and joins the
two: under every item a 📣 button writes its draft and a 🖼️ button makes its picture.

Code chooses what goes in: the products (best sellers of 30 days, most stock ready, never drafted, as the
Monday ideas, KT2) and the moments of the period (fixed list below; Ramadan and Lebaran dates are estimates).
The AI (the best Claude model, the local AI when Claude does not answer) only sees each product as "kardus" with
its size and words such as "paling laris"; never a name, a price, a stock figure or any money record. Text that
still shows a price, a phone number, an account or a product name is cut by code.

Commands, Owner and Admins: `buat kampanye [bulan ini|bulan depan|minggu ini|minggu depan] [catatan: ...]`,
`kampanye` (the newest plans) and `kampanye K-3` (one plan with its buttons).
"""
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
import re

from core.app import business_voice, content, content_ideas, owner_directives
from core.app.business_members import DENIED, Reply, _private
from core.app.goods_receipt import _access, operator_reference

WIB = timezone(timedelta(hours=7))
ROLES = ("owner", "admin")
SCOPES = {"bulan ini": ("bulan", 0), "bulan depan": ("bulan", 1), "minggu ini": ("minggu", 0),
          "minggu depan": ("minggu", 1)}
PER_WEEK = {"bulan": 2, "minggu": 3}
MAX_PRODUCTS = 10
MAX_NOTE = 300
LISTED = 10
CHANNELS = ("instagram", "facebook", "tiktok", "youtube")
MONTHS = ("Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober",
          "November", "Desember")

MAKE = re.compile(r"buat(?:kan)? (?:rencana )?kampanye(?: (?P<scope>bulan ini|bulan depan|minggu ini|minggu depan))?"
                  r"(?: catatan:? ?(?P<note>.+))?", re.IGNORECASE | re.DOTALL)
LIST = ("kampanye", "daftar kampanye", "rencana kampanye")
SHOW = re.compile(r"kampanye k-? ?(?P<number>[0-9]{1,7})", re.IGNORECASE)
PRESS = re.compile(r"cr:(?P<kind>[kg]):(?P<number>[0-9]{1,7}):(?P<position>[0-9]{1,2})")

ONLY = "Hanya Owner dan Admin yang membuat rencana kampanye."
NOT_READY = "Rencana kampanye belum dipasang di server (migrasi 0041)."
NO_AI = "Rencana kampanye belum aktif: AI penulis belum tersedia di server."
FAILED = "AI belum bisa menyusun rencana sekarang. Coba lagi beberapa menit lagi."
NO_PRODUCTS = "Belum ada produk aktif. Tambah dulu di 🏷️ Produk."
HOW = ("Cara membuat rencana kampanye: buat kampanye [bulan ini, bulan depan, minggu ini, atau minggu depan] "
       "[catatan: ...]\nContoh: buat kampanye bulan depan catatan: fokus pembeli toko online\n"
       "Di web: 🏷️ Produk → 🎨 Kampanye → ➕ Tambah. Di bawah rencana ada tombol 📣 (draf konten) dan 🖼️ "
       "(gambar latar putih) untuk tiap butir.")
NONE_YET = "Belum ada rencana kampanye. " + HOW
FOOTER = ("Tekan 📣 untuk draf konten butir itu, 🖼️ untuk gambarnya (latar putih, dari foto terakhir produk). "
          "Tanpa harga; AIOS tidak memposting apa pun.")
WRITERS = {"claude": "Claude", "lokal": "AI lokal"}

SCHEMA = {"type": "object", "properties": {
    "ringkasan": {"type": "string"},
    "butir": {"type": "array", "items": {"type": "object", "properties": {
        "minggu": {"type": "integer"}, "produk": {"type": "string"},
        "saluran": {"type": "string", "enum": list(CHANNELS)}, "momen": {"type": "string"},
        "tema": {"type": "string"}, "pembuka": {"type": "string"}, "visual": {"type": "string"}},
        "required": ["minggu", "produk", "saluran", "momen", "tema", "pembuka", "visual"]}}},
    "required": ["ringkasan", "butir"]}
INSTRUCTIONS = (
    "Kamu pengarah kreatif untuk usaha kecil di Indonesia yang membuat dan menjual kardus, kotak, dan kemasan. "
    "Pembeli yang dituju: semua (pabrik dan pengrajin, toko, reseller, toko online, pembeli eceran). Susun "
    "rencana kampanye media sosial dalam bahasa Indonesia untuk PERIODE di bawah. Pakai hanya FAKTA; jangan "
    "mengarang ukuran, bahan, atau keunggulan. Sebut produk hanya dengan kodenya (P1, P2, ...) di kolom produk; "
    "di teks cukup \"kardus\" dan ukurannya, JANGAN menulis nama produk, kode, atau merek. JANGAN menulis harga, "
    "angka rupiah, diskon dalam rupiah, nomor telepon, rekening, alamat, atau tautan.\n"
    "Isi JSON:\n"
    "- ringkasan: 1 sampai 2 kalimat, gagasan besar kampanye periode ini\n"
    "- butir: tepat {count} butir, {per_week} untuk setiap minggu (minggu 1 sampai {weeks}); sebar produk dan "
    "saluran (instagram, facebook, tiktok, youtube = YouTube Shorts); utamakan produk yang laris atau stoknya "
    "banyak; kaitkan dengan MOMEN bila cocok\n"
    "  - minggu: nomor minggu\n"
    "  - produk: kode produk dari FAKTA\n"
    "  - saluran: instagram, facebook, tiktok, atau youtube\n"
    "  - momen: momen yang dipakai, atau teks kosong\n"
    "  - tema: tema butir ini, paling banyak 15 kata\n"
    "  - pembuka: kalimat pembuka yang menarik, paling banyak 8 kata (juga dipakai sebagai tulisan di gambar)\n"
    "  - visual: apa yang difoto atau direkam, paling banyak 30 kata\n"
    "Jawab hanya JSON.\n\n")

# Ramadan start and Idul Fitri, by estimate (the government sets the real dates each year).
RAMADAN = ((date(2026, 2, 18), date(2026, 3, 20)), (date(2027, 2, 8), date(2027, 3, 10)),
           (date(2028, 1, 28), date(2028, 2, 27)), (date(2029, 1, 16), date(2029, 2, 15)),
           (date(2030, 1, 5), date(2030, 2, 4)))


def _key(text):
    return " ".join(str(text or "").split())


def command_kind(text):
    """("make", scope, ahead, note) | ("list",) | ("show", number) | None."""
    key = _key(text)
    if not key:
        return None
    if key.casefold().rstrip("?.!") in LIST:
        return ("list",)
    asked = SHOW.fullmatch(key)
    if asked:
        return ("show", int(asked.group("number")))
    made = MAKE.fullmatch(key)
    if made:
        scope, ahead = SCOPES[(made.group("scope") or "bulan ini").casefold()]
        return ("make", scope, ahead, _key(made.group("note"))[:MAX_NOTE])
    return None


def weeks(scope, ahead, today):
    """The Mondays the plan covers."""
    monday = today - timedelta(days=today.weekday())
    if scope == "minggu":
        return [monday + timedelta(days=7 * ahead)]
    year, month = today.year + (today.month + ahead - 1) // 12, (today.month + ahead - 1) % 12 + 1
    first, last = date(year, month, 1), date(year, month, monthrange(year, month)[1])
    start = monday if ahead == 0 else first + timedelta(days=-first.weekday() % 7)
    found = []
    while start <= last:
        found.append(start)
        start += timedelta(days=7)
    return found


def moments(start, end):
    """[(first day, text)] of the moments that touch start..end (the list the Owner approved)."""
    found = []

    def add(first, last, text):
        if first <= end and last >= start:
            found.append((first, text))

    for year in range(start.year, end.year + 1):
        for month in range(1, 13):
            day = date(year, month, month)
            text = {11: "Harbolnas 11.11, hari belanja online", 12: "Harbolnas 12.12, hari belanja online nasional"}
            add(day, day, f"{day:%d-%m}: " + text.get(month, f"tanggal kembar {month}.{month}, promo belanja online"))
        add(date(year, 7, 1), date(year, 7, 20), "Juli: musim tahun ajaran baru")
        add(date(year, 12, 20), date(year, 12, 31), "20–31 Desember: akhir tahun, kiriman ramai dan stok ulang")
    for fasting, feast in RAMADAN:
        add(fasting - timedelta(days=28), fasting - timedelta(days=1),
            f"menjelang Ramadan (mulai sekitar {fasting:%d-%m-%Y}): pesanan kemasan hampers dan parsel mulai ramai")
        add(fasting, feast - timedelta(days=1), "Ramadan (perkiraan): hampers, parsel, dan kiriman Lebaran")
        add(feast, feast + timedelta(days=6), f"Lebaran sekitar {feast:%d-%m-%Y} (perkiraan)")
    return sorted(found)


def chosen_products(rows, limit=MAX_PRODUCTS):
    """[(row, words)] for the AI: the Monday ideas' order first, then other products ready in stock."""
    by_name = {row["name"]: row for row in rows}
    reasons = {content_ideas.SOLD: "paling laris", content_ideas.STOCK: "stok banyak, perlu didorong",
               content_ideas.NEVER: "belum pernah dibuat konten", content_ideas.READY: "siap kirim"}
    plain = [{**row, "drafted_week": False, "used_recently": False} for row in rows]
    found = [(by_name[name], reasons[reason]) for name, reason, _ in content_ideas.ideas(plain, limit)]
    names = {row["name"] for row, _ in found}
    for row in rows:
        if len(found) < limit and row["name"] not in names and (row.get("stock") or 0) > 0:
            found.append((row, "siap kirim"))
            names.add(row["name"])
    for row in rows:
        if len(found) < limit and row["name"] not in names:
            found.append((row, ""))
            names.add(row["name"])
    return found


def request(scope, mondays, products, note):
    """The only facts the AI reads: no name, price, stock figure or money record."""
    end = mondays[-1] + timedelta(days=6)
    lines = [f"PERIODE: {mondays[0]:%d-%m-%Y} s.d. {end:%d-%m-%Y}, {len(mondays)} minggu"]
    lines += [f"- minggu {number}: mulai {monday:%d-%m-%Y}" for number, monday in enumerate(mondays, 1)]
    found = moments(mondays[0], end)
    lines.append("MOMEN:" if found else "MOMEN: tidak ada momen khusus")
    lines += [f"- {text}" for _, text in found]
    lines.append("FAKTA PRODUK:")
    for number, (row, words) in enumerate(products, 1):
        ready = "; ready" if (row.get("stock") or 0) > 0 else ""
        lines.append(f"- P{number}: {content.public_name(row.get('size'))}{ready}" + (f"; {words}" if words else ""))
    if note:
        lines.append(f"CATATAN OWNER: {note}")
    return "\n".join(lines)


def _short(text, limit):
    text = _key(text)
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(" ,.;:")


def plan_items(answer, mondays, products, per_week, hidden):
    """The cleaned items from the AI's answer; [] when nothing usable."""
    codes = {f"p{number}": row for number, (row, _) in enumerate(products, 1)}
    items, counts = [], {}
    for raw in answer.get("butir") if isinstance(answer.get("butir"), list) else []:
        if not isinstance(raw, dict):
            continue
        try:
            week = int(raw.get("minggu"))
        except (TypeError, ValueError):
            continue
        row = codes.get(_key(raw.get("produk")).casefold())
        theme = _short(content._clean(raw.get("tema"), 400, hidden), 200)
        if not 1 <= week <= len(mondays) or row is None or not theme or counts.get(week, 0) >= per_week:
            continue
        counts[week] = counts.get(week, 0) + 1
        channel = _key(raw.get("saluran")).casefold()
        items.append({"week_start": mondays[week - 1], "product_id": row["product_id"], "product_name": row["name"],
                      "size": row.get("size"),
                      "channel": channel if channel in CHANNELS else CHANNELS[len(items) % len(CHANNELS)],
                      "moment": _short(content._clean(raw.get("momen"), 300, hidden), 120) or None,
                      "theme": theme, "hook": _short(content._clean(raw.get("pembuka"), 300, hidden), 60) or None,
                      "visual": _short(content._clean(raw.get("visual"), 800, hidden), 400) or None})
    items.sort(key=lambda item: item["week_start"])
    for position, item in enumerate(items, 1):
        item["position"] = position
    return items


def shown(plan):
    """A kept plan as text, with its items."""
    lines = [f"🎨 Kampanye K-{plan['number']} · {plan_title(plan)} · ditulis {WRITERS[plan['written_by']]}"]
    if plan.get("summary"):
        lines.append(plan["summary"])
    if plan.get("note"):
        lines.append(f"Catatan: {plan['note']}")
    week = None
    for item in plan.get("items", ()):
        if item["week_start"] != week:
            week = item["week_start"]
            lines.append(f"\n📅 Minggu mulai {week:%d-%m-%Y}")
        done = " · ✅ sudah dibuat" if item.get("done_at") else ""
        lines.append(f"{item['position']}. {item['product_name']} · {content.LABELS[item['channel']]}"
                     + (f" · {item['moment']}" if item.get("moment") else "") + done)
        lines.append(f"   Tema: {item['theme']}")
        if item.get("hook"):
            lines.append(f"   Pembuka: {item['hook']}")
        if item.get("visual"):
            lines.append(f"   Visual: {item['visual']}")
    lines.append("\n" + FOOTER)
    return "\n".join(lines)


def plan_title(plan):
    start = plan["period_start"]
    if plan["scope"] == "minggu":
        return f"minggu mulai {start:%d-%m-%Y}"
    middle = start + (plan["period_end"] - start) / 2
    return f"bulan {MONTHS[middle.month - 1]} {middle.year}"


def buttons(plan):
    """One row per item: 📣 its draft, 🖼️ its picture."""
    return tuple(((f"📣 Konten {item['position']}", f"cr:k:{plan['number']}:{item['position']}"),
                  (f"🖼️ Gambar {item['position']}", f"cr:g:{plan['number']}:{item['position']}"))
                 for item in plan.get("items", ()))


def content_command(item, number):
    """The KT1 command a 📣 press runs."""
    note = _key(f"kampanye K-{number}: {item['theme']}"
                + (f". Kalimat pembuka: {item['hook']}" if item.get("hook") else "")
                + (f". Visual: {item['visual']}" if item.get("visual") else ""))[:content.MAX_NOTE]
    return f"buat konten {item['product_name']} untuk {item['channel']} santai catatan: {note}"


def image_command(item):
    """The AS1 command a 🖼️ press runs: the newest photo, white background, the opening line on it."""
    words = f" tulisan: {_short(item['hook'], 60)}" if item.get("hook") else ""
    return f"gambar {item['product_name']} label latar putih{words}"


class CampaignMaker:
    """`models`: (name, model) pairs tried in order; each model has answer(instructions, sentence, schema)."""

    def __init__(self, transactions, models=(), today=None):
        self._transactions = transactions
        self._models = tuple(models)
        self._today = today or (lambda: datetime.now(WIB).date())

    def _refused(self, tx, actor):
        access = _access(tx, actor.user_id)
        if access is None:
            return DENIED
        if access[0] not in ROLES:
            return ONLY
        if not tx.campaign_ready():
            return NOT_READY
        return None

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
                return [Reply(actor.chat_id, self._list(tx.campaign_plans(LISTED), tx.campaign_items(200)))]
            if kind[0] == "show":
                plan = tx.campaign_plan(kind[1])
                if plan is None:
                    return [Reply(actor.chat_id, f"Kampanye K-{kind[1]} tidak ada.")]
                return [Reply(actor.chat_id, shown(plan), buttons(plan))]
            day = self._today()
            rows = tx.campaign_products(day)
        if not self._models:
            return [Reply(actor.chat_id, NO_AI)]
        if not rows:
            return [Reply(actor.chat_id, NO_PRODUCTS)]
        found = self._make(actor, kind[1:], rows, day)
        if isinstance(found, str):
            return [Reply(actor.chat_id, found)]
        return [Reply(actor.chat_id, shown(found), buttons(found))]

    def press(self, actor, data):
        """A 📣 or 🖼️ button: ("content" | "image", the command to run) or Replies (refused, not found)."""
        pressed = PRESS.fullmatch(data or "")
        if pressed is None:
            return []
        if not _private(actor):
            return [Reply(actor.chat_id, DENIED)]
        number, position = int(pressed.group("number")), int(pressed.group("position"))
        with self._transactions() as tx:
            refused = self._refused(tx, actor)
            if refused:
                return [Reply(actor.chat_id, refused)]
            item = tx.campaign_item(number, position)
            if item is None:
                return [Reply(actor.chat_id, f"Butir {position} kampanye K-{number} tidak ada.")]
            if pressed.group("kind") == "g":
                return ("image", image_command(item))
            tx.mark_campaign_item(number, position, operator_reference(actor.user_id))
        return ("content", content_command(item, number))

    @staticmethod
    def _list(plans, items):
        if not plans:
            return NONE_YET
        counts = {}
        for item in items:
            total, done = counts.get(item["plan_number"], (0, 0))
            counts[item["plan_number"]] = (total + 1, done + (1 if item.get("done_at") else 0))
        lines = ["🎨 Rencana kampanye terbaru (ketik kampanye K-angka untuk isi dan tombolnya):"]
        for plan in plans:
            total, done = counts.get(plan["number"], (0, 0))
            lines.append(f"- K-{plan['number']} {plan_title(plan)} · {total} butir, {done} sudah dibuat")
        return "\n".join(lines)

    def _make(self, actor, wanted, rows, day):
        scope, ahead, note = wanted
        mondays = weeks(scope, ahead, day)
        per_week = PER_WEEK[scope]
        products = chosen_products(rows)
        hidden = tuple(_key(row["name"]).casefold() for row in rows if len(_key(row["name"])) >= 4)
        instructions = owner_directives.block("konten") + business_voice.block() + INSTRUCTIONS.format(
            count=per_week * len(mondays), per_week=per_week, weeks=len(mondays))
        sentence = request(scope, mondays, products, note)
        for writer, model in self._models:
            try:
                answer = model.answer(instructions, sentence, SCHEMA)
            except Exception as error:
                print(f"Campaign: {writer} unavailable ({type(error).__name__})", flush=True)
                continue
            items = plan_items(answer, mondays, products, per_week, hidden) if isinstance(answer, dict) else []
            if not items:
                continue
            summary = _short(content._clean(answer.get("ringkasan"), 1600, hidden), 800) or None
            plan = {"scope": scope, "period_start": mondays[0], "period_end": mondays[-1] + timedelta(days=6),
                    "note": note or None, "summary": summary,
                    "written_by": "claude" if writer == "Claude" else "lokal", "items": items}
            with self._transactions() as tx:
                plan["number"] = tx.add_campaign_plan(scope, plan["period_start"], plan["period_end"], plan["note"],
                                                      summary, plan["written_by"], items,
                                                      operator_reference(actor.user_id))
            print(f"Campaign: plan written by {writer}", flush=True)
            return plan
        return FAILED
