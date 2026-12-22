"""CTO CT1 (docs/business/cto.md): the technical summary as rows for the web page 🛠️ Teknis.

The health check (scripts/admin/aios_health_check.py) runs as root every 10
minutes and writes STATUS_DIR/teknis.json: counts, dates and names only, no
secrets, no log lines. The bot only reads that file, so it needs no extra
rights. Read only: nothing here changes the server.
"""
from collections import namedtuple
from datetime import datetime, timedelta
import json
import os
from pathlib import Path

PATH = Path(os.environ.get("AIOS_STATUS_DIR", "/opt/aios/data/status")) / "teknis.json"
STALE = timedelta(minutes=30)  # the check runs every 10 minutes
RESTORE_MAX_AGE = timedelta(days=30)
GREEN, YELLOW, RED, GREY = "🟢", "🟡", "🔴", "⚪"
Row = namedtuple("Row", "lamp label text")


def load(path=None):
    """The summary, or None when the file is missing or unreadable."""
    try:
        data = json.loads(Path(PATH if path is None else path).read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeError):
        return None
    return data if isinstance(data, dict) else None


def _time(text):
    try:
        return datetime.fromisoformat(text) if text else None
    except (TypeError, ValueError):
        return None


def _show(moment):
    return moment.strftime("%d-%m-%Y %H:%M")


def _level(value, warn, alarm):
    return GREY if value is None else RED if value >= alarm else YELLOW if value >= warn else GREEN


def rows(data, now):
    """[Row] for the page, in a fixed order; missing parts show ⚪ instead of failing."""
    problems = data.get("problems") or {}
    found = []
    checked = _time(data.get("checked_at"))
    if checked is None or now - checked > STALE:
        found.append(Row(RED, "Pemeriksaan otomatis", "Tidak berjalan sejak "
                         + (_show(checked) if checked else "tidak diketahui") + " WIB; minta panduan."))
    else:
        found.append(Row(GREEN, "Pemeriksaan otomatis", f"Terakhir {_show(checked)} WIB (setiap 10 menit)"))
    started = _time(data.get("started_at"))
    found.append(Row(RED, "Bot", problems["bot"]) if "bot" in problems else
                 Row(GREEN, "Bot", "Berjalan" + (f" sejak {_show(started)} WIB" if started else "")))
    found.append(Row(RED, "Database", problems["database"]) if "database" in problems else
                 Row(GREEN, "Database", "Sehat"))
    photo = data.get("photo_ai")
    found.append(Row(GREY, "AI baca foto", "Tidak dipakai") if photo is None else
                 Row(GREEN, "AI baca foto", "Berjalan") if photo else
                 Row(RED, "AI baca foto", problems.get("ollama", "Tidak berjalan")))
    model = data.get("background_model")
    found.append(Row(GREY, "Hapus latar belakang", "Tidak terbaca") if model is None else
                 Row(GREEN, "Hapus latar belakang", "Model AI ada") if model else
                 Row(YELLOW, "Hapus latar belakang", "Model AI belum ada; pilihan Latar putih tidak bisa dipakai"))
    backup = data.get("backup") or {}
    at = _time(backup.get("at"))
    found.append(Row(RED, "Backup malam", problems["backup"]) if "backup" in problems else
                 Row(GREEN, "Backup malam", f"Terakhir {_show(at)} WIB") if at else
                 Row(YELLOW, "Backup malam", "Belum ada"))
    restore = data.get("restore")
    done = _time((restore or {}).get("at"))
    if done is None:
        found.append(Row(YELLOW, "Uji pemulihan backup", "Belum tercatat; minta kotak uji pemulihan"))
    elif now - done > RESTORE_MAX_AGE:
        found.append(Row(YELLOW, "Uji pemulihan backup", f"Terakhir {_show(done)}, lebih dari 30 hari"))
    elif not restore.get("same"):
        found.append(Row(YELLOW, "Uji pemulihan backup",
                         f"Terakhir {_show(done)}: isi berbeda (wajar bila data bertambah sesudah backup)"))
    else:
        found.append(Row(GREEN, "Uji pemulihan backup", f"Terakhir {_show(done)}: isi sama"))
    disk, memory = data.get("disk"), data.get("memory")
    found.append(Row(_level(disk, 75, 85), "Disk", "Tidak terbaca" if disk is None else f"{disk}% terpakai"))
    found.append(Row(_level(memory, 85, 95), "Memori", "Tidak terbaca" if memory is None else f"{memory}% terpakai"))
    days = data.get("uptime_days")
    up = "Tidak terbaca" if days is None else f"Menyala {days} hari"
    found.append(Row(YELLOW, "Server", up + "; perlu dinyalakan ulang untuk pembaruan") if data.get("reboot")
                 else Row(GREY if days is None else GREEN, "Server", up))
    found_updates = data.get("updates")  # CT4: a report only; the Owner updates with the box in cto.md
    found.append(Row(GREY, "Pembaruan server", "Tidak terbaca") if found_updates is None else
                 Row(GREEN, "Pembaruan server", "Tidak ada pembaruan keamanan"
                     + (f" ({found_updates['all']} pembaruan biasa)" if found_updates.get("all") else ""))
                 if not found_updates.get("security") else
                 Row(YELLOW, "Pembaruan server", f"{found_updates['security']} pembaruan keamanan dari "
                     f"{found_updates['all']} paket; jalankan kotak CT4 (cto.md)"))
    code = data.get("code")
    made = _time((code or {}).get("at"))
    found.append(Row(GREY, "Versi kode", "Tidak terbaca") if not code else
                 Row(GREEN, "Versi kode", str(code.get("commit", "")) + (f" (PR #{code['pr']})" if code.get("pr") else "")
                     + (f", {made:%d-%m-%Y}" if made else "")))
    migrations = data.get("migrations")
    found.append(Row(GREY, "Migrasi database", "Tidak terbaca") if migrations is None else
                 Row(RED, "Migrasi database", "Belum terpasang: " + ", ".join(migrations["missing"]))
                 if migrations.get("missing") else
                 Row(GREEN, "Migrasi database", "Lengkap"
                     + (f" (terakhir {migrations['latest']})" if migrations.get("latest") else "")))
    grants = data.get("grants")
    found.append(Row(GREY, "Hak akses database", "Tidak terbaca") if grants is None else
                 Row(RED, "Hak akses database", "Belum diberikan: " + ", ".join(grants)) if grants else
                 Row(GREEN, "Hak akses database", "Lengkap"))
    errors = data.get("errors")
    found.append(Row(GREY, "Kesalahan bot 24 jam", "Tidak terbaca") if errors is None else
                 Row(GREEN, "Kesalahan bot 24 jam", "Tidak ada") if not errors.get("count") else
                 Row(YELLOW, "Kesalahan bot 24 jam", f"{errors['count']} kali ("
                     + ", ".join(f"{name} {n}" for name, n in errors.get("kinds", [])) + ")"))
    features = data.get("features")
    found.append(Row(GREY, "Fitur", "Tidak terbaca") if features is None else
                 Row(GREEN, "Fitur", f"{len(features.get('on', []))} aktif"
                     + ("; nonaktif: " + ", ".join(features["off"]) if features.get("off") else "")))
    return found


def advice(data):
    """The health check's plain advice for the Owner (strings only)."""
    tips = data.get("advice")
    return [str(tip) for tip in tips] if isinstance(tips, list) else []


def attention(found):
    """How many rows are red: shown on the Ringkasan."""
    return sum(1 for row in found if row.lamp == RED)
