#!/usr/bin/env python3
"""AIOS health check: tell the Owner on Telegram when something needs attention.

Run as root every 10 minutes by aios-health.timer, with runtime.env as the
environment. It checks the bot service, PostgreSQL, the Ollama container (when
photo reading is on), the nightly backup and free disk space. It sends a
message when a problem appears, repeats it every REPEAT_HOURS while it lasts,
says when everything is normal again, and sends a short morning report so the
Owner knows the check itself is alive.

CTO (docs/business/cto.md): every run also writes a technical summary without
secrets to STATUS_DIR/teknis.json, which the web page 🛠️ Teknis reads (CT1);
on Monday morning it sends a weekly technical report with advice (CT2); and
`--pasang`, run by the Owner after a deploy, answers PASANG OK or lists what is
missing (CT3). The summary holds counts, dates and names only: never log
lines, data, or settings values.

Standard library only, so it runs with the system python3 even when the bot's
virtual environment is broken. The chat is the active Owner from the
database (a Telegram private chat has the user's ID); no ID is kept in
configuration. Prints no secrets.
"""
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

ZONE = ZoneInfo("Asia/Jakarta")
STATE_FILE = Path(os.environ.get("AIOS_HEALTH_STATE", "/var/lib/aios-health/state.json"))
BACKUP_ROOT = Path(os.environ.get("AIOS_BACKUP_ROOT", "/opt/aios/backups/daily"))
DISK_PATH = os.environ.get("AIOS_HEALTH_DISK_PATH", "/")
DISK_LIMIT = 85  # percent used
BACKUP_MAX_AGE = timedelta(hours=26)  # nightly at 02:17 plus slack
REPEAT_HOURS = 6
REPORT_HOUR = 7
BACKUP_NAME = re.compile(r"[0-9]{8}-[0-9]{6}")
SOURCE = Path(os.environ.get("AIOS_SOURCE_ROOT", "/opt/aios-src"))
STATUS_DIR = Path(os.environ.get("AIOS_STATUS_DIR", "/opt/aios/data/status"))
MODEL = Path("/opt/aios/data/models/isnet-general-use.onnx")
REBOOT_FLAG = Path("/var/run/reboot-required")
WEEK_DAY = 0  # Monday (Owner 2026-12-21: laporan teknis Senin 07.00)
KEEP_DAYS = 14
RESTORE_MAX_AGE = timedelta(days=30)
CREATED = re.compile(r"CREATE TABLE\s+(?:IF NOT EXISTS\s+)?(?:public\.)?(\w+)", re.IGNORECASE)
ALTERED = re.compile(r"ALTER TABLE\s+(?:IF EXISTS\s+)?(?:ONLY\s+)?(?:public\.)?(\w+)", re.IGNORECASE)
ADDED = re.compile(r"\bADD COLUMN\s+(?:IF NOT EXISTS\s+)?(\w+)", re.IGNORECASE)
DROPPED = re.compile(r"DROP TABLE\s+(?:IF EXISTS\s+)?(?:public\.)?(\w+)", re.IGNORECASE)
STARTUP = re.compile(r"^([A-Z][A-Za-z /()-]{1,40}): (enabled|DISABLED)\b")
EXCEPTION = re.compile(r"^((?:[A-Za-z_]\w*\.)*[A-Za-z_]\w*(?:Error|Exception))(?::|$)")
PRIVILEGES = ("SELECT", "INSERT", "UPDATE", "DELETE")


def run(*command):
    """(exit code, trimmed stdout); never raises for a missing tool."""
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return 127, ""
    return done.returncode, done.stdout.strip()


def latest_backup(root=None):
    root = BACKUP_ROOT if root is None else root
    try:
        names = sorted(p.name for p in root.iterdir() if p.is_dir() and BACKUP_NAME.fullmatch(p.name))
    except OSError:
        return None
    if not names:
        return None
    # The backup script stamps folders with the host's local `date`, so read
    # the stamp in the host's local zone, whatever it is.
    return datetime.strptime(names[-1], "%Y%m%d-%H%M%S").astimezone(ZONE)


