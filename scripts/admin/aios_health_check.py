#!/usr/bin/env python3
"""AIOS health check: tell the Owner on Telegram when something needs attention.

Run as root every 10 minutes by aios-health.timer, with runtime.env as the
environment. It checks the bot service, PostgreSQL, the Ollama container (when
photo reading is on), the nightly backup and free disk space. It sends a
message when a problem appears, repeats it every REPEAT_HOURS while it lasts,
says when everything is normal again, and sends a short morning report so the
Owner knows the check itself is alive.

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
        names = {"bot": "bot", "database": "database", "ollama": "AI baca foto",
                 "backup": "backup", "disk": "disk"}
        out.append(f"✅ AIOS normal kembali ({stamp} WIB): "
                   + ", ".join(names.get(key, key) for key in gone) + ".")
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


def main():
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
    texts, state = messages(now, found, state, disk_used_percent(), latest_backup())
    for text in texts:
        send(token, chat, text)
    save_state({**state, "chat": chat})
    print(("HEALTH OK" if not found else "HEALTH PROBLEM " + ",".join(sorted(found)))
          + f" sent={len(texts)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