def disk_used_percent(path=None):
    usage = shutil.disk_usage(DISK_PATH if path is None else path)
    return round(usage.used * 100 / usage.total)


def problems(now, env, runner=run, backup=latest_backup, disk=disk_used_percent):
    """Return {key: message in Indonesian} for everything that needs attention."""
    found = {}
    code, out = runner("systemctl", "is-active", "aios")
    if out != "active":
        found["bot"] = "Bot AIOS tidak berjalan (status: " + (out or "tidak diketahui") + ")."
    code, out = runner("docker", "inspect", "-f", "{{.State.Health.Status}}", "aios-postgres")
    if out != "healthy":
        found["database"] = "Database tidak sehat (status: " + (out or "tidak ditemukan") + ")."
    if env.get("AIOS_GOODS_RECEIPT_PHOTO_ENABLED") == "1":
        code, out = runner("docker", "inspect", "-f", "{{.State.Running}}", "aios-ollama")
        if out != "true":
            found["ollama"] = "AI baca foto (Ollama) tidak berjalan; foto surat jalan tidak bisa dibaca."
    code, out = runner("systemctl", "show", "-p", "Result", "--value", "aios-backup.service")
    last = backup()
    if out not in ("", "success"):
        found["backup"] = "Backup malam terakhir GAGAL."
    elif last is None or now - last > BACKUP_MAX_AGE:
        when = "belum ada" if last is None else last.strftime("%d-%m-%Y %H:%M")
        found["backup"] = f"Tidak ada backup baru dalam 26 jam terakhir (terakhir: {when})."
    used = disk()
    if used >= DISK_LIMIT:
        found["disk"] = f"Disk server hampir penuh: terpakai {used}%."
    return found


NO_OWNER = "no active owner"
NAMES = {"bot": "bot", "database": "database", "ollama": "AI baca foto", "backup": "backup", "disk": "disk"}


def owner_chat(runner=run):
    """The active Owner's chat; NO_OWNER if none; None if the database could not say."""
    code, out = runner("docker", "exec", "aios-postgres", "sh", "-c",
                       'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc '
                       '"SELECT telegram_user_id FROM business_owner WHERE active"')
    if code != 0:
        return None
    if out == "":
        return NO_OWNER
    return int(out) if out.isdigit() else None


def send(token, chat_id, text):
    data = urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode()
    request = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=data)
    with urllib.request.urlopen(request, timeout=30) as response:
        if json.load(response).get("ok") is not True:
            raise RuntimeError("Telegram refused the message")


def load_state(path=None):
    path = STATE_FILE if path is None else path
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def save_state(state, path=None):
    path = STATE_FILE if path is None else path
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(state))
    temporary.replace(path)


def messages(now, found, state, disk_percent, last_backup):
    """Decide what to send, and the next state. Pure; no I/O."""
    out = []
    if not state.get("started"):
        out.append("✅ Pemantauan AIOS aktif. Pesan akan dikirim bila bot mati, database atau AI baca "
                   "foto bermasalah, backup malam gagal, atau disk hampir penuh; dan setiap pagi "
                   f"pukul {REPORT_HOUR:02d}.00 WIB ada laporan singkat.")
        state = {**state, "started": now.isoformat()}
    old = state.get("problems", {})
    last_alert = state.get("last_alert")
    stamp = now.strftime("%d-%m-%Y %H:%M")
    new = {key: text for key, text in found.items() if key not in old}
    gone = [key for key in old if key not in found]
    repeat = bool(found) and last_alert is not None and (
        now - datetime.fromisoformat(last_alert) >= timedelta(hours=REPEAT_HOURS))
    if new or repeat:
        lines = "\n".join("- " + text for text in found.values())
        heading = "PERLU DICEK" if new else "MASIH BERMASALAH"
        out.append(f"⚠️ AIOS {heading} ({stamp} WIB)\n{lines}")
        last_alert = now.isoformat()
    if gone:
        out.append(f"✅ AIOS normal kembali ({stamp} WIB): "
                   + ", ".join(NAMES.get(key, key) for key in gone) + ".")
    if not found:
        last_alert = None
    today = now.date().isoformat()
    if now.hour >= REPORT_HOUR and state.get("last_report") != today:
        backup_text = "belum ada" if last_backup is None else last_backup.strftime("%d-%m-%Y %H:%M")
        status = "semua normal" if not found else f"{len(found)} masalah (lihat pesan sebelumnya)"
        out.append(f"🗓️ Laporan pagi AIOS: {status}. Disk terpakai {disk_percent}%. "
                   f"Backup terakhir: {backup_text} WIB.")
        state = {**state, "last_report": today}
    return out, {**state, "problems": found, "last_alert": last_alert}


# ---------------------------------------------------------------- CTO (docs/business/cto.md)

def psql(sql, runner=run):
    """(exit code, output) of one query in the AIOS database; the query is an argument, never shell text."""
    return runner("docker", "exec", "aios-postgres", "sh", "-c",
                  'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "$1"', "sh", sql)


def _sql_text(path):
    try:
        return re.sub(r"--[^\n]*", "", path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return ""


def migration_tables(root=None):
    """[(number, tables and "table.column"s created, tables dropped)] of the repo's up migrations, in order."""
    folder = (SOURCE if root is None else root) / "migrations" / "postgres"
    found = []
    for path in sorted(folder.glob("*.up.sql")):
        text = _sql_text(path)
        created = CREATED.findall(text)
        for statement in text.split(";"):
            altered = ALTERED.match(statement.strip())
            if altered:
                created += [f"{altered.group(1)}.{column}" for column in ADDED.findall(statement)]
        found.append((path.name.split("_", 1)[0], created, DROPPED.findall(text)))
    return found


def missing_migrations(existing, migrations):
    """Numbers of the migrations whose tables are not in the database."""
    made_by = {}
    for number, created, dropped in migrations:
        for table in dropped:
            made_by.pop(table.lower(), None)
        gone = {table.lower() for table in dropped}
        for table in created:
            if table.lower() not in gone:  # created and dropped in the same migration
                made_by[table.lower()] = number
    # A column added to a table that a later migration dropped is gone with it.
    made_by = {name: number for name, number in made_by.items()
               if "." not in name or name.split(".", 1)[0] in made_by}
    return sorted({number for table, number in made_by.items() if table not in existing})


def table_names(runner=run):
    """The database's tables and "table.column"s; None if unreadable."""
    code, out = psql("SELECT tablename FROM pg_tables WHERE schemaname = 'public' UNION ALL "
                     "SELECT table_name || '.' || column_name FROM information_schema.columns "
                     "WHERE table_schema = 'public'", runner)
    return None if code != 0 else set(out.split())


def grant_checks(root=None):
    """[(file, role, table, column or "", privilege)] from scripts/admin/*_runtime_role.sql."""
    folder = (SOURCE if root is None else root) / "scripts" / "admin"
    checks = []
    for path in sorted(folder.glob("*_runtime_role.sql")):
        for statement in _sql_text(path).split(";"):
            statement = " ".join(statement.split())
            match = re.fullmatch(r"GRANT (.+?) ON (?:TABLE )?([\w., ]+?) TO (\w+)", statement, re.IGNORECASE)
            if not match or match.group(2).upper().startswith("SCHEMA"):
                continue
            tables = [name.strip().removeprefix("public.") for name in match.group(2).split(",")]
            for privilege, columns in re.findall(r"(\w+)\s*(?:\(([^)]*)\))?", match.group(1)):
                if privilege.upper() not in PRIVILEGES:
                    continue
                for table in tables:
                    for column in ([c.strip() for c in columns.split(",")] if columns else [""]):
                        if re.fullmatch(r"\w+", table) and re.fullmatch(r"\w*", column):
                            checks.append((path.name, match.group(3), table, column, privilege.upper()))
    return checks


def missing_grants(checks, runner=run):
    """Grant files not fully applied (for roles, tables and columns that exist); None if unreadable."""
    if not checks:
        return []
    rows = ", ".join(f"({number}, '{role}', '{table}', '{column}', '{privilege}')"
                     for number, (_, role, table, column, privilege) in enumerate(checks))
    sql = ("SELECT i FROM (VALUES " + rows + ") AS v(i, r, t, c, p) WHERE CASE "
           "WHEN NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN false "
           "WHEN to_regclass('public.' || t) IS NULL THEN false "
           "WHEN c <> '' AND NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'public' "
           "AND table_name = t AND column_name = c) THEN false "
           "WHEN c = '' THEN NOT has_table_privilege(r, 'public.' || t, p) "
           "ELSE NOT has_column_privilege(r, 'public.' || t, c, p) END")
    code, out = psql(sql, runner)
    if code != 0:
        return None
    return sorted({checks[int(i)][0] for i in out.split() if i.isdigit() and int(i) < len(checks)})


def journal(since, runner=run):
    """The bot's log lines since a time ("-24h", "@<unix time>"); None if unreadable. Never stored or shown."""
    code, out = runner("journalctl", "-u", "aios", "--since", since, "-o", "cat", "--no-pager", "-q")
    return None if code != 0 else out.splitlines()


def log_errors(lines):
    """How many errors and their kinds (the exception's name only, never its message)."""
    count, kinds, inside, chained = 0, {}, False, False
    for line in lines:
        if line.startswith("Traceback (most recent call last)"):
            count += 0 if chained else 1
            inside, chained = True, False
            continue
        if line.startswith(("During handling of the above exception", "The above exception was")):
            inside, chained = False, True
            continue
        if inside and line and not line[0].isspace():
            name = line.split(":", 1)[0].strip()
            name = name.rsplit(".", 1)[-1] if re.fullmatch(r"[\w.]{1,80}", name) else "lainnya"
            kinds[name] = kinds.get(name, 0) + 1
            inside = False
    return {"count": count, "kinds": sorted(kinds.items(), key=lambda item: (-item[1], item[0]))[:3]}


def features(lines):
    """The bot's startup lines: which features are on and off."""
    on, off = [], []
    for line in lines:
        match = STARTUP.match(line)
        if match:
            target = on if match.group(2) == "enabled" else off
            if match.group(1) not in on + off:
                target.append(match.group(1))
    return {"on": on, "off": off}


def service_start(runner=run):
    """When the bot service last started (unix time), or None."""
    code, out = runner("systemctl", "show", "-p", "ActiveEnterTimestamp", "--timestamp=unix", "aios")
    match = re.search(r"@(\d+)", out)
    return int(match.group(1)) if code == 0 and match else None


def code_version(runner=run, root=None):
    root = SOURCE if root is None else root
    code, out = runner("git", "-c", f"safe.directory={root}", "-C", str(root), "log", "-1",
                       "--format=%h%x09%ct%x09%s")
    parts = out.split("\t", 2)
    if code != 0 or len(parts) != 3 or not parts[1].isdigit():
        return None
    number = re.search(r"#(\d+)", parts[2])
    return {"commit": parts[0], "at": datetime.fromtimestamp(int(parts[1]), ZONE).isoformat(timespec="minutes"),
            "pr": number.group(1) if number else None}


def memory_used_percent(path="/proc/meminfo"):
    try:
        values = {key: int(value.split()[0]) for key, value in
                  (line.split(":", 1) for line in Path(path).read_text().splitlines() if ":" in line)}
    except (OSError, ValueError, IndexError):
        return None
    total, free = values.get("MemTotal"), values.get("MemAvailable")
    return None if not total or free is None else round((total - free) * 100 / total)


def uptime_days(path="/proc/uptime"):
    try:
        return int(float(Path(path).read_text().split()[0]) // 86400)
    except (OSError, ValueError, IndexError):
        return None


def updates(runner=run):
    """CT4 (Owner 2026-12-22: "Untuk ct4 sampe i3-b saya ok"): {"all": n, "security": n} of the Ubuntu packages
    that can be updated now, from a simulation (nothing is installed or locked); None when unreadable.
    The package lists are as fresh as the server's own daily apt update."""
    code, out = runner("apt-get", "-s", "-o", "Debug::NoLocking=1", "dist-upgrade")
    if code != 0:
        return None
    return count_updates(out)


def count_updates(text):
    """Count the "Inst" lines of an apt-get simulation; security ones come from a -security pocket. Pure."""
    found = [line for line in text.splitlines() if line.startswith("Inst ")]
    return {"all": len(found), "security": sum(1 for line in found if "-security" in line)}


def restore_record(path=None):
    """The last restore test (written by aios_restore_test.sh), or None."""
    path = STATUS_DIR / "pemulihan.json" if path is None else path
    try:
        data = json.loads(path.read_text())
        return {"at": str(data["at"]), "same": bool(data["same"])}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def technical(now, found, env, runner=run, backup=latest_backup, disk=disk_used_percent):
    """CT1: the technical summary for the web page 🛠️ Teknis. Counts, dates and names only."""
    tables = table_names(runner)
    migrations = migration_tables()
    start = service_start(runner)
    started = journal(f"@{start}", runner) if start else None
    recent = journal("-24h", runner)
    last = backup()
    return {
        "checked_at": now.isoformat(timespec="minutes"),
        "problems": found,
        "started_at": None if start is None else datetime.fromtimestamp(start, ZONE).isoformat(timespec="minutes"),
        "photo_ai": None if env.get("AIOS_GOODS_RECEIPT_PHOTO_ENABLED") != "1" else "ollama" not in found,
        "background_model": MODEL.exists(),
        "backup": {"at": None if last is None else last.isoformat(timespec="minutes"), "ok": "backup" not in found},
        "restore": restore_record(),
        "disk": disk(),
        "memory": memory_used_percent(),
        "uptime_days": uptime_days(),
        "reboot": REBOOT_FLAG.exists(),
        "updates": updates(runner),
        "code": code_version(runner),
        "migrations": None if tables is None else {
            "latest": migrations[-1][0] if migrations else None,
            "missing": missing_migrations(tables, migrations)},
        "grants": None if tables is None else missing_grants(grant_checks(), runner),
        "errors": None if recent is None else log_errors(recent),
        "features": None if started is None else features(started),
    }


def advice(now, summary, disk_before=None, backup_bad=False):
    """Plain advice for the Owner from the summary (CT1 page and CT2 report). Pure."""
    tips = []
    disk, memory = summary.get("disk"), summary.get("memory")
    if disk is not None and disk >= 75:
        tips.append(f"Disk sudah {disk}% terpakai; minta panduan membersihkan sebelum 85%.")
    elif disk is not None and disk_before is not None and disk - disk_before >= 5:
        tips.append(f"Disk naik {disk - disk_before}% dalam seminggu; perlu dipantau.")
    if memory is not None and memory >= 90:
        tips.append(f"Memori server hampir penuh ({memory}%); minta panduan.")
    if backup_bad or not (summary.get("backup") or {}).get("ok", True):
        tips.append("Backup tidak lengkap; lihat pesan peringatan atau 🛠️ Teknis di web.")
    restore = summary.get("restore")
    try:
        old = restore is None or now - datetime.fromisoformat(restore["at"]) > RESTORE_MAX_AGE
    except (ValueError, TypeError):
        old = True
    if old:
        tips.append("Uji pemulihan backup belum dijalankan dalam 30 hari; minta kotak perintahnya.")
    missing = (summary.get("migrations") or {}).get("missing")
    if missing:
        tips.append("Migrasi database belum terpasang: " + ", ".join(missing) + "; minta kotak perintahnya.")
    if summary.get("grants"):
        tips.append("Hak akses database belum lengkap: " + ", ".join(summary["grants"]) + "; minta kotak perintahnya.")
    errors = summary.get("errors")
    if errors and errors.get("count"):
        tips.append(f"Ada {errors['count']} kesalahan di catatan bot 24 jam terakhir; lihat 🛠️ Teknis di web.")
    found = summary.get("updates") or {}
    if found.get("security"):
        tips.append(f"Ada {found['security']} pembaruan keamanan server; jalankan kotak CT4 di cto.md (pembaruan "
                    "keamanan).")
    if summary.get("reboot"):
        tips.append("Server perlu dinyalakan ulang untuk menyelesaikan pembaruan; minta panduan.")
    return tips


def write_status(summary, directory=None):
    """Write teknis.json readable by the bot (no secrets in it); atomic."""
    directory = STATUS_DIR if directory is None else directory
    directory.mkdir(parents=True, exist_ok=True)
    directory.chmod(0o755)
    temporary = directory / "teknis.json.tmp"
    temporary.write_text(json.dumps(summary, ensure_ascii=False))
    temporary.chmod(0o644)
    temporary.replace(directory / "teknis.json")


def track_day(state, now, found, disk_percent):
    """Remember each day's problems and disk for the weekly report (CT2)."""
    days = dict(state.get("days", {}))
    today = now.date().isoformat()
    seen = days.get(today, {}).get("p", [])
    days[today] = {"p": sorted(set(seen) | set(found)), "disk": disk_percent}
    keep = (now.date() - timedelta(days=KEEP_DAYS)).isoformat()
    return {**state, "days": {day: value for day, value in days.items() if day >= keep}}


def weekly(now, state, summary):
    """CT2: the Monday technical report and the next state; (None, state) on other runs. Pure."""
    today = now.date()
    if now.weekday() != WEEK_DAY or now.hour < REPORT_HOUR or state.get("last_week") == today.isoformat():
        return None, state
    first, last = today - timedelta(days=7), today - timedelta(days=1)
    days = state.get("days", {})
    seen = [days[day.isoformat()] for day in (first + timedelta(days=n) for n in range(7)) if day.isoformat() in days]
    healthy = sum(1 for day in seen if not day["p"])
    backups = sum(1 for day in seen if "backup" not in day["p"])
    counts = {}
    for day in seen:
        for key in day["p"]:
            counts[key] = counts.get(key, 0) + 1
    lines = [f"🛠️ Laporan teknis mingguan AIOS ({first:%d-%m} s.d. {last:%d-%m-%Y})"]
    if seen:
        lines.append(f"Sehat penuh: {healthy} dari {len(seen)} hari tercatat"
                     + (f" ({7 - len(seen)} hari tidak tercatat)" if len(seen) < 7 else ""))
        lines.append(f"Backup baik: {backups} dari {len(seen)} hari")
    else:
        lines.append("Minggu lalu belum tercatat (pemantauan mingguan baru mulai).")
    if counts:
        lines.append("Gangguan: " + ", ".join(f"{NAMES.get(key, key)} {n} hari" for key, n in sorted(counts.items())))
    disk_before = seen[0].get("disk") if seen else None
    if summary.get("disk") is not None:
        lines.append(f"Disk terpakai: {summary['disk']}%"
                     + (f" (awal minggu {disk_before}%)" if disk_before is not None else ""))
    if summary.get("memory") is not None:
        lines.append(f"Memori terpakai: {summary['memory']}%")
    if summary.get("errors") is not None:
        lines.append(f"Kesalahan bot 24 jam terakhir: {summary['errors']['count']}")
    if summary.get("updates") is not None:
        lines.append(f"Pembaruan server: {summary['updates']['all']} paket, {summary['updates']['security']} "
                     "di antaranya keamanan")
    tips = advice(now, summary, disk_before, backups < len(seen))
    lines.append("Saran:")
    lines += ["- " + tip for tip in tips] or ["- Tidak ada yang perlu dilakukan. 👍"]
    return "\n".join(lines), {**state, "last_week": today.isoformat()}


def head_moved(root=None):
    """When the deployed code last moved (git writes .git/logs/HEAD on every merge), or None."""
    try:
        return int(((SOURCE if root is None else root) / ".git" / "logs" / "HEAD").stat().st_mtime)
    except OSError:
        return None


def deploy_check(runner=run, root=None, moved=head_moved):
    """CT3: (ok, lines) after a deploy. Read only."""
    root = SOURCE if root is None else root
    lines, ok = [], True
    git = ("git", "-c", f"safe.directory={root}", "-C", str(root))
    head_code, head = runner(*git, "rev-parse", "HEAD")
    origin_code, origin = runner(*git, "rev-parse", "origin/main")
    if head_code or origin_code or not head:
        ok = False
        lines.append("❌ Kode: tidak terbaca.")
    elif head != origin:
        ok = False
        lines.append("❌ Kode belum sama dengan GitHub; jalankan kotak pasang lagi.")
    else:
        version = code_version(runner, root) or {}
        lines.append(f"✅ Kode terbaru: {version.get('commit', head[:7])}"
                     + (f" (PR #{version['pr']})" if version.get("pr") else "") + ".")
    code, active = runner("systemctl", "is-active", "aios")
    start = service_start(runner)
    changed = moved(root)
    if active != "active":
        ok = False
        lines.append(f"❌ Bot tidak berjalan (status: {active or 'tidak diketahui'}).")
    elif start and changed and start < changed:
        ok = False
        lines.append("❌ Bot belum dinyalakan ulang sesudah kode baru.")
    else:
        lines.append("✅ Bot berjalan.")
    tables = table_names(runner)
    if tables is None:
        ok = False
        lines.append("❌ Database tidak terbaca.")
    else:
        migrations = migration_tables(root)
        missing = missing_migrations(tables, migrations)
        if missing:
            ok = False
            lines.append("❌ Migrasi belum terpasang: " + ", ".join(missing) + ".")
        else:
            lines.append("✅ Migrasi database lengkap"
                         + (f" (terakhir {migrations[-1][0]})." if migrations else "."))
        grants = missing_grants(grant_checks(root), runner)
        if grants is None:
            ok = False
            lines.append("❌ Hak akses tidak terbaca.")
        elif grants:
            ok = False
            lines.append("❌ Hak akses belum diberikan: " + ", ".join(grants) + ".")
        else:
            lines.append("✅ Hak akses database lengkap.")
    since = journal(f"@{start}", runner) if start else None
    if since is None:
        lines.append("⚠️ Catatan bot tidak terbaca.")
    else:
        errors = log_errors(since)
        if errors["count"]:
            ok = False
            lines.append(f"❌ {errors['count']} kesalahan sejak bot dinyalakan ("
                         + ", ".join(f"{name} {n}" for name, n in errors["kinds"]) + ").")
        else:
            lines.append("✅ Tidak ada kesalahan sejak bot dinyalakan.")
        found = features(since)
        lines.append(f"✅ {len(found['on'])} fitur aktif.")
        if found["off"]:
            lines.append("ℹ️ Nonaktif: " + ", ".join(found["off"]) + ".")
    lines.append("PASANG OK" if ok else "PASANG BELUM OK")
    return ok, lines


def main(arguments=None):
    arguments = sys.argv[1:] if arguments is None else arguments
    if arguments == ["--pasang"]:
        ok, lines = deploy_check()
        print("\n".join(lines))
        return 0 if ok else 1
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        print("HEALTH CONFIG ERROR: TELEGRAM_BOT_TOKEN missing", file=sys.stderr)
        return 2
    now = datetime.now(ZONE)
    found = problems(now, os.environ)
    state = load_state()
    chat = owner_chat()
    if chat == NO_OWNER:
        # A revoked Owner must stop receiving alerts: forget the cached chat.
        save_state({key: value for key, value in state.items() if key != "chat"})
        print("HEALTH CONFIG ERROR: no active Owner", file=sys.stderr)
        return 2
    # Only when the database itself is unreachable, alert the last known Owner.
    chat = chat if chat is not None else state.get("chat")
    if chat is None:
        print("HEALTH CONFIG ERROR: Owner unknown and database unreachable", file=sys.stderr)
        return 2
    try:
        summary = technical(now, found, os.environ)
        summary["advice"] = advice(now, summary)
        write_status(summary)
    except Exception as error:  # the alerts below must still go out
        summary = None
        print(f"HEALTH STATUS ERROR {type(error).__name__}", file=sys.stderr)
    disk = disk_used_percent()
    texts, state = messages(now, found, state, disk, latest_backup())
    state = track_day(state, now, found, disk)
    if summary is not None:
        report, state = weekly(now, state, summary)
        if report:
            texts.append(report)
    for text in texts:
        send(token, chat, text)
    save_state({**state, "chat": chat})
    print(("HEALTH OK" if not found else "HEALTH PROBLEM " + ",".join(sorted(found)))
          + f" sent={len(texts)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
