"""Aplikasi web AIOS (rencana W1a dan W1b, docs/business/web.md): menu samping, tabel, isian.

Standard library only, inside the bot's own process and event loop, so the web uses the same
handlers, database connections and checks as the chat. Every menu of the chat's 📋 Menu is a
page with its own 📋 Lihat, ➕ Tambah, ✏️ Ubah, 🗑️ Hapus; the main lists are tables, and
Produksi / Beli jadi have a table form. Whatever the page sends or presses goes through the
bot's own handlers, so the rules and the answers are exactly the chat's.

It listens on a private address only; Traefik on the server adds HTTPS and forwards
aios.<domain> here. Pages are rendered on the server: no JavaScript, nothing from other sites.
"""
import asyncio
import hashlib
import html
import json
import re
import time
from datetime import date, datetime
from email import policy
from email.parser import BytesParser
from http.cookies import SimpleCookie
from urllib.parse import parse_qs, quote, urlsplit
from zoneinfo import ZoneInfo

from core.adapters.telegram.menu import ACTIONS, OBJECTS, SECTIONS, shown_actions
from core.adapters.web import charts, forms
from core.adapters.web.bridge import Page, WebFile, pressed, typed, uploaded
from core.app import (business_voice, chief_of_staff, decision_engine, document_text, video_reader, owner_directives,
                      tech_status)
from core.app.web_data import JOININGS, MATERIAL_ROWS, METHODS, TEMPOS
from core.app.web_login import ROLE_LABELS
from core.app.xlsx import workbook

COOKIE = "aios_sesi"
MAX_HEADER = 16 * 1024
MAX_BODY = 256 * 1024
MAX_TEXT = 4000
READ_SECONDS = 15
UPLOAD_MAX = 20 * 1024 * 1024
VIDEO_MAX = 150 * 1024 * 1024  # I6: a video file (its sound is heard on this server)
PHOTO_MAX = 20 * 1024 * 1024  # AS5: the general catalog photo
UPLOAD_SECONDS = 15 * 60  # a large video from a phone needs time to arrive
VIDEO_NAMES = re.compile(r".+\.(?:mp4|mov|m4v|3gp|mkv|webm|avi)", re.IGNORECASE)
SESSION_SECONDS = 12 * 3600
PAGE_PATH = re.compile(r"/m/([a-z_]{1,20})(?:/([a-z]{1,10}))?")  # aksi, kirim, tekan, isi, ubah, catat, ...
FILE_PATH = re.compile(r"/berkas/([a-z_]{1,20})/([0-9]{1,9})")
CHAT = "chat"
RECORD_KEYS = ("produksi", "beli_jadi")
FORM_KEYS = ("pesanan", "bayar", "uang", "pelanggan", "produk", "utang", "dompet", "konten", "gambar",
             "kampanye")  # Rencana W3: isian berkolom.
MONEY_LABELS = {"keluar": "Uang keluar", "masuk": "Uang masuk", "pindah": "Pindah dompet"}
UNIT_CHOICES = ("pcs", "kodi", "ikat", "lembar", "box")
# Kinds of upload the readers take, by their first bytes (the browser's own type is not trusted).
UPLOAD_KINDS = ((b"\xff\xd8\xff", "image/jpeg", ".jpg"), (b"\x89PNG\r\n\x1a\n", "image/png", ".png"),
                (b"%PDF-", "application/pdf", ".pdf"))
# I3: sound, for Perintah suara (🎤 Rekam suara records .webm on Android/PC and .m4a on iPhone).
SOUND_KINDS = ((b"OggS", "audio/ogg", ".ogg"), (b"\x1a\x45\xdf\xa3", "audio/webm", ".webm"),
               (b"ID3", "audio/mpeg", ".mp3"), (b"\xff\xfb", "audio/mpeg", ".mp3"), (b"\xff\xf3", "audio/mpeg", ".mp3"))
VIDEO_OFF = video_reader.OFF
VOICE_OFF = "🎤 Perintah suara belum dinyalakan di server. Untuk sekarang ketik perintahnya."
CAPTIONS = ("catat barang masuk", "catat po", "baca nota", "jual langsung", "bukti transfer", "pemasukan",
            "pengeluaran", "impor bank", "baca produk", "simpan pengetahuan")
PAGE_CAPTIONS = {"barang_masuk": "catat barang masuk", "po": "catat po", "pesanan": "baca nota",
                 "bayar": "bukti transfer", "uang": "impor bank", "produk": "baca produk",
                 "foto_produk": "baca produk", "gambar": "gambar ", "pengetahuan": "simpan pengetahuan"}
BAD_UPLOAD = ("Berkas tidak bisa dibaca: kirim foto JPG atau PNG, PDF, Word (.docx), Excel (.xlsx), CSV, teks "
              "(.txt), atau suara, paling besar 20 MB; video .mp4, .mov, .webm, atau .mkv paling besar 150 MB.")
UNREAD_UPLOAD = ("Berkas diterima tetapi tidak ada yang membacanya. Isi keterangan, mis. catat barang masuk, "
                 "baca nota, bukti transfer, impor bank, atau baca produk.")
# Rencana Q1e: a file nobody read is kept a while and the page asks what it is, so it need not be sent again.
CHOOSE_UPLOAD = "📎 Berkas {name} belum terbaca. Berkas ini apa? Pilih di bawah, tidak perlu kirim ulang."
HELD_SECONDS = 30 * 60
HOLD_PREFIX = "web-jenis:"
PDF_CHOICES = (("🏦 Impor e-Statement bank", "impor bank"), ("🚚 Surat jalan (barang masuk)", "catat barang masuk"),
               ("🧾 Nota penjualan", "baca nota"), ("📝 PO", "catat po"), ("🏷️ Daftar produk", "baca produk"),
               ("📚 Simpan ke Pengetahuan", "simpan pengetahuan"))
# I4: Word, Excel, CSV and text files (recognised by their content; see core.app.document_text).
DOCUMENT_CHOICES = (("📚 Simpan ke Pengetahuan", "simpan pengetahuan"),)
# DK3: an Excel or CSV table may also be a product list, a PO or a bank mutation (read by code, never an AI).
SHEET_CHOICES = (("🏷️ Daftar produk", "baca produk"), ("📝 PO", "catat po"), ("🏦 Mutasi bank", "impor bank"),
                 ("📚 Simpan ke Pengetahuan", "simpan pengetahuan"))
DOCUMENT_TYPES = {"word": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", ".docx"),
                  "excel": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".xlsx"),
                  "csv": ("text/csv", ".csv"), "teks": ("text/plain", ".txt")}
PICTURE_CHOICES = (("🚚 Surat jalan (barang masuk)", "catat barang masuk"), ("🧾 Nota penjualan", "baca nota"),
                   ("📝 PO", "catat po"), ("💸 Bukti transfer", "bukti transfer"), ("🏷️ Daftar produk", "baca produk"))
HELD_GONE = "Berkas itu sudah tidak disimpan. Kirim lagi, dengan keterangan bila perlu."
# Karyawan see the stock pages only (the handlers check every action again).
# Rencana K6 utang dan pinjaman, K5b saran bulanan, I4 pengetahuan: Owner only.
OWNER_KEYS = frozenset({"utang", "saran", "pengetahuan"})
KARYAWAN_KEYS = frozenset({"bahan", "barang", "produksi", "beli_jadi", "batas", "pemakaian", CHAT})
ACCOUNT = "/akun"
PEOPLE = "/pengguna"
AGENT_LABELS = {"semua": "semua agent", "penasihat": "Penasihat usaha", "cara": "jawaban cara"}
DIRECTIVES = "/arahan"  # Ingatan M4: the Owner's standing rules every agent reads (Owner only).
MAP = "/peta"  # Chief of Staff (CS1): the map of AIOS parts and the percent done (Owner only).
RULES = "/aturan"  # Decision Engine (O10): what AIOS may do on an AI's suggestion, and today's counts (Owner only).
TECH = "/teknis"  # CTO (CT1): is the server healthy, from the health check's summary (Owner only, read only).
ZONE = ZoneInfo("Asia/Jakarta")
STATUS_HEADINGS = (("berjalan", "🔨 Sedang dikerjakan"), ("berikutnya", "➡️ Berikutnya"),
                   ("menunggu", "⏳ Menunggu keputusan Owner"), ("ditunda", "💤 Ditunda sampai AIOS sekitar 90%"),
                   ("belum", "📝 Belum dimulai"), ("selesai", "✅ Selesai"),
                   ("nanti", "🕓 Nanti: bila dibutuhkan atau setelah v1 100% (tidak dihitung)"))
CHARTS = "/grafik"  # Rencana W7: laporan bergrafik.
INSIGHT = "/analisa"  # Rencana L1: Analisa usaha, patterns computed by code from saved data (Owner only).
BALANCE = "/neraca"  # Rencana K2: harta, utang, modal hari ini (Owner only).
CATALOG = "/katalog"  # Katalog AS5 (Owner and Admin): website cards with a PDF, and social media pictures.
HISTORY = "/riwayat"  # Owner 2026-12-19: catatan 30 hari terakhir.
MENU = "/menu"  # Rencana W9: the whole menu on one page, for phones.
SAVED = "✅ Nama pengguna dan kata sandi tersimpan."
UNKNOWN = "Perintah tidak dikenal. Pakai tombol di atas, atau ketik perintah seperti di chat Telegram."
FAILURE = "Maaf, terjadi gangguan. Coba lagi sebentar lagi."
TITLE = "AIOS"
RELOAD_SECONDS = 5
WAITING = "⏳ Bot sedang bekerja. Halaman ini dimuat ulang sendiri setiap 5 detik sampai hasilnya muncul."

STYLE = """
img.gambar{display:block;max-width:100%;max-height:420px;margin:.5em 0;border:1px solid #ccd}
*{box-sizing:border-box}body{margin:0;font:15px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;
background:#f3f5f8;color:#1c2430}a{color:#1f4f8a;text-decoration:none}a:hover{text-decoration:underline}
.app{display:flex;min-height:100vh}.side{width:250px;flex:none;background:#172a45;color:#d9e2ef;padding:14px 10px;
position:sticky;top:0;height:100vh;overflow-y:auto}.side a{color:#d9e2ef;display:block;padding:6px 10px;
border-radius:8px}.side a:hover,.side a.on{background:#25406a;color:#fff;text-decoration:none}
.brand{font-size:20px;font-weight:700;color:#fff;padding:4px 10px 10px}.grp{margin-top:10px;font-size:12px;
text-transform:uppercase;letter-spacing:.05em;color:#8fa3c0;padding:4px 10px}.side form{margin:14px 10px 0}
.side button{background:#25406a;color:#fff}.isi{flex:1;min-width:0;padding:18px 22px 40px;max-width:1150px}
.mob{display:none}h1{font-size:22px;margin:0 0 12px}h2{font-size:17px;margin:22px 0 8px}
.aksi{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px}.aksi form{margin:0}.atas{margin-top:12px}
button{font:inherit;border:0;border-radius:8px;padding:8px 13px;cursor:pointer;background:#e4e9f0;color:#1c2430}
button:hover{background:#d3dbe6}button.utama{background:#1f4f8a;color:#fff}button.utama:hover{background:#18406f}
.kerja{background:#fff;border-radius:12px;padding:12px 12px 12px 34px;box-shadow:0 1px 2px rgba(0,0,0,.08);margin:0 0 16px}
.kerja li{margin:6px 0}.kerja a{color:#1c2430}
.kartu{display:grid;grid-template-columns:repeat(auto-fill,minmax(190px,1fr));gap:12px}
.katalog{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:12px;align-items:start}
.kartu-produk{margin:0;background:#fff;border:1px solid #dde;border-radius:8px;padding:8px;text-align:center}
.kartu-produk img{width:100%;height:auto;display:block;border-radius:4px}
.kartu-produk figcaption{font-size:.9em;margin-top:6px}
.analisa{display:grid;grid-template-columns:repeat(auto-fill,minmax(420px,1fr));gap:12px;align-items:start;grid-auto-flow:dense}
.analisa .bagian{background:#fff;border-radius:12px;padding:10px 12px;box-shadow:0 1px 2px rgba(0,0,0,.08);min-width:0}
.analisa h3{margin:2px 0 8px;font-size:15px}.analisa .bagian>.cat{margin:4px 0}
.analisa .kotak{max-height:300px;overflow:auto}
.tab{display:flex;gap:8px;flex-wrap:wrap;margin:0 0 14px}.tab a{background:#fff;border-radius:999px;padding:8px 14px;box-shadow:0 1px 2px rgba(0,0,0,.08);color:#1c2430}.tab a.on{background:#172a45;color:#fff}
.analisa .lebar{grid-column:1/-1}.analisa .lebar td,.analisa .lebar th{white-space:nowrap}
.kartu a{background:#fff;border-radius:12px;padding:14px;box-shadow:0 1px 2px rgba(0,0,0,.08);color:#1c2430}
.kartu b{display:block;font-size:22px;margin-top:4px}.kartu .cat{display:block}.kotak{background:#fff;border-radius:12px;padding:12px;
box-shadow:0 1px 2px rgba(0,0,0,.08);overflow-x:auto}table{border-collapse:collapse;width:100%}
th,td{text-align:left;padding:7px 9px;border-bottom:1px solid #e7ebf0;white-space:nowrap}th{font-size:13px;
color:#5b677a;background:#f7f9fb;position:sticky;top:0}td.n,th.n{text-align:right}tr:hover td{background:#f7faff}
.cari{display:flex;gap:8px;margin-bottom:10px}.cari input{flex:1;max-width:340px}input,select,textarea{font:inherit;
padding:7px 9px;border:1px solid #c6cfdb;border-radius:8px;background:#fff}td input{width:90px}td select{width:90px}
.m{background:#fff;border-radius:10px;padding:9px 12px;margin:8px 0;white-space:pre-wrap;word-wrap:break-word;
box-shadow:0 1px 2px rgba(0,0,0,.07)}.aku{background:#dfeaff;margin-left:12%}.row{display:flex;gap:6px;
margin-top:6px;flex-wrap:wrap}.row form{margin:0}.kirim{display:flex;gap:8px;margin-top:10px}.unggah{display:flex;gap:8px;margin-top:10px;flex-wrap:wrap;align-items:center}.kirim textarea{flex:1;
min-height:90px}.cat{color:#5b677a;font-size:13px;margin:6px 0}.kecil{font-size:13px;padding:5px 9px}.dikte{font-size:15px;padding:4px 8px;margin:4px 0 0 4px}
.tengah form{text-align:left}.tengah label,.isian label{display:block;margin:10px 0 4px;font-size:13px;color:#5b677a}
.tengah input,.isian input{width:100%}.isian{max-width:420px;background:#fff;border-radius:12px;padding:16px;
box-shadow:0 1px 2px rgba(0,0,0,.08)}.isian button{margin-top:14px}.salah{background:#fdecec;color:#8a1f1f;
border-radius:8px;padding:8px 12px;margin:10px 0}.baik{background:#e6f4ea;color:#1d5e2c;border-radius:8px;
padding:8px 12px;margin:10px 0}.sandi{font:20px/1.4 ui-monospace,monospace;letter-spacing:.05em}
.siapa{padding:0 10px 8px;font-size:13px;color:#8fa3c0}td form{display:flex;gap:6px;margin:0}td form input{width:150px}
.kolom{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:4px 14px;max-width:900px;
background:#fff;border-radius:12px;padding:12px 16px;box-shadow:0 1px 2px rgba(0,0,0,.08);margin-bottom:12px}
.gr{margin-bottom:16px}.gr h2{margin:2px 0 6px}.grafik{width:100%;height:auto;display:block;margin-top:6px}
.grafik text{font-size:12px;fill:#3d4a5c}.grafik .sumbu{fill:#7a869a;font-size:11px}.garis{stroke:#e7ebf0}
.batas{stroke:#8a1f1f;stroke-width:1.5;stroke-dasharray:4 3}.s0{fill:#1f4f8a}.s1{fill:#5fa8d3}
.merah{fill:#d64545}.kuning{fill:#e3a32b}.hijau{fill:#3c9a5f}.legenda{display:flex;gap:16px;font-size:13px;
color:#5b677a}.legenda span{display:flex;align-items:center;gap:6px}.titik{width:11px;height:11px}
.angka{margin-top:8px}.angka summary{cursor:pointer;color:#1f4f8a;font-size:13px}.angka table{margin-top:6px}
a.tombol{display:inline-block;border-radius:8px;padding:8px 13px;background:#e6f4ea;color:#1d5e2c}
a.tombol:hover{background:#d2ecd9;text-decoration:none}
.lebar td input{width:100%;min-width:110px}.lebar td:first-child input{min-width:220px}
.kolom label{display:block;margin:6px 0 4px;font-size:13px;color:#5b677a}.kolom input,.kolom select{width:100%}
.tengah{max-width:420px;margin:12vh auto;background:#fff;border-radius:14px;padding:24px;text-align:center;
box-shadow:0 1px 3px rgba(0,0,0,.1)}.tengah button{background:#1f4f8a;color:#fff;margin-top:12px}
.hp{display:none}.bawah{display:none;position:fixed;left:0;right:0;bottom:0;background:#172a45;z-index:5;
justify-content:space-around;padding:4px 2px calc(4px + env(safe-area-inset-bottom))}.bawah a{color:#d9e2ef;
font-size:12px;text-align:center;padding:4px 6px;border-radius:8px;flex:1;line-height:1.25}.bawah a b{display:block;
font-size:20px;font-weight:400}.bawah a.on{background:#25406a;color:#fff;text-decoration:none}.menu-hp .kartu a{display:block}
@media (max-width:860px){.analisa{grid-template-columns:minmax(0,1fr)}.app{display:block}.side{display:none}.mob{display:block;background:#172a45;color:#fff;
padding:10px 14px}.mob summary{cursor:pointer;font-weight:700}.mob a{color:#d9e2ef;display:block;padding:5px 0}
.isi{padding:14px 12px 90px}.kartu{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}.kartu a{padding:10px 12px}
.kartu b{font-size:18px;overflow-wrap:anywhere}.cari{flex-wrap:wrap;align-items:center}.cari input{flex:1 1 100%;
max-width:none}input,select,textarea,button{font-size:16px}button,a.tombol{min-height:42px}.aksi button{padding:9px 12px}
.kotak{padding:6px}th,td{padding:8px 7px}.kotak td:first-child,.kotak th:first-child{position:sticky;left:0;
background:#fff;z-index:1;box-shadow:1px 0 0 #e7ebf0}.kotak th:first-child{background:#f7f9fb}.hp{display:block}
.aku{margin-left:6%}.kolom{grid-template-columns:1fr;padding:10px 12px}.lebar td input{min-width:80px}
.lebar td:first-child input{min-width:150px}.kirim{flex-direction:column}.kirim textarea{min-height:110px}
.bawah{display:flex}h1{font-size:20px}.tengah{margin:6vh 12px}}
"""
SECURITY_HEADERS = (
    ("Content-Security-Policy", "default-src 'none'; style-src 'self'; script-src 'self'; connect-src 'self'; "
                                "form-action 'self'; img-src 'self'; "
                                "frame-ancestors 'none'; base-uri 'none'"),
    ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "no-referrer"),
    ("X-Frame-Options", "DENY"),
    ("Cache-Control", "no-store"),
    ("Strict-Transport-Security", "max-age=31536000"),
)


class Response:
    def __init__(self, status, body=b"", content_type="text/html; charset=utf-8", headers=()):
        self.status, self.body, self.content_type, self.headers = status, body, content_type, list(headers)


def _e(value):
    return html.escape(str(value), quote=True)


def _swipe(table):
    """On a phone, a note that a wide table slides sideways (hidden on a computer)."""
    return ('<p class="cat hp">↔ Geser tabel ke samping untuk melihat semua kolom.</p>'
            if len(table.columns) > 3 else "")


def _matching(table, search):
    """Indexes of the table's rows that have every word searched for."""
    words = search.casefold().split()
    return [index for index, row in enumerate(table.rows)
            if all(word in " ".join(map(str, row)).casefold() for word in words)]


def _excel_file(name, sheets):
    """An .xlsx download: sheets [(title, header, rows)]; columns as wide as their text (10 to 45)."""
    parts = []
    for title, header, rows in sheets or [("Kosong", ("Tidak ada data",), [])]:
        widths = [min(max([len(str(column)) + 2] + [len(str(row[index])) + 2 for row in rows
                                                    if index < len(row) and row[index] is not None] + [10]), 45)
                  for index, column in enumerate(header)]
        parts.append((title[:31], header, rows, widths))
    filename = f"{name}-{date.today().strftime('%Y-%m-%d')}.xlsx"
    return Response(200, workbook(parts), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    (("Content-Disposition", f"attachment; filename*=UTF-8''{quote(filename)}"),))


def _document(title, body, refresh=None):
    reload = f'<meta http-equiv="refresh" content="{int(refresh)}">' if refresh else ""
    return (f'<!doctype html><html lang="id"><head><meta charset="utf-8">{reload}'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta name="robots" content="noindex"><title>{_e(title)} · AIOS</title>'
            f'<link rel="stylesheet" href="/gaya.css"></head><body>{body}</body></html>').encode()


def _hidden(name, value):
    return f'<input type="hidden" name="{name}" value="{_e(value)}">'


def _multipart(content_type, body):
    """({field: [text]}, {field: (filename, bytes)}) of a multipart/form-data body. The parts are found by their
    boundary (one pass, one copy per part), so a large video (I6) is not read line by line; each part's own
    headers are read as before."""
    found = re.search(r'boundary="?([^";]+)"?', content_type or "", re.IGNORECASE)
    form, files = {}, {}
    if found is None:
        return form, files
    delimiter = b"--" + found.group(1).strip().encode("latin-1")
    position = body.find(delimiter)
    while position >= 0:
        start = position + len(delimiter)
        if body[start:start + 2] == b"--":
            break
        end = body.find(b"\r\n" + delimiter, start)
        if end < 0:
            break
        position = end + 2
        head_end = body.find(b"\r\n\r\n", start, end)
        if head_end < 0:
            continue
        head = BytesParser(policy=policy.HTTP).parsebytes(body[start:head_end].lstrip(b"\r\n") + b"\r\n\r\n")
        name = head.get_param("name", header="content-disposition")
        if not name:
            continue
        data = body[head_end + 4:end]
        filename = head.get_param("filename", header="content-disposition")
        if filename is not None:
            files.setdefault(name, (str(filename), data))
        else:
            form.setdefault(name, []).append(data.decode("utf-8", "replace"))
    return form, files
    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue
        data = part.get_payload(decode=True) or b""
        if part.get_filename() is not None:
            files.setdefault(name, (part.get_filename(), data))
        else:
            form.setdefault(name, []).append(data.decode("utf-8", "replace"))
    return form, files


def video_kind(name, data):
    """(mime, suffix) of a video file by its name and first bytes, or None (I6). A 🎤 recording (suara.*) and an
    .m4a sound stay sound."""
    name = name or ""
    if not VIDEO_NAMES.fullmatch(name) or name.lower().startswith("suara."):
        return None
    if data[4:8] == b"ftyp" and data[8:12] not in (b"M4A ", b"M4B "):
        return ("video/quicktime", ".mov") if data[8:10] == b"qt" else ("video/mp4", ".mp4")
    if data.startswith(b"\x1a\x45\xdf\xa3"):
        return ("video/webm", ".webm")
    if data[:4] == b"RIFF" and data[8:12] == b"AVI ":
        return ("video/x-msvideo", ".avi")
    return None


def sound_kind(data):
    """(mime, suffix) of a sound file by its first bytes, or None (I3)."""
    found = next(((mime, suffix) for magic, mime, suffix in SOUND_KINDS if data.startswith(magic)), None)
    if found is None and data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        found = ("audio/wav", ".wav")
    if found is None and data[4:8] == b"ftyp":
        found = ("audio/mp4", ".m4a")  # iPhone recordings and voice memos (an .mp4 video gives its sound)
    return found


RECORD_PART = ('<div id="rekam" class="rekam" hidden><button type="button">🎤 Rekam suara</button>'
               '<p class="cat">Tekan, ucapkan satu perintah (mis. "stok" atau "catat pengeluaran 50 ribu bensin"), '
               'lalu tekan lagi untuk kirim. Didengar di server sendiri, jawabannya tetap tulisan.</p></div>'
               '<script src="/rekam.js" defer></script>')
# I3: the page's only script; it records with the browser's microphone and sends it as an upload.
RECORDER = """(function(){
var box=document.getElementById('rekam'),form=document.querySelector('form.unggah');
if(!box||!form||!window.MediaRecorder||!navigator.mediaDevices||!window.fetch)return;
var button=box.querySelector('button'),note=box.querySelector('.cat'),rec=null,parts=[],timer=null,started=0;
box.hidden=false;
function say(t){note.textContent=t;}
function send(blob){
var type=blob.type||'',ext=type.indexOf('mp4')>=0?'m4a':type.indexOf('ogg')>=0?'ogg':'webm',data=new FormData();
data.append('c',form.querySelector('input[name=c]').value);data.append('berkas',blob,'suara.'+ext);
data.append('keterangan','');say('⏳ Mengirim dan mendengarkan… tunggu sebentar.');button.disabled=true;
fetch(form.action,{method:'POST',body:data,credentials:'same-origin'}).then(function(){
location.replace(location.pathname+'?s='+Date.now()+'#hasil');}).catch(function(){
say('Gagal mengirim. Coba lagi.');button.disabled=false;});}
button.addEventListener('click',function(){
if(rec){rec.stop();return;}
navigator.mediaDevices.getUserMedia({audio:true}).then(function(stream){
parts=[];var r=new MediaRecorder(stream);rec=r;
r.ondataavailable=function(e){if(e.data&&e.data.size)parts.push(e.data);};
r.onstop=function(){stream.getTracks().forEach(function(t){t.stop();});clearInterval(timer);rec=null;
button.textContent='🎤 Rekam suara';var blob=new Blob(parts,{type:r.mimeType||''});
if(blob.size)send(blob);else say('Tidak ada suara terekam. Coba lagi.');};
r.start();started=Date.now();button.textContent='⏹️ Berhenti dan kirim';say('🔴 Merekam…');
timer=setInterval(function(){var n=Math.round((Date.now()-started)/1000);
say('🔴 Merekam… '+n+' detik (paling lama 2 menit)');if(n>=115&&rec)rec.stop();},500);
}).catch(function(){say('Mikrofon belum diizinkan. Izinkan mikrofon untuk situs ini di pengaturan browser, lalu coba lagi.');});
});
})();
"""


DICTATE = "/dikte"
DICTATE_PART = '<script src="/dikte.js" defer></script>'
# I3-b: a 🎤 beside each written field of a form; the words heard fill the field, nothing is sent with them.
DICTATOR = """(function(){
if(!window.MediaRecorder||!navigator.mediaDevices||!window.fetch||!window.FormData)return;
var picked='form[action$="/catat"],form[action$="/ubah"],form[action$="/gaya"],form[data-dikte]';
var fields=document.querySelectorAll(picked.split(',').map(function(f){
return f+' input:not([type]),'+f+' input[type=text],'+f+' textarea';}).join(','));
Array.prototype.forEach.call(fields,function(field){
var mode=field.getAttribute('inputmode');
if(mode==='numeric'||mode==='decimal'||field.readOnly||field.hasAttribute('data-angka'))return;
var form=field.form,token=form&&form.querySelector('input[name=c]');if(!token)return;
var button=document.createElement('button'),note=document.createElement('span'),rec=null,timer=null;
button.type='button';button.className='dikte';button.textContent='🎤';button.title='Isi dengan suara';
note.className='cat';field.parentNode.insertBefore(button,field.nextSibling);
button.parentNode.insertBefore(note,button.nextSibling);
function say(t){note.textContent=t?' '+t:'';}
function put(text){var room=field.maxLength>0?field.maxLength:100000;
var joined=(field.value&&field.value.trim()?field.value.trim()+' ':'')+text;field.value=joined.slice(0,room);
field.dispatchEvent(new Event('input',{bubbles:true}));field.focus();}
function send(blob){var type=blob.type||'',ext=type.indexOf('mp4')>=0?'m4a':type.indexOf('ogg')>=0?'ogg':'webm';
var data=new FormData();data.append('c',token.value);data.append('berkas',blob,'suara.'+ext);
say('⏳ mendengarkan…');button.disabled=true;
fetch('/dikte',{method:'POST',body:data,credentials:'same-origin'}).then(function(r){return r.json();})
.then(function(j){button.disabled=false;if(j.teks){put(j.teks);say('');}else say(j.pesan||'Gagal. Coba lagi.');})
.catch(function(){button.disabled=false;say('Gagal mengirim. Coba lagi.');});}
button.addEventListener('click',function(){
if(rec){rec.stop();return;}
navigator.mediaDevices.getUserMedia({audio:true}).then(function(stream){
var parts=[],r=new MediaRecorder(stream),started=Date.now();rec=r;
r.ondataavailable=function(e){if(e.data&&e.data.size)parts.push(e.data);};
r.onstop=function(){stream.getTracks().forEach(function(t){t.stop();});clearInterval(timer);rec=null;
button.textContent='🎤';var blob=new Blob(parts,{type:r.mimeType||''});
if(blob.size)send(blob);else say('Tidak ada suara terekam.');};
r.start();button.textContent='⏹️';say('🔴 bicara, lalu tekan ⏹️');
timer=setInterval(function(){if(Date.now()-started>=60000&&rec)rec.stop();},500);
}).catch(function(){say('Mikrofon belum diizinkan di browser.');});});
});
})();
"""


# I3-b: in a ✏️ Ubah form (any form the bot wrote) only fields named for words get a 🎤; the rest (amounts under a
# product's name, prices, sizes) are typed, so a misheard number never lands in them.
SPOKEN_WORDS = ("nama", "catatan", "keterangan", "alamat", "tulisan", "pelanggan", "supplier", "pemasok",
                "judul", "pesan", "alasan", "kota")  # not "produk"/"bahan": Update stok names fields after them


def _spoken_field(name):
    """True when a form field's name says it holds words (I3-b)."""
    return any(word in SPOKEN_WORDS for word in re.findall(r"[a-z]+", str(name).casefold()))


def _choices(mime):
    """What a kept file may be, by its kind: a PDF, an Excel/CSV table, a Word/text file, or a picture."""
    if mime == "application/pdf":
        return PDF_CHOICES
    if mime in (DOCUMENT_TYPES["excel"][0], DOCUMENT_TYPES["csv"][0]):
        return SHEET_CHOICES
    return PICTURE_CHOICES if mime.startswith("image/") else DOCUMENT_CHOICES


def _looks_like_form(text):
    """A bot message meant to be filled in and sent back (e.g. `Produksi:` and one `<nama>:` per line)."""
    lines = [line.rstrip() for line in (text or "").splitlines() if line.strip()]
    return len(lines) >= 2 and lines[0].endswith(":") and sum(line.endswith(":") or ": " in line
                                                              for line in lines[1:]) >= 1


class WebServer:
    """`answer_text(update, bot)` and `answer_press(update, bot)` are main's chains; True when answered.
    `data` (core.app.web_data.WebData) fills the tables; without it the pages show the chat's answers."""

    def __init__(self, login, answer_text, answer_press, real_bot=None, data=None, members=None, voice=False,
                 dictate=None):
        self.login, self.answer_text, self.answer_press = login, answer_text, answer_press
        self.real_bot, self.data, self.members = real_bot, data, members
        self.voice = voice  # I3: show 🎤 Rekam suara (Perintah suara is on).
        self.dictate = dictate  # I3-b: (user_id, sound) -> (text, None) | (None, answer); 🎤 beside form fields
        self._server = None

    async def start(self, host, port):
        self._server = await asyncio.start_server(self._connection, host, port)
        return self._server

    async def close(self):
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()

    # ---- HTTP ----
    async def _connection(self, reader, writer):
        try:
            try:
                request = await self._read(reader)
            except (asyncio.TimeoutError, ValueError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
                request = None
            if request is None:
                response = Response(400, b"Bad request", "text/plain; charset=utf-8")
            else:
                try:
                    response = await self.respond(*request)
                except Exception:
                    response = Response(500, _document(TITLE, f'<div class="tengah">{FAILURE}</div>'))
            writer.write(self._encode(response))
            await writer.drain()
        except (ConnectionError, asyncio.CancelledError):
            pass
        finally:
            writer.close()

    @staticmethod
    async def _read(reader):
        head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), READ_SECONDS)
        if len(head) > MAX_HEADER:
            raise ValueError("header")
        lines = head.decode("latin-1").split("\r\n")
        parts = lines[0].split(" ")
        if len(parts) != 3:
            raise ValueError("request line")
        headers = {}
        for line in lines[1:]:
            if ":" in line:
                name, value = line.split(":", 1)
                headers[name.strip().lower()] = value.strip()
        upload = urlsplit(parts[1]).path.endswith("/unggah") or urlsplit(parts[1]).path == DICTATE
        length = headers.get("content-length", "0")
        if not length.isdigit() or int(length) > (VIDEO_MAX + 64 * 1024 if upload else MAX_BODY):
            raise ValueError("body")
        body = (await asyncio.wait_for(reader.readexactly(int(length)), UPLOAD_SECONDS if upload else READ_SECONDS)
                if int(length) else b"")
        return parts[0], parts[1], headers, body

    @staticmethod
    def _encode(response):
        reasons = {200: "OK", 303: "See Other", 400: "Bad Request", 403: "Forbidden", 404: "Not Found",
                   405: "Method Not Allowed", 500: "Internal Server Error"}
        lines = [f"HTTP/1.1 {response.status} {reasons.get(response.status, 'OK')}",
                 f"Content-Type: {response.content_type}", f"Content-Length: {len(response.body)}",
                 "Connection: close"]
        lines += [f"{name}: {value}" for name, value in SECURITY_HEADERS + tuple(response.headers)]
        return ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1") + response.body

    # ---- Routes ----
    async def respond(self, method, target, headers, body):
        url = urlsplit(target)
        path, query = url.path, parse_qs(url.query)
        files = {}
        if method == "POST" and headers.get("content-type", "").startswith("multipart/form-data"):
            form, files = _multipart(headers["content-type"], body)
        else:
            form = parse_qs(body.decode("utf-8", "replace"), keep_blank_values=True) if method == "POST" else {}
        value = lambda source, name: (source.get(name) or [""])[0]
        if path == "/gaya.css" and method == "GET":
            return Response(200, STYLE.encode(), "text/css; charset=utf-8")
        if path == "/rekam.js" and method == "GET":
            return Response(200, RECORDER.encode(), "text/javascript; charset=utf-8")
        if path == "/dikte.js" and method == "GET":
            return Response(200, DICTATOR.encode(), "text/javascript; charset=utf-8")
        if path == "/masuk":
            if method == "GET":
                token = value(query, "t")
                return self._sign_in_page(token) if token else self._redirect("/")
            if method == "POST":
                if value(form, "t"):
                    return await self._sign_in(value(form, "t"))
                return await self._password_sign_in(value(form, "u"), value(form, "p"))
            return Response(405)
        session = await asyncio.to_thread(self.login.session, self._cookie(headers))
        if session is None:
            if method == "GET" and path == "/":
                return self._signed_out()
            return self._redirect("/")
        if session.must_change and path not in (ACCOUNT, "/keluar", "/gaya.css"):
            return self._redirect(ACCOUNT)
        if method == "GET":
            if path == ACCOUNT:
                return Response(200, await self._account_page(session))
            if path == PEOPLE:
                return (Response(200, await self._people_page(session)) if session.role == "owner"
                        else self._missing())
            if path == DIRECTIVES:
                return (Response(200, await self._directives_page(session)) if session.role == "owner"
                        else self._missing())
            if path == MAP:
                return Response(200, self._map_page(session)) if session.role == "owner" else self._missing()
            if path == RULES:
                return Response(200, self._rules_page(session)) if session.role == "owner" else self._missing()
            if path == TECH:
                return Response(200, self._tech_page(session)) if session.role == "owner" else self._missing()
            if path == "/":
                return Response(200, await self._home(session))
            if path == CHARTS:
                return Response(200, await self._charts_page(session))
            if path == MENU:
                return Response(200, self._menu_page(session))
            if path == CHARTS + "/excel":
                return await self._charts_excel(session)
            if path in (INSIGHT, INSIGHT + "/excel"):
                if self.data is None or session.role != "owner":
                    return self._missing()
                if path == INSIGHT:
                    return Response(200, await self._insight_page(session, (query.get("l") or ["a"])[0]))
                return await self._insight_excel()
            if path in (CATALOG, CATALOG + "/pdf", CATALOG + "/kartu", CATALOG + "/sosmed"):
                if self.data is None or session.role not in ("owner", "admin"):
                    return self._missing()
                if path == CATALOG:
                    return Response(200, await self._catalog_page(session, (query.get("l") or ["web"])[0]))
                if path == CATALOG + "/pdf":
                    return await self._catalog_pdf()
                if path == CATALOG + "/sosmed":
                    kind = "tegak" if (query.get("u") or [""])[0] == "tegak" else "persegi"
                    return await self._catalog_card((query.get("p") or [""])[0], "unduh" in query, kind)
                return await self._catalog_card((query.get("p") or [""])[0], "unduh" in query)
            if path in (BALANCE, BALANCE + "/excel"):
                if self.data is None or session.role != "owner":
                    return self._missing()
                if path == BALANCE:
                    return Response(200, await self._balance_page(session))
                return await self._balance_excel()
            if path in (HISTORY, HISTORY + "/excel"):
                if self.data is None or session.role == "karyawan":
                    return self._missing()
                if path == HISTORY:
                    return Response(200, await self._history_page(session, (query.get("cari") or [""])[0]))
                return await self._history_excel(session, (query.get("cari") or [""])[0])
            found = FILE_PATH.fullmatch(path)
            if found:
                return self._file(session, *found.groups())
            found = PAGE_PATH.fullmatch(path)
            if found and found.group(2) is None and self._known(found.group(1), session):
                return Response(200, await self._object(session, found.group(1), query))
            if found and found.group(2) == "excel" and self._known(found.group(1), session):
                return await self._table_excel(found.group(1), (query.get("cari") or [""])[0])
            return self._missing()
        if method != "POST":
            return Response(405)
        if value(form, "c") != session.csrf:
            return Response(403, _document(TITLE, '<div class="tengah">Halaman kedaluwarsa. '
                                                  '<a href="/">Buka lagi</a></div>'))
        if path == DICTATE:
            return await self._dictated(session, files)
        if path == "/keluar":
            await asyncio.to_thread(self.login.end, session.sid)
            return self._redirect("/", (("Set-Cookie", f"{COOKIE}=; Path=/; Max-Age=0; Secure; HttpOnly; "
                                                       "SameSite=Lax"),))
        if path == ACCOUNT:
            return await self._save_account(session, form)
        if path == PEOPLE and session.role == "owner":
            return await self._give_password(session, form)
        if path in (PEOPLE + "/tambah", PEOPLE + "/cabut") and session.role == "owner" and self.members is not None:
            return await (self._add_person if path.endswith("tambah") else self._revoke)(session, form)
        if path == DIRECTIVES + "/gaya" and session.role == "owner":
            # CR5: the business's way of speaking, read by every content writer.
            refusal = await asyncio.to_thread(business_voice.save, {key: value(form, key) for key, *_ in
                                                                      business_voice.FIELDS})
            note = refusal or "✅ Gaya bahasa usaha tersimpan; draf konten dan rencana kampanye berikutnya memakainya."
            return Response(200, await self._directives_page(session, note))
        if path == CATALOG + "/unggah" and session.role in ("owner", "admin") and self.data is not None:
            # AS5: the general catalog photo, for every product without a photo of its own.
            return await self._save_catalog_photo(session, files.get("berkas"))
        if path == CATALOG + "/draf" and session.role in ("owner", "admin"):
            # AS5: `katalog <produk>` goes into the 💬 Ketik box; the AI's lines come back there with ✅.
            name = " ".join(value(form, "produk").split())[:80]
            if name:
                session.state.setdefault("drafts", {})[CHAT] = f"katalog {name}"
            return self._redirect(f"/m/{CHAT}#kotak")
        if path == INSIGHT + "/draf" and session.role == "owner":
            # L1-f: a draft PO from the estimate goes into the 💬 Ketik box only, to check, change and send.
            text = value(form, "teks").strip()[:MAX_TEXT]
            if text:
                session.state.setdefault("drafts", {})[CHAT] = text
            return self._redirect(f"/m/{CHAT}#kotak")
        found = PAGE_PATH.fullmatch(path)
        if found is None or found.group(2) is None or not self._known(found.group(1), session):
            return self._missing()
        key, action = found.groups()
        page = self._page(session, key)
        async with session.state.setdefault("lock", asyncio.Lock()):
            if action == "aksi":
                await self._action(session, key, page, value(form, "a"))
            elif action == "kirim":
                text = value(form, "teks").strip()[:MAX_TEXT]
                session.state.setdefault("drafts", {}).pop(key, None)
                if text:
                    await self._typed(session, page, text)
            elif action == "tekan":
                entry_id = value(form, "m")
                if entry_id.isdigit():
                    await self._pressed(session, page, int(entry_id), value(form, "d"))
            elif action == "isi":
                entry = page.entry(int(value(form, "m"))) if value(form, "m").isdigit() else None
                if entry is not None:
                    session.state.setdefault("drafts", {})[key] = entry["text"]
                return self._redirect(f"/m/{key}#kotak")
            elif action == "ubah":
                entry = page.entry(int(value(form, "m"))) if value(form, "m").isdigit() else None
                parsed = forms.parse(entry["text"]) if entry is not None and entry["who"] == "bot" else None
                if parsed is None:
                    page.add("bot", "Isian itu sudah tidak ada. Muat ulang halaman ini.")
                else:
                    await self._typed(session, page, forms.rebuild(parsed, lambda name: value(form, name)))
            elif action == "catat" and key in RECORD_KEYS:
                await self._record(session, key, page, form)
            elif action == "catat" and key in FORM_KEYS and self.data is not None:
                await self._entry(session, key, page, form)
            elif action == "unggah" and key == "gambar" and value(form, "produk") and self.data is not None:
                # AS1: the 🖼️ Gambar form; its fields become the photo's caption, as in the chat.
                caption, missing = self.data.form_text("gambar", lambda name: value(form, name))
                if missing:
                    page.add("bot", missing)
                else:
                    await self._upload(session, page, files.get("berkas"), caption)
            elif action == "unggah":
                await self._upload(session, page, files.get("berkas"), value(form, "keterangan").strip()[:MAX_TEXT])
            elif action == "bersih":
                page.clear()
                session.state.setdefault("drafts", {}).pop(key, None)
            else:
                return self._missing()
        return self._redirect(f"/m/{key}#hasil")

    # ---- Running the bot's handlers ----
    async def _typed(self, session, page, text):
        update, bot = typed(page, session.user_id, text, self.real_bot)
        try:
            if not await self.answer_text(update, bot):
                page.add("bot", UNKNOWN)
        except Exception:
            page.add("bot", FAILURE)

    async def _pressed(self, session, page, entry_id, data):
        if data.startswith(HOLD_PREFIX):
            return await self._chosen(session, page, entry_id, data)
        update, bot = pressed(page, session.user_id, entry_id, data, self.real_bot)
        if update is None:
            page.add("bot", "Tombol itu sudah tidak berlaku. Muat ulang halaman ini.")
            return
        label = next((label for row in page.entry(entry_id)["rows"] for label, value in row if value == data), "")
        page.add("aku", f"▶ {label}")
        try:
            await self.answer_press(update, bot)
        except Exception:
            page.add("bot", FAILURE)

    async def _dictated(self, session, files):
        """I3-b: the words heard in a 🎤 recording made beside a form field, as JSON {"teks"} or {"pesan"}."""
        answer = lambda **fields: Response(200, json.dumps(fields, ensure_ascii=False).encode(),
                                           "application/json; charset=utf-8")
        if self.dictate is None:
            return answer(pesan=VOICE_OFF)
        if session.role not in ("owner", "admin"):
            return answer(pesan="🎤 Isi dengan suara hanya untuk Owner dan Admin.")
        _, data = files.get("berkas") or ("", b"")
        if not data or sound_kind(data) is None:
            return answer(pesan="🎤 Suara tidak terbaca. Rekam lagi.")
        try:
            text, refusal = await asyncio.to_thread(self.dictate, session.user_id, data)
        except Exception:
            return answer(pesan=FAILURE)
        return answer(pesan=refusal) if refusal is not None else answer(teks=text)

    async def _upload(self, session, page, found, caption):
        """A photo or PDF from the page, handed to the bot's readers as if sent in the chat."""
        name, data = found if found is not None else ("", b"")
        kind = next(((mime, suffix) for magic, mime, suffix in UPLOAD_KINDS if data.startswith(magic)), None)
        kind = kind or video_kind(name, data) or sound_kind(data)
        if kind is None and data and len(data) <= UPLOAD_MAX:
            kind = DOCUMENT_TYPES.get(document_text.kind_of(name, data))
        largest = VIDEO_MAX if kind is not None and kind[0].startswith("video/") else UPLOAD_MAX
        if not data or len(data) > largest or kind is None:
            page.add("bot", BAD_UPLOAD)
            return
        name = re.sub(r"[^\w .()-]", "", name or "")[:80] or "berkas" + kind[1]
        update, bot = uploaded(page, session.user_id, WebFile(data, name, kind[0]), caption, self.real_bot)
        try:
            if not await self.answer_text(update, bot):
                if kind[0].startswith("audio/"):
                    page.add("bot", VOICE_OFF)
                    return
                if kind[0].startswith("video/"):
                    page.add("bot", VIDEO_OFF)
                    return
                self._hold(page, name, data, kind[0], caption)
        except Exception:
            page.add("bot", FAILURE)

    @staticmethod
    def _hold(page, name, data, mime, caption):
        """Keep a file nobody read (one per page, in memory, 30 minutes) and ask what it is."""
        if caption.strip():
            page.add("bot", UNREAD_UPLOAD)
            return
        choices = _choices(mime)
        rows = tuple(((label, f"{HOLD_PREFIX}{index}"),) for index, (label, _) in enumerate(choices))
        entry = page.add("bot", CHOOSE_UPLOAD.format(name=name), rows + ((("❌ Batal", HOLD_PREFIX + "x"),),))
        page.held = {"entry": entry["id"], "name": name, "data": data, "mime": mime, "at": time.monotonic()}

    async def _chosen(self, session, page, entry_id, data):
        held = getattr(page, "held", None)
        entry = page.entry(entry_id)
        if (held is None or held["entry"] != entry_id or entry is None
                or time.monotonic() - held["at"] > HELD_SECONDS
                or not any(data == value for row in entry["rows"] for _, value in row)):
            page.add("bot", HELD_GONE)
            return
        page.held = None
        entry["rows"] = ()
        if data == HOLD_PREFIX + "x":
            page.add("aku", "▶ ❌ Batal")
            page.add("bot", "Dibatalkan. Berkas tidak dibaca dan tidak dicatat.")
            return
        choices = _choices(held["mime"])
        _, caption = choices[int(data[len(HOLD_PREFIX):])]
        update, bot = uploaded(page, session.user_id, WebFile(held["data"], held["name"], held["mime"]), caption,
                               self.real_bot)
        try:
            if not await self.answer_text(update, bot):
                page.add("bot", UNREAD_UPLOAD)
        except Exception:
            page.add("bot", FAILURE)

    async def _action(self, session, key, page, action):
        """One of the menu's four buttons, as the chat's menu runs it."""
        if key == CHAT or action not in ACTIONS:
            return
        kind, value = OBJECTS[key][1][action]
        if kind == "info":
            page.add("aku", f"▶ {ACTIONS[action]}")
            page.add("bot", value)
        else:
            await self._typed(session, page, value)

    async def _record(self, session, key, page, form):
        """The Produksi / Beli jadi table form, sent as the chat's own form."""
        names = form.get("nama", [])
        columns = [form.get(name, []) for name in ("jumlah", "satuan", "isi", "harga")]
        rows = [(name,) + tuple(column[number] if number < len(column) else "" for column in columns)
                for number, name in enumerate(names[:200])]
        text = self.data.record_text(key, rows) if self.data is not None else None
        if text is None:
            page.add("bot", "Belum ada jumlah yang diisi.")
            return
        await self._typed(session, page, text)

    async def _entry(self, session, key, page, form):
        """A W3 form, sent as the chat's own text: the bot answers and asks to confirm as in the chat."""
        field = lambda name: (form.get(name) or [""])[0]
        if key == "produk":
            names, amounts, prices = form.get("bahan", []), form.get("takaran", []), []
        else:
            names, amounts, prices = form.get("nama", []), form.get("jumlah_barang", []), form.get("harga", [])
        rows = [(name, amounts[n] if n < len(amounts) else "", prices[n] if n < len(prices) else "")
                for n, name in enumerate(names[:300])]
        text, problem = self.data.form_text(key, field, rows)
        if text is None:
            page.add("bot", problem)
            return
        await self._typed(session, page, text)

    # ---- Pages ----
    @staticmethod
    def _known(key, session=None):
        if session is not None and session.role == "karyawan" and key not in KARYAWAN_KEYS:
            return False
        if session is not None and session.role != "owner" and key in OWNER_KEYS:
            return False
        return key == CHAT or key in OBJECTS

    @staticmethod
    def _page(session, key):
        return session.state.setdefault("pages", {}).setdefault(key, Page())

    def _layout(self, session, title, content, current=None, refresh=None):
        on = lambda key: "on" if key == current else ""
        links = ['<div class="brand">AIOS</div>',
                 f'<div class="siapa">{_e(session.name)} · {_e(ROLE_LABELS.get(session.role, session.role))}</div>',
                 f'<a href="/" class="{on(None)}">🏠 Ringkasan</a>']
        if self.data is not None:
            links.append(f'<a href="{CHARTS}" class="{on(CHARTS)}">📊 Grafik</a>')
            if session.role != "karyawan":
                links.append(f'<a href="{HISTORY}" class="{on(HISTORY)}">🕘 Riwayat</a>')
            if session.role == "owner":
                links.append(f'<a href="{BALANCE}" class="{on(BALANCE)}">⚖️ Neraca</a>')
                links.append(f'<a href="{INSIGHT}" class="{on(INSIGHT)}">🔎 Analisa usaha</a>')
            if session.role in ("owner", "admin"):
                links.append(f'<a href="{CATALOG}" class="{on(CATALOG)}">🗂️ Katalog</a>')
        for section, (label, _, keys) in self._sections(session):
            links.append(f'<div class="grp">{_e(label)}</div>')
            links += [f'<a href="/m/{key}" class="{on(key)}">{_e(OBJECTS[key][0])}</a>' for key in keys]
        links.append(f'<a href="/m/{CHAT}" class="{on(CHAT)}">💬 Ketik perintah</a>')
        links.append('<div class="grp">Akun</div>')
        links.append(f'<a href="{ACCOUNT}" class="{on(ACCOUNT)}">🔑 Akun saya</a>')
        if session.role == "owner":
            links.append(f'<a href="{PEOPLE}" class="{on(PEOPLE)}">👥 Pengguna web</a>')
            links.append(f'<a href="{DIRECTIVES}" class="{on(DIRECTIVES)}">🧭 Arahan Owner</a>')
            links.append(f'<a href="{MAP}" class="{on(MAP)}">🗺️ Peta AIOS</a>')
            links.append(f'<a href="{RULES}" class="{on(RULES)}">📜 Aturan AIOS</a>')
            links.append(f'<a href="{TECH}" class="{on(TECH)}">🛠️ Teknis</a>')
        sign_out = (f'<form method="post" action="/keluar">{_hidden("c", session.csrf)}'
                    f'<button type="submit" class="kecil">Keluar</button></form>')
        mobile = ('<details class="mob"><summary>☰ AIOS · ' + _e(title) + '</summary>'
                  + "".join(link for link in links if link.startswith("<a")) + sign_out + "</details>")
        bottom = [("/", "🏠", "Ringkasan", None), (f"/m/{CHAT}", "💬", "Ketik", CHAT), (MENU, "☰", "Menu", MENU)]
        if self.data is not None:
            bottom.insert(1, (CHARTS, "📊", "Grafik", CHARTS))
        mobile += ('<nav class="bawah">' + "".join(f'<a href="{href}" class="{on(key)}"><b>{icon}</b>{label}</a>'
                                                   for href, icon, label, key in bottom) + "</nav>")
        return _document(title, f'{mobile}<div class="app"><nav class="side">{"".join(links)}{sign_out}</nav>'
                                f'<main class="isi">{content}</main></div>', refresh)

    def _sections(self, session):
        """The menu sections this person sees, with only their pages."""
        found = []
        for section, (label, title, keys) in SECTIONS.items():
            keys = tuple(key for key in keys if self._known(key, session))
            if keys:
                found.append((section, (label, title, keys)))
        return found

    def _menu_page(self, session):
        """Every page this person may open, by section: the phone's ☰ Menu."""
        content = '<h1>☰ Menu</h1><div class="menu-hp">'
        if self.data is not None:
            content += '<h2>Laporan</h2><div class="kartu">' + f'<a href="{CHARTS}">📊 Grafik</a>' + (
                f'<a href="{HISTORY}">🕘 Riwayat</a>' if session.role != "karyawan" else "") + (
                f'<a href="{BALANCE}">⚖️ Neraca</a><a href="{INSIGHT}">🔎 Analisa usaha</a>'
                if session.role == "owner" else "") + (
                f'<a href="{CATALOG}">🗂️ Katalog</a>' if session.role in ("owner", "admin") else "") + "</div>"
        for _, (label, _, keys) in self._sections(session):
            content += f"<h2>{_e(label)}</h2>" + '<div class="kartu">' + "".join(
                f'<a href="/m/{key}">{_e(OBJECTS[key][0])}</a>' for key in keys) + "</div>"
        content += "<h2>Akun</h2>" + '<div class="kartu">' + f'<a href="{ACCOUNT}">🔑 Akun saya</a>'
        if session.role == "owner":
            content += (f'<a href="{PEOPLE}">👥 Pengguna web</a><a href="{DIRECTIVES}">🧭 Arahan Owner</a>'
                        f'<a href="{MAP}">🗺️ Peta AIOS</a><a href="{RULES}">📜 Aturan AIOS</a>'
                        f'<a href="{TECH}">🛠️ Teknis</a>')
        content += (f'</div><form method="post" action="/keluar" class="atas">{_hidden("c", session.csrf)}'
                    '<button type="submit">Keluar</button></form></div>')
        return self._layout(session, "Menu", content, MENU)

    async def _directives_page(self, session, note=""):
        """The Owner's standing rules as every agent reads them now (Ingatan M4; read only), and the business's
        way of speaking (CR5; the Owner sets it here)."""
        found = owner_directives.load()
        style = await asyncio.to_thread(business_voice.load)
        content = ("<h1>🧭 Arahan Owner</h1><p class=\"cat\">Aturan Owner yang dibaca agent setiap kali AI menjawab. "
                   "Arahan tidak mengubah data dan tidak memberi hak baru. Perubahan arahan lewat PR seperti biasa."
                   "</p>")
        if not found:
            content += '<p class="cat">Daftar arahan belum terbaca. Agent tetap bekerja seperti biasa.</p>'
        else:
            content += ('<div class="kotak"><table><thead><tr><th>Kode</th><th>Arahan</th><th>Untuk</th></tr></thead>'
                        "<tbody>" + "".join(
                            f"<tr><td>{_e(item.code)}</td><td>{_e(item.text)}</td>"
                            f"<td>{_e(', '.join(AGENT_LABELS.get(name, name) for name in sorted(item.agents)))}"
                            "</td></tr>"
                            for item in found) + "</tbody></table></div>")
        content += ('<h2>🗣️ Gaya bahasa usaha</h2><p class="cat">Dipakai AI saat menulis draf konten (📣 Konten) dan '
                    "rencana kampanye (🎨 Kampanye). Tanpa nomor telepon, rekening, tautan, atau harga. Kosongkan "
                    "semua lalu simpan untuk menghapus.</p>")
        if note:
            content += f'<p class="cat">{_e(note)}</p>'
        content += (f'<form method="post" action="{DIRECTIVES}/gaya" class="kotak">{_hidden("c", session.csrf)}'
                    + "".join(f'<label>{_e(label)}<input name="{key}" maxlength="{limit}" '
                              f'value="{_e(style.get(key, ""))}" placeholder="{_e(hint)}"></label>'
                              for key, label, hint, limit in business_voice.FIELDS)
                    + '<button type="submit">💾 Simpan gaya bahasa</button></form>'
                    + (DICTATE_PART if self.dictate is not None else ""))
        return self._layout(session, "Arahan Owner", content, DIRECTIVES)

    def _rules_page(self, session):
        """Decision Engine (O10): the rule book and today's decisions; read only."""
        counts = decision_engine.today()
        content = (f'<h1>📜 Aturan AIOS</h1><p class="cat">{_e(decision_engine.NOTE)}</p>'
                   '<div class="kotak"><table><thead><tr><th>Tingkat</th><th>Isi</th><th>Hari ini</th></tr></thead>'
                   "<tbody>" + "".join(
                       f"<tr><td>{_e(title)}</td><td>{_e(text)}</td><td>{counts[level]}</td></tr>"
                       for level, title, text in decision_engine.RULES) + "</tbody></table></div>"
                   '<p class="cat">Hari ini = usulan AI sejak AIOS terakhir dinyalakan (dihitung ulang tiap hari). '
                   "Aturan ini ditetapkan Owner; perubahan lewat PR seperti biasa.</p>")
        return self._layout(session, "Aturan AIOS", content, RULES)

    def _map_page(self, session):
        """Chief of Staff (CS1): every AIOS part by status and the percent done towards the Owner's 90%; read only."""
        found = chief_of_staff.load()
        content = ("<h1>🗺️ Peta AIOS</h1><p class=\"cat\">Semua bagian AIOS dan statusnya. Persen = bagian yang "
                   "selesai dibagi semua bagian (kecuali yang nanti). Daftar ini ditentukan Owner; perubahan lewat "
                   "PR seperti biasa.</p>")
        if found is None:
            content += '<p class="cat">Peta AIOS belum terbaca. Bagian lain AIOS tetap berjalan.</p>'
            return self._layout(session, "Peta AIOS", content, MAP)
        content += (f'<h2>{found.percent}% selesai</h2><progress max="100" value="{found.percent}"></progress>'
                    f'<p class="cat">{found.done} dari {found.total} bagian selesai. Target Owner: '
                    f'{chief_of_staff.TARGET}%.</p>')
        if chief_of_staff.reached(found) and chief_of_staff.with_status(found, "ditunda"):
            content += '<p><b>Sudah mencapai target: pekerjaan yang ditunda boleh dikerjakan.</b></p>'
        for status, heading in STATUS_HEADINGS:
            parts = chief_of_staff.with_status(found, status)
            if parts:
                content += (f"<h2>{_e(heading)}</h2>" + '<div class="kotak"><table><thead><tr><th>Kode</th>'
                            "<th>Bagian</th><th>Pekerjaan</th></tr></thead><tbody>" + "".join(
                                f"<tr><td>{_e(part.code)}</td><td>{_e(part.area)}</td><td>{_e(part.work)}</td></tr>"
                                for part in parts) + "</tbody></table></div>")
        return self._layout(session, "Peta AIOS", content, MAP)

    def _tech_page(self, session):
        """CTO (CT1): the server's health from the health check's summary; read only, nothing here changes it."""
        content = ("<h1>🛠️ Teknis</h1><p class=\"cat\">Kesehatan server AIOS, diperiksa otomatis setiap 10 menit. "
                   "Halaman ini hanya untuk dilihat; tindakan tetap lewat kotak perintah dari Claude.</p>")
        data = tech_status.load()
        if data is None:
            content += ('<p class="cat">Ringkasan teknis belum ada. Muncul paling lambat 10 menit sesudah '
                        'pemeriksaan otomatis berjalan.</p>')
            return self._layout(session, "Teknis", content, TECH)
        found = tech_status.rows(data, datetime.now(ZONE))
        content += ('<div class="kotak"><table><thead><tr><th></th><th>Bagian</th><th>Keadaan</th></tr></thead><tbody>'
                    + "".join(f"<tr><td>{_e(row.lamp)}</td><td>{_e(row.label)}</td><td>{_e(row.text)}</td></tr>"
                              for row in found) + "</tbody></table></div>")
        tips = tech_status.advice(data)
        content += "<h2>Saran</h2>" + ("<ul>" + "".join(f"<li>{_e(tip)}</li>" for tip in tips) + "</ul>" if tips
                                        else '<p class="cat">Tidak ada yang perlu dilakukan. 👍</p>')
        return self._layout(session, "Teknis", content, TECH)

    async def _home(self, session):
        content = "<h1>🏠 Ringkasan</h1>"
        if session.role == "owner":
            found = chief_of_staff.load()
            if found is not None:
                # Chief of Staff (CS1): how far AIOS is, one line that opens the map.
                content += f'<p class="cat"><a href="{MAP}">🗺️ {_e(chief_of_staff.headline(found))}</a></p>'
            data = tech_status.load()
            if data is not None:
                # CTO (CT1): only when something on the server is red.
                red = tech_status.attention(tech_status.rows(data, datetime.now(ZONE)))
                if red:
                    content += f'<p class="cat"><a href="{TECH}">⚠️ Teknis: {red} hal perlu dicek</a></p>'
        if self.data is not None:
            try:
                work = await asyncio.to_thread(self.data.work, session.role)
            except Exception:
                work = None
            if work is not None:
                # Pengarah (R1e-3): today's work, from the records; each line opens its page.
                content += ('<h2>📋 Kerja hari ini</h2>' + ('<ol class="kerja">' + "".join(
                    f'<li><a href="/m/{key}">{_e(text)}</a></li>' for text, key in work) + "</ol>"
                    if work else '<p class="cat">Tidak ada pekerjaan mendesak hari ini. 👍</p>'))
        if self.data is not None and session.role != "karyawan":
            try:
                cards = await asyncio.to_thread(self.data.summary, session.role == "owner")
                content += '<div class="kartu">' + "".join(
                    f'<a href="{key if key.startswith("/") else "/m/" + key}">{_e(label)}<b>{_e(value)}</b></a>'
                    for label, value, key in cards) + "</div>"
                content += f'<p class="cat"><a href="{CHARTS}">📊 Lihat grafik penjualan, piutang, dan stok</a></p>'
            except Exception:
                content += f'<p class="cat">{FAILURE}</p>'
        if self.data is not None:
            try:
                tables = await asyncio.to_thread(self.data.attention, session.role != "karyawan")
            except Exception:
                tables = []
            for table in tables:
                content += f"<h2>{_e(table.title)}</h2>" + self._plain_table(table)
        content += "<h2>Menu</h2>" + '<div class="kartu">' + "".join(
            f'<a href="/m/{keys[0]}">{_e(label)}<span class="cat">'
            + _e(", ".join(OBJECTS[key][0].split(" ", 1)[-1] for key in keys)) + "</span></a>"
            for _, (label, _, keys) in self._sections(session)) + "</div>"
        content += ('<p class="cat">Foto dan PDF (surat jalan, nota, bukti transfer, e-Statement, daftar produk): '
                    'buka halaman menunya, lalu 📎 Kirim foto / PDF.</p>')
        return self._layout(session, "Ringkasan", content)

    async def _table_excel(self, key, search):
        """The page's table as an .xlsx file (rencana W8); with ?cari=, only the rows found."""
        table = None
        if self.data is not None:
            try:
                table = await asyncio.to_thread(self.data.table, key)
            except Exception:
                return Response(500, _document(TITLE, f'<div class="tengah">{FAILURE} <a href="/m/{key}">Kembali</a>'
                                                      "</div>"))
        if table is None or not table.columns:
            return self._missing()
        header, cells = table.sheet or (table.columns, table.rows)
        rows = [cells[index] for index in _matching(table, search)]
        return _excel_file(f"aios-{key}", [(table.title, header, rows)])

    async def _charts_excel(self, session):
        if self.data is None:
            return self._missing()
        try:
            found = await asyncio.to_thread(self.data.charts, session.role != "karyawan")
        except Exception:
            return Response(500, _document(TITLE, f'<div class="tengah">{FAILURE} <a href="{CHARTS}">Kembali</a>'
                                                  "</div>"))
        return _excel_file("aios-grafik", [chart.sheet for chart in found if chart.sheet is not None])

    async def _history_page(self, session, search):
        content = "<h1>🕘 Riwayat</h1>"
        try:
            table = await asyncio.to_thread(self.data.history, session.role == "owner")
            content += self._table(table, search, HISTORY)
        except Exception:
            content += f'<p class="cat">{FAILURE}</p>'
        return self._layout(session, "Riwayat", content, HISTORY)

    async def _insight_page(self, session, shown="a"):
        content = ('<h1>🔎 Analisa usaha</h1><p class="cat">Pola dari data yang sudah tersimpan (PO ke pabrik, pesanan, '
                   'catatan uang dan mutasi bank), dihitung kode AIOS di server ini; tidak ada data yang dikirim keluar. '
                   'Bagian tanpa data dibiarkan kosong.</p><div class="aksi"><a class="tombol" '
                   f'href="{INSIGHT}/excel">📥 Unduh Excel</a></div>')
        try:
            parts = await asyncio.to_thread(self.data.insight)
        except Exception:
            return self._layout(session, "Analisa usaha", content + f'<p class="cat">{FAILURE}</p>', INSIGHT)
        heads = {"L1-a": "Pola", "L1-b": "Pelanggan dan pabrik", "L1-c": "Perkiraan bulan depan",
                 "L1-d": "Harga dan uang"}
        # Owner 2026-12-22: "L1-a dan seterusnya itu tampil di atas dan tinggal klik": one part at a time.
        shown = f"L1-{shown}" if f"L1-{shown}" in heads else "L1-a"
        content += '<nav class="tab">' + "".join(
            f'<a href="{INSIGHT}?l={code[-1]}" class="{"on" if code == shown else ""}">{_e(head)}</a>'
            for code, head in heads.items()) + "</nav>"
        parts = [part for part in parts if part.code == shown]
        content += '<div class="analisa">'  # Owner 2026-12-22: side by side, not one long column.
        waiting = [part for part in parts if not part.rows]
        for part in parts:
            if not part.rows:
                continue
            content += (f'<section class="bagian"><h3>{_e(part.title)}</h3>')
            if part.columns[0] == "Bulan":
                # A month table lies sideways, across the whole width: months are columns.
                content = content[:content.rindex('<section class="bagian">')] + '<section class="bagian lebar">' + \
                    content[content.rindex('<section class="bagian">') + len('<section class="bagian">'):]
                content += ('<div class="kotak"><table><thead><tr><th>Bulan</th>' + "".join(
                    f'<th class="n">{_e(row[0])}</th>' for row in part.rows) + "</tr></thead><tbody>" + "".join(
                    f"<tr><td>{_e(column)}</td>" + "".join(f'<td class="n">{_e(row[number])}</td>'
                                                          for row in part.rows) + "</tr>"
                    for number, column in enumerate(part.columns) if number) + "</tbody></table></div>")
            else:
                css = lambda number: ' class="n"' if number in part.numeric else ""
                content += ('<div class="kotak"><table><thead><tr>' + "".join(
                    f"<th{css(number)}>{_e(column)}</th>" for number, column in enumerate(part.columns))
                    + "</tr></thead><tbody>" + "".join(
                    "<tr>" + "".join(f"<td{css(number)}>{_e(cell)}</td>" for number, cell in enumerate(row))
                    + "</tr>" for row in part.rows) + "</tbody></table></div>")
            if part.note:
                content += f'<p class="cat">{_e(part.note)}</p>'
            for factory, text in getattr(part, "drafts", ()):
                # L1-f: only fills the 💬 Ketik box; the PO is saved when the Owner presses Simpan there.
                content += self._button(session, INSIGHT + "/draf", f"✏️ Isi form PO {factory} ke 💬 Ketik",
                                        (("teks", text),), "kecil")
            content += "</section>"
        if waiting:
            # Parts without data share one small card: what each waits for.
            reasons = []
            for part in waiting:
                reason = part.empty or "Belum ada data."
                if reason not in reasons:
                    reasons.append(reason)
            content += ('<section class="bagian"><h3>⏳ Belum terisi</h3><ul>'
                        + "".join(f"<li>{_e(part.title)}</li>" for part in waiting) + "</ul>"
                        + "".join(f'<p class="cat">{_e(reason)}</p>' for reason in reasons) + "</section>")
        content += "</div>"
        return self._layout(session, "Analisa usaha", content, INSIGHT)

    async def _catalog_page(self, session, shown="web", note=""):
        """AS5 (Owner 2026-12-22): every finished product registered in 🏷️ Produk (a sheet has none for now),
        automatically in the blue style: 🌐 Website (name, size, price; pictures and a PDF to download) and
        📱 Media sosial (sizes only; lines by AI in 💬 Ketik if wanted). A product without its own photo uses the
        general catalog photo."""
        shown = shown if shown in ("web", "sosmed") else "web"
        content = ('<h1>🗂️ Katalog produk</h1><nav class="tab">'
                   f'<a href="{CATALOG}?l=web" class="{"on" if shown == "web" else ""}">🌐 Website</a>'
                   f'<a href="{CATALOG}?l=sosmed" class="{"on" if shown == "sosmed" else ""}">📱 Media sosial</a>'
                   "</nav>")
        if note:
            content += f'<p class="cat">{_e(note)}</p>'
        try:
            items = await asyncio.to_thread(self.data.catalog)
            general = await asyncio.to_thread(self.data.has_catalog_photo)
        except Exception:
            return self._layout(session, "Katalog", content + f'<p class="cat">{FAILURE}</p>', CATALOG)
        content += ('<p class="cat">Semua produk jadi dari 🏷️ Produk masuk otomatis, dengan nama dan ukurannya; '
                    "produk baru langsung ikut. Produk sheet tidak dibuatkan katalog untuk sementara. Produk tanpa "
                    "foto sendiri memakai foto umum; foto sendiri dikirim lewat 🏷️ Produk → 🖼️ Gambar → ➕ Tambah."
                    "</p>")
        content += (f'<form class="unggah" method="post" action="{CATALOG}/unggah" enctype="multipart/form-data">'
                    f'<input type="hidden" name="c" value="{session.csrf}"><label>📷 Foto umum katalog '
                    f'({"sudah ada, kirim lagi untuk mengganti" if general else "belum ada"})'
                    '<input type="file" name="berkas" accept="image/jpeg,image/png" required></label>'
                    '<button type="submit">Kirim foto umum</button></form>')
        with_photo = [item for item in items if item["photo"]]
        if shown == "web":
            if with_photo:
                content += f'<div class="aksi"><a class="tombol" href="{CATALOG}/pdf">📥 Unduh PDF</a></div>'
            content += '<div class="katalog">' + "".join(
                f'<figure class="kartu-produk"><img src="{CATALOG}/kartu?p={quote(item["product_id"])}" '
                f'alt="{_e(item["name"])}" loading="lazy"><figcaption>{_e(item["name"])}'
                f'{"" if item["own"] else " · foto umum"}<br>'
                f'<a href="{CATALOG}/kartu?p={quote(item["product_id"])}&amp;unduh=1">📥 Unduh gambar</a>'
                "</figcaption></figure>" for item in with_photo) + "</div>"
        else:
            content += ('<p class="cat">Untuk posting: ukuran P x L x T, tanpa nama dan harga. Unduh langsung, atau '
                        "tekan ✍️ agar AI menambah keterangan di 💬 Ketik.</p><div class=\"katalog\">")
            for item in with_photo:
                product = quote(item["product_id"])
                content += (f'<figure class="kartu-produk"><img src="{CATALOG}/sosmed?p={product}" '
                            f'alt="{_e(item["size"] or item["name"])}" loading="lazy"><figcaption>'
                            f'{_e(item["name"])}{"" if item["own"] else " · foto umum"}<br>'
                            f'<a href="{CATALOG}/sosmed?p={product}&amp;unduh=1">📥 Persegi</a> · '
                            f'<a href="{CATALOG}/sosmed?p={product}&amp;u=tegak&amp;unduh=1">📥 Tegak</a>'
                            + self._button(session, CATALOG + "/draf", "✍️ Tambah keterangan",
                                           (("produk", item["name"]),), "kecil") + "</figcaption></figure>")
            content += "</div>"
        missing = [item["name"] for item in items if not item["photo"]]
        if missing:
            content += ('<p class="cat">Belum bisa dibuat (kirim foto umum di atas atau foto produknya): '
                        + _e(", ".join(missing)) + "</p>")
        if not items:
            content += '<p class="cat">Belum ada produk jadi, atau gambar produk belum dipasang (migrasi 0040).</p>'
        return self._layout(session, "Katalog", content, CATALOG)

    async def _save_catalog_photo(self, session, upload):
        from core.adapters.image_render import open_cutout
        data = upload[1] if upload else b""
        if not data or len(data) > PHOTO_MAX:
            note = "Foto belum dikirim atau terlalu besar."
        else:
            try:
                await asyncio.to_thread(open_cutout, data)
                await asyncio.to_thread(self.data.save_catalog_photo, data)
                note = "✅ Foto umum katalog tersimpan; semua produk tanpa foto sendiri memakainya."
            except ValueError:
                note = "Berkas itu bukan foto JPG atau PNG."
            except Exception:
                note = FAILURE
        return Response(200, await self._catalog_page(session, "web", note))

    _cutouts = {}  # photo digest -> the product cut out (PNG bytes); the newest 20
    _cards = {}  # (kind, product_id, name, size, price, photo digest) -> JPEG bytes; the newest 120

    async def _cutout(self, photo):
        """The product cut out of its photo (AS4 background remover, shared with the bot), or the photo whole
        when the remover is not installed or finds nothing."""
        from core.adapters.background_removal import shared
        digest = hashlib.sha256(photo).hexdigest()
        found = self._cutouts.get(digest)
        if found is None:
            remover = await asyncio.to_thread(shared)
            found = photo
            if remover is not None:
                try:
                    found = await asyncio.to_thread(remover.cutout, photo)
                except ValueError:
                    found = photo
            self._cutouts[digest] = found
            while len(self._cutouts) > 20:
                self._cutouts.pop(next(iter(self._cutouts)))
        return found

    async def _catalog_pictures(self, kind, product_id=None):
        """[(item, JPEG)] in the blue style; kind "web" (name, size, price), "persegi" or "tegak" (social media)."""
        from core.adapters.image_render import catalog_social, catalog_web
        items = await asyncio.to_thread(self.data.catalog, True)
        found = []
        for item in items:
            if not item["photo"] or (product_id is not None and item["product_id"] != product_id):
                continue
            # The photo's digest: a new photo of the same length still makes a new picture.
            key = (kind, item["product_id"], item["name"], item["size"], item["price"],
                   hashlib.sha256(item["photo"]).hexdigest())
            picture = self._cards.get(key)
            if picture is None:
                try:
                    cutout = await self._cutout(item["photo"])
                    if kind == "web":
                        picture = await asyncio.to_thread(catalog_web, cutout, item["name"], item["size"],
                                                          item["price"])
                    else:
                        made = await asyncio.to_thread(catalog_social, cutout, item["size"])
                        picture = next(data for name, data, _ in made if name == kind)
                except ValueError:
                    continue
                self._cards[key] = picture
                while len(self._cards) > 120:
                    self._cards.pop(next(iter(self._cards)))
            found.append((item, picture))
        return found

    async def _catalog_card(self, product_id, download, kind="web"):
        try:
            picture = next((data for _, data in await self._catalog_pictures(kind, product_id)), None)
        except Exception:
            picture = None
        if picture is None:
            return self._missing()
        filename = "katalog-produk.jpg" if kind == "web" else f"katalog-sosmed-{kind}.jpg"
        headers = (("Content-Disposition", f"attachment; filename*=UTF-8''{quote(filename)}"),) \
            if download else ()
        return Response(200, picture, "image/jpeg", headers)

    async def _catalog_pdf(self):
        from core.adapters.image_render import catalog_pdf
        try:
            cards = [card for _, card in await self._catalog_pictures("web")]
            data = await asyncio.to_thread(catalog_pdf, cards, f"Katalog produk · {date.today():%d-%m-%Y}")
        except Exception:
            return Response(500, _document(TITLE, f'<div class="tengah">{FAILURE} <a href="{CATALOG}">Kembali</a>'
                                                  "</div>"))
        filename = f"katalog-produk-{date.today():%Y-%m-%d}.pdf"
        return Response(200, data, "application/pdf",
                        (("Content-Disposition", f"attachment; filename*=UTF-8''{quote(filename)}"),))

    async def _insight_excel(self):
        try:
            parts = await asyncio.to_thread(self.data.insight)
        except Exception:
            return Response(500, _document(TITLE, f'<div class="tengah">{FAILURE} <a href="{INSIGHT}">Kembali</a>'
                                                  "</div>"))
        # Sheet names: the part's title without its emoji or the characters Excel refuses (codes stay in the code).
        name = lambda part: re.sub(r"[\\/?*\[\]:]", "", part.title.split(" ", 1)[-1]).strip()[:28]
        return _excel_file("aios-analisa", [(f"{number} {name(part)}", part.columns, part.sheet)
                                            for number, part in enumerate(parts, 1) if part.sheet])

    async def _balance_page(self, session):
        content = "<h1>⚖️ Neraca</h1>"
        try:
            table = await asyncio.to_thread(self.data.balance_sheet)
            content += self._table(table, "", BALANCE)
        except Exception:
            content += f'<p class="cat">{FAILURE}</p>'
        return self._layout(session, "Neraca", content, BALANCE)

    async def _balance_excel(self):
        try:
            table = await asyncio.to_thread(self.data.balance_sheet)
        except Exception:
            return Response(500, _document(TITLE, f'<div class="tengah">{FAILURE} <a href="{BALANCE}">Kembali</a>'
                                                  "</div>"))
        header, cells = table.sheet
        return _excel_file("aios-neraca", [("Neraca", header, cells)])

    async def _history_excel(self, session, search):
        try:
            table = await asyncio.to_thread(self.data.history, session.role == "owner")
        except Exception:
            return Response(500, _document(TITLE, f'<div class="tengah">{FAILURE} <a href="{HISTORY}">Kembali</a>'
                                                  "</div>"))
        header, cells = table.sheet
        return _excel_file("aios-riwayat", [("Riwayat", header, [cells[index] for index in _matching(table, search)])])

    async def _charts_page(self, session):
        content = ('<h1>📊 Grafik</h1><div class="aksi"><a class="tombol" href="/grafik/excel">📥 Unduh Excel</a>'
                   "</div>")
        if self.data is None:
            content += f'<p class="cat">{FAILURE}</p>'
        else:
            try:
                found = await asyncio.to_thread(self.data.charts, session.role != "karyawan")
                content += "".join(charts.render(chart) for chart in found)
            except Exception:
                content += f'<p class="cat">{FAILURE}</p>'
        return self._layout(session, "Grafik", content, CHARTS)

    async def _object(self, session, key, query):
        page = self._page(session, key)
        title = "💬 Ketik perintah" if key == CHAT else OBJECTS[key][0]
        content = f"<h1>{_e(title)}</h1>"
        if key != CHAT:
            content += '<div class="aksi">' + "".join(
                self._button(session, f"/m/{key}/aksi", label, (("a", action),),
                             "utama" if action == "t" else "")
                if not (action == "t" and (key in RECORD_KEYS or key in FORM_KEYS) and self.data is not None)
                else f'<a href="/m/{key}?isi=1"><button type="button" class="utama">{_e(label)}</button></a>'
                for action, label in shown_actions(key).items()) + "</div>"
        table = None
        if self.data is not None and key != CHAT:
            try:
                table = await asyncio.to_thread(self.data.table, key)
            except Exception:
                content += f'<p class="cat">{FAILURE}</p>'
        editing = (query.get("ubah") or [""])[0]
        entry = page.entry(int(editing)) if editing.isdigit() and len(editing) < 10 else None
        parsed = forms.parse(entry["text"]) if entry is not None and entry["who"] == "bot" else None
        if parsed is not None:
            lists = None
            if self.data is not None and parsed[0].casefold() in forms.PRODUCT_HEADINGS:
                try:  # the names to choose from; the form works without them
                    lists = await asyncio.to_thread(self.data.form_options, "produk")
                except Exception:
                    lists = None
            content += self._edit_form(session, key, entry["id"], parsed, lists)
        elif key in RECORD_KEYS and query.get("isi") and self.data is not None:
            content += await self._record_form(session, key)
        elif key in FORM_KEYS and query.get("isi") and self.data is not None:
            content += await self._entry_form(session, key)
        elif table is not None:
            content += self._table(table, (query.get("cari") or [""])[0], f"/m/{key}", session)
        elif not page.entries and key != CHAT and OBJECTS[key][1]["l"][0] == "cmd":
            async with session.state.setdefault("lock", asyncio.Lock()):
                if not page.entries:
                    await self._typed(session, page, OBJECTS[key][1]["l"][1])
        if (parsed is not None or query.get("isi")) and self.dictate is not None and session.role in ("owner", "admin"):
            content += DICTATE_PART  # I3-b: 🎤 beside the written fields of the form above
        content += self._conversation(session, key, page, table is None)
        if page.waiting():
            content += f'<p class="baik">{WAITING}</p>'
            return self._layout(session, title, content, key, refresh=RELOAD_SECONDS)
        return self._layout(session, title, content, key)

    @staticmethod
    def _plain_table(table):
        css = lambda number: ' class="n"' if number in table.numeric else ""
        head = "".join(f"<th{css(number)}>{_e(column)}</th>" for number, column in enumerate(table.columns))
        body = "".join("<tr>" + "".join(f"<td{css(number)}>{_e(cell)}</td>" for number, cell in enumerate(row))
                       + "</tr>" for row in table.rows)
        note = f'<p class="cat">{_e(table.note)}</p>' if table.note else ""
        return (_swipe(table) + f'<div class="kotak"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody>'
                f'</table></div>{note}')

    def _table(self, table, search, base, session=None):
        if table.note and not table.columns:
            return f'<p class="cat">{_e(table.note)}</p>'
        shown = _matching(table, search)
        rows = [table.rows[index] for index in shown]
        css = lambda number: ' class="n"' if number in table.numeric else ""
        actions = table.actions if table.actions is not None and session is not None else None
        head = "".join(f"<th{css(number)}>{_e(column)}</th>" for number, column in enumerate(table.columns))
        head += "<th>Tombol</th>" if actions is not None else ""
        # Owner 2026-12-23: a row's buttons (e.g. 📤 Kirim ke Buffer) right of its last column; each types its line.
        buttons = lambda index: ("<td>" + "".join(
            self._button(session, f"{base}/kirim", label, (("teks", line),), "kecil")
            for label, line in actions[index]) + "</td>") if actions is not None else ""
        body = "".join("<tr>" + "".join(f"<td{css(number)}>{_e(cell)}</td>" for number, cell in
                                        enumerate(table.rows[index])) + buttons(index) + "</tr>" for index in shown)
        if not rows:
            body = f'<tr><td colspan="{len(table.columns)}">Tidak ada data.</td></tr>'
        excel = f"{base}/excel" + (f"?cari={quote(search.strip())}" if search.strip() else "")
        find = (f'<form class="cari" method="get" action="{base}"><input name="cari" value="{_e(search)}" '
                f'placeholder="Cari…"><button type="submit">Cari</button>'
                f'<a class="tombol" href="{_e(excel)}">📥 Unduh Excel</a></form>')
        note = f'<p class="cat">{_e(table.note)}</p>' if table.note else ""
        return (find + note + _swipe(table) + f'<div class="kotak"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody>'
                f'</table></div><p class="cat">{len(rows)} baris.</p>')

    async def _record_form(self, session, key):
        try:
            names = await asyncio.to_thread(self.data.record_names, key)
        except Exception:
            return f'<p class="cat">{FAILURE}</p>'
        if names is None:
            return '<p class="cat">Stok barang jadi belum dipasang di server.</p>'
        usual, others = names
        if not usual and not others:
            return '<p class="cat">Belum ada produk untuk dicatat di sini. Tambah dulu di 🏷️ Produk.</p>'
        purchase = key == "beli_jadi"
        units = "".join(f'<option value="{unit}">{unit}</option>' for unit in UNIT_CHOICES)
        row = lambda name: (
            f'<tr><td>{_e(name)}{_hidden("nama", name)}</td><td><input name="jumlah" inputmode="decimal"></td>'
            f'<td><select name="satuan">{units}</select></td><td><input name="isi" inputmode="numeric"></td>'
            + ('<td><input name="harga" inputmode="numeric"></td>' if purchase else "") + "</tr>")
        span = 5 if purchase else 4
        # Owner 2026-12-20: every product can be recorded here; the usual ones first, then the rest.
        rows = "".join(row(name) for name in usual)
        if others:
            rows += (f'<tr><td colspan="{span}"><b>Produk lain</b> (biasanya '
                     f'{"dibuat sendiri" if purchase else "dibeli jadi atau belum ada resepnya"})</td></tr>'
                     + "".join(row(name) for name in others))
        head = "<th>Produk</th><th>Jumlah</th><th>Satuan</th><th>Isi per ikat</th>" + (
            "<th>Harga per pcs</th>" if purchase else "")
        return (f'<p class="cat">Isi jumlah pada produk yang {"dibeli" if purchase else "selesai dibuat"}; '
                f'baris kosong dilewati. Isi per ikat hanya bila satuannya ikat dan isinya belum tercatat. '
                f'Tersimpan langsung setelah Simpan; salah angka dibetulkan dengan ✏️ Ubah.</p>'
                f'<form method="post" action="/m/{key}/catat">{_hidden("c", session.csrf)}'
                f'<div class="kotak"><table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>'
                f'<div class="aksi atas"><button type="submit" class="utama">💾 Simpan</button>'
                f'<a href="/m/{key}"><button type="button">Batal</button></a></div></form>')

    @staticmethod
    def _debt_forms(session, options, label, choose, end):
        """K6 (Owner 2026-12-20: "lebih enak dibuat tabel jadi tinggal mengisi"): three small forms, each its own
        box: a bank loan, a supplier debt, a payment. Each is sent as the chat sentence (WebData._debt_text)."""
        def form(kind, title, note, body):
            return (f'<h2>{title}</h2><p class="cat">{note}</p><form method="post" action="/m/utang/catat">'
                    f'{_hidden("c", session.csrf)}{_hidden("jenis", kind)}<div class="kolom">{body}' + end)
        field = lambda name, text, extra="": (label("u_" + name, text)
                                              + f'<input id="u_{name}" name="{name}"{extra}></div>')
        money = ' inputmode="decimal" required placeholder="mis. 100jt atau 3.200.000"'
        suppliers = "".join(f'<option value="{_e(name)}">' for name in options["suppliers"])
        parts = [
            form("pinjaman", "🏦 Catat pinjaman bank",
                 "Cukup sekali, dengan keadaan sekarang dari bank. Setiap bayar angsuran, bot membagi otomatis "
                 "menjadi pokok (mengurangi utang) dan bunga (biaya).",
                 field("nama", "Nama pinjaman (mis. nama bank)", " required")
                 + field("pokok", "Sisa pokok sekarang", money)
                 + field("angsuran", "Angsuran per bulan (sudah termasuk bunga)", money)
                 + field("kali", "Sisa berapa kali angsuran", ' inputmode="numeric" required placeholder="mis. 36"')
                 + field("tanggal", "Tanggal bayar tiap bulan (1–31)",
                         ' inputmode="numeric" required placeholder="mis. 5"')),
            form("utang", "🧾 Catat utang supplier",
                 "Utang ke supplier yang sama ditambahkan ke utangnya.",
                 label("nama_sup", "Nama supplier (pilih atau ketik)")
                 + '<input id="nama_sup" name="nama" list="supplier_daftar" required>'
                 f'<datalist id="supplier_daftar">{suppliers}</datalist></div>'
                 + field("jumlah", "Jumlah utang", money)
                 + label("tempo", "Jatuh tempo (boleh kosong)") + '<input id="tempo" name="tempo" type="date"></div>')]
        if options["debts"] and options["wallets"]:
            parts.append(form(
                "bayar", "💳 Bayar utang atau angsuran",
                "Pinjaman bank: kosongkan jumlah untuk angsuran bulan ini (jumlahnya otomatis). Isi jumlah bila "
                "membayar lebih, atau tulis lunas. Supplier: isi jumlah yang dibayar, atau lunas.",
                label("utang", "Utang") + choose("utang", options["debts"])
                + label("jumlah_bayar", "Jumlah (lihat keterangan di atas)")
                + '<input id="jumlah_bayar" name="jumlah" placeholder="mis. 10jt atau lunas"></div>'
                + label("dompet", "Dibayar dari dompet") + choose("dompet", [(n, n) for n in options["wallets"]])))
        elif options["debts"]:
            parts.append('<p class="cat">Untuk membayar utang, buat dulu dompet di 👛 Dompet.</p>')
        return "".join(parts)

    async def _entry_form(self, session, key):
        try:
            options = await asyncio.to_thread(self.data.form_options, key)
        except Exception:
            return f'<p class="cat">{FAILURE}</p>'
        if options is None:
            return '<p class="cat">Bagian ini belum dipasang di server.</p>'
        label = lambda name, text: f'<div><label for="{name}">{_e(text)}</label>'
        choose = lambda name, values, chosen="": (
            f'<select id="{name}" name="{name}">' + "".join(
                f'<option value="{_e(value)}"{" selected" if value == chosen else ""}>{_e(text)}</option>'
                for value, text in values) + "</select></div>")
        start = f'<form method="post" action="/m/{key}/catat">{_hidden("c", session.csrf)}<div class="kolom">'
        end = (f'</div><div class="aksi atas"><button type="submit" class="utama">💾 Kirim</button>'
               f'<a href="/m/{key}"><button type="button">Batal</button></a></div></form>'
               '<p class="cat">Bot membaca isian ini seperti form di chat, lalu menampilkan ringkasan dan '
               'tombol untuk menyimpan di bagian Hasil.</p>')
        if key == "pesanan":
            customers = "".join(f'<option value="{_e(name)}">' for name in options["customers"])
            rows = "".join(f'<tr><td>{_e(name)}{_hidden("nama", name)}</td>'
                           '<td><input name="jumlah_barang" inputmode="decimal"></td>'
                           '<td><input name="harga" inputmode="numeric"></td></tr>' for name in options["products"])
            if not options["products"]:
                rows = '<tr><td colspan="3">Belum ada produk. Tambah dulu di 🏷️ Produk.</td></tr>'
            return (start + label("jenis", "Jenis") + choose("jenis", (("pesanan", "Pesanan (tempo)"),
                                                                       ("jual langsung", "Jual langsung (lunas)")))
                    + label("pelanggan", "Pelanggan") + '<input id="pelanggan" name="pelanggan" list="daftar" '
                    f'required><datalist id="daftar">{customers}</datalist></div>'
                    + label("tanggal", "Tanggal (kosong = hari ini)") + '<input id="tanggal" name="tanggal" '
                    'type="date"></div>'
                    + label("tempo", "Tempo (pesanan)") + choose("tempo", [(t, t) for t in TEMPOS])
                    + label("bayar", "Bayar (jual langsung)") + choose("bayar", [(m, m) for m in METHODS])
                    + label("catatan", "Catatan") + '<input id="catatan" name="catatan"></div>'
                    + '</div><div class="kotak"><table><thead><tr><th>Produk</th><th>Jumlah (mis. 2.000 atau '
                    '3 kodi)</th><th>Harga per pcs (kosong = harga jual)</th></tr></thead>'
                    f'<tbody>{rows}</tbody></table></div><div>' + end)
        if key == "bayar":
            if not options["orders"]:
                return '<p class="cat">Tidak ada pesanan yang belum lunas.</p>'
            return (start + label("nomor", "Pesanan") + choose("nomor", options["orders"])
                    + label("jumlah", "Jumlah dibayar (mis. 5.000.000 atau 5jt)")
                    + '<input id="jumlah" name="jumlah" inputmode="decimal" required></div>'
                    + label("cara", "Cara bayar") + choose("cara", [(m, m) for m in METHODS])
                    + label("tanggal", "Tanggal (kosong = hari ini)")
                    + '<input id="tanggal" name="tanggal" type="date"></div>' + end)
        text_field = lambda name, text, extra="": (label(name, text) + f'<input id="{name}" name="{name}"{extra}>'
                                                   + "</div>")
        if key == "pelanggan":
            return (start + text_field("nama", "Nama", " required") + text_field("alamat", "Alamat", " required")
                    + text_field("kota", "Kota", " required") + text_field("telp", "No. Telp (boleh kosong)")
                    + text_field("ket", "Keterangan (boleh kosong)") + end)
        if key == "produk":
            materials = "".join(f'<option value="{_e(name)}">' for name in options["materials"])
            rows = "".join('<tr><td><input name="bahan" list="bahan_daftar"></td>'
                           '<td><input name="takaran" placeholder="mis. out 4 atau 0,2 kg"></td></tr>'
                           for _ in range(MATERIAL_ROWS))
            return (start + text_field("nama", "Nama produk", " required") + text_field("ukuran", "Ukuran")
                    + text_field("harga", "Harga jual (mis. 2.800 atau 50rb/kodi)", ' inputmode="decimal"')
                    + label("sambungan", "Sambungan") + choose("sambungan", [(j, j or "—") for j in JOININGS])
                    + text_field("beli", "Harga beli (hanya bila dibeli jadi)", ' inputmode="decimal"')
                    + text_field("ikat", "Isi per ikat (boleh kosong)", ' inputmode="numeric"')
                    + '</div><h2>Bahan per produk</h2><div class="kotak"><table><thead><tr><th>Bahan</th>'
                    '<th>Takaran: <b>out N</b> untuk lembaran (1 lembar jadi N), atau jumlah per pcs</th></tr>'
                    f'</thead><tbody>{rows}</tbody></table></div><datalist id="bahan_daftar">{materials}'
                    '</datalist><div>' + end
                    + '<p class="cat">Nama yang sama dengan produk lama menggantikan isinya. Biaya kerja harian '
                      'tetap lewat form di chat (✏️ Ubah).</p>')
        if key == "utang":
            return self._debt_forms(session, options, label, choose, end)
        if key == "dompet":
            if session.role != "owner":
                return '<p class="cat">Hanya Owner yang membuat dompet.</p>'
            return (start + label("nama", "Nama dompet (mis. Kas Toko, Bank)")
                    + '<input id="nama" name="nama" required></div>'
                    + label("jenis", "Jenis") + choose("jenis", (("usaha", "Usaha (Admin ikut melihat)"),
                                                                 ("campuran", "Campuran, mis. rekening bank yang "
                                                                              "juga dipakai pribadi (hanya Owner)")))
                    + label("saldo", "Saldo awal (boleh kosong = 0)")
                    + '<input id="saldo" name="saldo" inputmode="decimal" placeholder="mis. 1,5jt"></div>'
                    + label("tanggal", "Saldo awal per tanggal (kosong = hari ini)")
                    + '<input id="tanggal" name="tanggal" type="date"></div>' + end
                    + '<p class="cat">Agar pembayaran pesanan masuk ke dompet ini, ketik sesudahnya: dompet tunai '
                      '&lt;nama&gt; atau dompet transfer &lt;nama&gt;.</p>')
        if key == "gambar":
            if session.role not in ("owner", "admin"):
                return '<p class="cat">Hanya Owner dan Admin yang membuat gambar produk.</p>'
            if not options["products"]:
                return '<p class="cat">Belum ada produk. Tambah dulu di 🏷️ Produk.</p>'
            return (f'<form method="post" action="/m/{key}/unggah" enctype="multipart/form-data" data-dikte>'
                    f'{_hidden("c", session.csrf)}<div class="kolom">'
                    + label("berkas", "Foto produk (JPG/PNG, paling besar 20 MB)")
                    + '<input id="berkas" type="file" name="berkas" accept="image/jpeg,image/png" required></div>'
                    + label("produk", "Produk") + choose("produk", [(n, n) for n in options["products"]])
                    + label("gaya", "Gaya") + choose("gaya", (("label", "Label: foto penuh, pita biru tua di bawah"),
                                                              ("bingkai", "Bingkai: kartu putih berbingkai biru tua"),
                                                              ("polos", "Polos: foto saja, tanpa tulisan")))
                    + label("latar", "Latar belakang") + choose("latar", (("putih", "Putih: latar foto dihapus (AI kecil di server)"),
                                                                       ("asli", "Asli: seperti difoto")))
                    + label("tulisan", "Tulisan tambahan (boleh kosong, mis. promo akhir tahun)")
                    + '<input id="tulisan" name="tulisan" maxlength="60"></div>' + end
                    + '<p class="cat">Dibuat dua ukuran sekaligus: persegi (Instagram/Facebook) dan tegak (Story, '
                      'Reels, TikTok, YouTube Shorts). Tulisan di gambar: "Kardus ukuran …", "Ready stock" bila '
                      'stok ada, dan tulisan tambahan. Tanpa harga dan tanpa nama produk. Diolah di server, foto '
                      'tidak dikirim ke mana pun.</p>')
        if key == "kampanye":
            if session.role not in ("owner", "admin"):
                return '<p class="cat">Hanya Owner dan Admin yang membuat rencana kampanye.</p>'
            return (start + label("untuk", "Untuk") + choose("untuk", (("bulan ini", "Bulan ini (sisa minggunya)"),
                                                                      ("bulan depan", "Bulan depan (4–5 minggu)"),
                                                                      ("minggu ini", "Minggu ini"),
                                                                      ("minggu depan", "Minggu depan")))
                    + label("catatan", "Catatan (boleh kosong, mis. fokus pembeli toko online)")
                    + '<input id="catatan" name="catatan" maxlength="300"></div>' + end
                    + '<p class="cat">AI menyusun rencana per minggu: produk, saluran, momen (12.12, akhir tahun, '
                      'Ramadan, Lebaran, tahun ajaran baru, tanggal kembar), tema, kalimat pembuka, ide foto/video. '
                      'Di bawahnya tombol 📣 (draf konten) dan 🖼️ (gambar). Tanpa harga.</p>')
        if key == "konten":
            if session.role not in ("owner", "admin"):
                return '<p class="cat">Hanya Owner dan Admin yang membuat konten.</p>'
            if not options["products"]:
                return '<p class="cat">Belum ada produk. Tambah dulu di 🏷️ Produk.</p>'
            return (start + label("produk", "Produk") + choose("produk", [(n, n) for n in options["products"]])
                    + label("tujuan", "Untuk") + choose("tujuan", (("instagram", "Instagram"),
                                                                   ("facebook", "Facebook"),
                                                                   ("tiktok", "TikTok (judul + naskah video)"),
                                                                   ("youtube", "YouTube Shorts (judul + naskah video)")))
                    + label("gaya", "Gaya") + choose("gaya", (("santai", "Santai"), ("resmi", "Resmi")))
                    + label("catatan", "Catatan (boleh kosong, mis. promo akhir tahun, untuk reseller)")
                    + '<input id="catatan" name="catatan" maxlength="300"></div>' + end
                    + '<p class="cat">AI menulis 3 draf: teks pendek, teks panjang, dan tagar. Tanpa harga. '
                      'Salin lalu posting sendiri, atau tekan 📤 Kirim ke Buffer di bawah draf bila tombolnya ada.</p>')
        wallets = [(name, name) for name in options["wallets"]]
        if not wallets:
            return '<p class="cat">Belum ada dompet. Buat dulu di 👛 Dompet.</p>'
        return (start + label("jenis", "Jenis") + choose("jenis", list(MONEY_LABELS.items()))
                + label("jumlah", "Jumlah (mis. 850rb, 1,5jt)")
                + '<input id="jumlah" name="jumlah" inputmode="decimal" required></div>'
                + label("keterangan", "Keterangan (mis. listrik, modal)")
                + '<input id="keterangan" name="keterangan"></div>'
                + label("dompet", "Dompet (dari / ke)") + choose("dompet", wallets)
                + label("ke", "Ke dompet (hanya untuk pindah)") + choose("ke", [("", "—")] + wallets) + end)

    def _edit_form(self, session, key, entry_id, parsed, lists=None):
        """W6: a form from the bot as fields and tables, filled with what the bot wrote, in the form's order;
        a group line such as "Bahan:" of Update stok is a heading over the fields under it. The product form
        also says what each box wants; lists: {"materials": names, "work": names} to choose from, or None."""
        heading, items = parsed
        product = heading.casefold() in forms.PRODUCT_HEADINGS
        lists = lists or {}
        choices = {"bahan": ("bahan_daftar", lists.get("materials") or ()),
                   "kerja": ("kerja_daftar", lists.get("work") or ())}
        parts, fields, datalists = [], "", ""
        for number, item in enumerate(items):
            if item[0] == "field":
                note = forms.FIELD_NOTES.get(item[1].casefold()) if product else None
                fields += (f'<div><label for="f{number}">{_e(item[1])}</label><input id="f{number}" '
                           f'name="f{number}" value="{_e(item[2])}"'
                           + ("" if _spoken_field(item[1]) else " data-angka") + ">"
                           + (f'<span class="cat">{_e(note)}</span>' if note else "") + "</div>")
                continue
            if fields:
                parts.append(f'<div class="kolom">{fields}</div>')
                fields = ""
            if item[0] == "text" and item[1].rstrip().endswith(":"):
                parts.append(f"<h2>{_e(item[1].rstrip().rstrip(':'))}</h2>")
            elif item[0] == "section":
                width = forms.columns(item)
                label = item[1].casefold()
                names_of = list(forms.header(item))
                head = "".join(f"<th>{_e(name)}</th>" for name in names_of)
                examples = forms.EXAMPLES.get(label, ()) if product else ()
                list_id, names = choices.get(label, ("", ())) if product else ("", ())
                if names and list_id not in datalists:
                    datalists += (f'<datalist id="{list_id}">'
                                  + "".join(f'<option value="{_e(name)}">' for name in names) + "</datalist>")
                body = ""
                for row in range(min(len(item[2]) + forms.EXTRA_ROWS, forms.MAX_ROWS)):
                    cells = item[2][row] if row < len(item[2]) else []
                    body += "<tr>" + "".join(
                        f'<td><input name="s{number}_{row}_{col}" '
                        f'value="{_e(cells[col] if col < len(cells) else "")}"'
                        + ("" if col < len(names_of) and _spoken_field(names_of[col]) else " data-angka")
                        + (f' list="{list_id}"' if col == 0 and names else "")
                        + (f' placeholder="{_e(examples[col])}"' if col < len(examples) else "")
                        + "></td>" for col in range(width)) + "</tr>"
                note = forms.NOTES.get(label) if product else None
                parts.append(f'<h2>{_e(item[1])}</h2>' + (f'<p class="cat">{_e(note)}</p>' if note else "")
                             + f'<div class="kotak"><table class="lebar"><thead><tr>{head}</tr>'
                             f'</thead><tbody>{body}</tbody></table></div>')
        if fields:
            parts.append(f'<div class="kolom">{fields}</div>')
        return (f'<div id="isian"><h2>✏️ {_e(heading.rstrip(":"))}</h2>'
                f'<form method="post" action="/m/{key}/ubah">{_hidden("c", session.csrf)}{_hidden("m", entry_id)}'
                + "".join(parts) + datalists
                + '<div class="aksi atas"><button type="submit" class="utama">💾 Kirim</button>'
                f'<a href="/m/{key}#hasil"><button type="button">Batal</button></a></div></form>'
                '<p class="cat">Baris yang jumlahnya dikosongkan tidak dikirim. Bot membaca isian ini seperti form di '
                'chat, lalu menampilkan ringkasan dan tombol simpan di bagian Hasil.</p></div>')

    def _conversation(self, session, key, page, main_part):
        parts = ['<h2 id="hasil">' + ("Percakapan" if key == CHAT else "Hasil") + "</h2>" if (
            page.entries or main_part or key == CHAT) else '<div id="hasil"></div>']
        for entry in page.entries:
            text = _e(entry["text"])
            if entry["file"] is not None:
                file_id, filename = entry["file"]
                if filename.lower().endswith(".jpg"):  # AS1: a made picture is shown as well
                    text += f'\n<img class="gambar" src="/berkas/{key}/{file_id}" alt="{_e(filename)}">'
                text += f'\n<a href="/berkas/{key}/{file_id}">⬇️ Unduh {_e(filename)}</a>'
            rows = "".join('<div class="row">' + "".join(
                self._button(session, f"/m/{key}/tekan", label, (("m", entry["id"]), ("d", data)), "kecil")
                for label, data in row) + "</div>" for row in entry["rows"])
            if entry["who"] == "bot" and forms.parse(entry["text"]) is not None:
                rows += (f'<div class="row"><a href="/m/{key}?ubah={entry["id"]}#isian"><button type="button" '
                         'class="kecil utama">✏️ Isi / ubah di isian</button></a>'
                         + self._button(session, f"/m/{key}/isi", "Isi ke kotak ketik", (("m", entry["id"]),),
                                        "kecil") + "</div>")
            elif entry["who"] == "bot" and _looks_like_form(entry["text"]):
                rows += '<div class="row">' + self._button(session, f"/m/{key}/isi", "✏️ Isi ke kotak di bawah",
                                                           (("m", entry["id"]),), "kecil") + "</div>"
            parts.append(f'<div class="m {entry["who"]}">{text}{rows}</div>')
        draft = session.state.get("drafts", {}).get(key, "")
        parts.append(f'<form id="kotak" class="kirim" method="post" action="/m/{key}/kirim">'
                     f'{_hidden("c", session.csrf)}<textarea name="teks" placeholder="Ketik perintah atau isi '
                     f'form…">{_e(draft)}</textarea><button type="submit" class="utama">Kirim</button></form>'
                     + (RECORD_PART if self.voice else ''))
        caption = PAGE_CAPTIONS.get(key, "")
        parts.append(f'<form class="unggah" method="post" action="/m/{key}/unggah" enctype="multipart/form-data">'
                     f'{_hidden("c", session.csrf)}<input type="file" name="berkas" '
                     f'accept="image/jpeg,image/png,application/pdf,.docx,.xlsx,.csv,.txt,audio/*,video/*" required>'
                     f'<input name="keterangan" list="keterangan" value="{_e(caption)}" '
                     f'placeholder="Keterangan, mis. catat barang masuk"><datalist id="keterangan">'
                     + "".join(f'<option value="{_e(option)}">' for option in CAPTIONS)
                     + '</datalist><button type="submit">📎 Kirim berkas</button></form>'
                     '<p class="cat">Foto JPG/PNG, PDF, Word, Excel, CSV, teks, atau suara, paling besar 20 MB; video sampai 150 MB '
                     '(🎬 diringkas ke Pengetahuan). Dibaca di '
                     'server sendiri, '
                     'sama seperti dikirim lewat Telegram.'
                     + (' Foto tanpa keterangan: bot menebak jenisnya (surat jalan, nota, PO, bukti transfer) '
                        'bila pengenal jenis foto sudah dinyalakan.' if key == CHAT else '') + '</p>')
        if page.entries:
            parts.append('<div class="aksi atas">'
                         + self._button(session, f"/m/{key}/bersih", "🧹 Bersihkan hasil", (), "kecil") + "</div>")
        return "".join(parts)

    @staticmethod
    def _button(session, action, label, fields=(), css=""):
        hidden = _hidden("c", session.csrf) + "".join(_hidden(name, value) for name, value in fields)
        return (f'<form method="post" action="{action}">{hidden}'
                f'<button type="submit" class="{css}">{_e(label)}</button></form>')

    # ---- Sign-in and small pages ----
    @staticmethod
    def _cookie(headers):
        cookie = SimpleCookie()
        try:
            cookie.load(headers.get("cookie", ""))
        except Exception:
            return None
        return cookie[COOKIE].value if COOKIE in cookie else None

    @staticmethod
    def _redirect(location, headers=()):
        return Response(303, b"", headers=(("Location", location),) + tuple(headers))

    @staticmethod
    def _missing():
        return Response(404, _document(TITLE, '<div class="tengah">Halaman tidak ada. <a href="/">Kembali</a></div>'))

    @staticmethod
    def _signed_out(problem=None, username="", status=200):
        note = f'<div class="salah">{_e(problem)}</div>' if problem else ""
        return Response(status, _document("Masuk", (
            '<div class="tengah"><h2>Masuk ke AIOS</h2>' + note
            + '<form method="post" action="/masuk"><label for="u">Nama pengguna</label>'
            f'<input id="u" name="u" value="{_e(username)}" autocomplete="username" autocapitalize="none" '
            'required><label for="p">Kata sandi</label><input id="p" name="p" type="password" '
            'autocomplete="current-password" required><button type="submit">Masuk</button></form>'
            '<p class="cat">Belum punya akun atau lupa kata sandi? Minta Owner memberi kata sandi sementara. '
            'Owner: ketik <b>web</b> di bot AIOS untuk tautan masuk.</p></div>')))

    @staticmethod
    def _session_cookie(session):
        return ("Set-Cookie", f"{COOKIE}={session.sid}; Path=/; Max-Age={SESSION_SECONDS}; Secure; HttpOnly; "
                              "SameSite=Lax")

    async def _password_sign_in(self, username, password):
        session, problem = await asyncio.to_thread(self.login.login, username[:64], password[:256])
        if session is None:
            return self._signed_out(problem, username[:64], 403)
        return self._redirect(ACCOUNT if session.must_change else "/", (self._session_cookie(session),))

    # ---- Akun saya and Pengguna web ----
    async def _account_page(self, session, problem=None, username=None):
        account = await asyncio.to_thread(self.login.account, session.user_id)
        notice = session.state.pop("notice", None)
        name = username if username is not None else (account[0] if account else "")
        ask_current = account is not None and not session.must_change and session.stored
        content = "<h1>🔑 Akun saya</h1>"
        if session.must_change:
            content += ('<div class="baik">Pilih nama pengguna dan kata sandi Anda sendiri dulu. Setelah itu '
                        'masuk ke AIOS cukup dengan keduanya.</div>')
        if notice:
            content += f'<div class="baik">{_e(notice)}</div>'
        if problem:
            content += f'<div class="salah">{_e(problem)}</div>'
        content += (f'<p class="cat">{_e(session.name)} · {_e(ROLE_LABELS.get(session.role, session.role))}</p>'
                    f'<form class="isian" method="post" action="{ACCOUNT}">{_hidden("c", session.csrf)}'
                    f'<label for="u">Nama pengguna</label><input id="u" name="u" value="{_e(name)}" '
                    'autocomplete="username" autocapitalize="none" required>'
                    + ('<label for="s">Kata sandi sekarang</label><input id="s" name="s" type="password" '
                       'autocomplete="current-password" required>' if ask_current else "")
                    + '<label for="b">Kata sandi baru</label><input id="b" name="b" type="password" '
                    'autocomplete="new-password" required><label for="b2">Ulangi kata sandi baru</label>'
                    '<input id="b2" name="b2" type="password" autocomplete="new-password" required>'
                    '<p class="cat">Paling sedikit 8 huruf/angka, campuran huruf dan angka. Nama pengguna: huruf '
                    'kecil, angka, titik atau minus.</p><button type="submit" class="utama">💾 Simpan</button></form>')
        return self._layout(session, "Akun saya", content, ACCOUNT)

    async def _save_account(self, session, form):
        value = lambda name: (form.get(name) or [""])[0][:256]
        fresh, problem = await asyncio.to_thread(self.login.set_own, session, value("u")[:64], value("s"),
                                                 value("b"), value("b2"))
        if fresh is None:
            return Response(400, await self._account_page(session, problem, value("u")[:64]))
        fresh.state["notice"] = SAVED
        return self._redirect(ACCOUNT, (self._session_cookie(fresh),))

    async def _people_page(self, session):
        people = await asyncio.to_thread(self.login.people, session)
        given = session.state.pop("given", None)
        problem = session.state.pop("problem", None)
        notice = session.state.pop("notice", None)
        content = "<h1>👥 Pengguna web</h1>"
        if notice:
            content += f'<div class="baik">{_e(notice)}</div>'
        if given:
            name, username, password = given
            content += (f'<div class="baik">Kata sandi sementara untuk <b>{_e(name)}</b> (nama pengguna '
                        f'<b>{_e(username)}</b>):<div class="sandi">{_e(password)}</div>Berikan langsung kepada '
                        'orangnya. Hanya tampil sekali; saat masuk pertama ia memilih kata sandinya sendiri.</div>')
        if problem:
            content += f'<div class="salah">{_e(problem)}</div>'
        rows = ""
        for user_id, role, name, username in people:
            if role == "Owner":
                action = f'<a href="{ACCOUNT}">Ganti di Akun saya</a>'
            else:
                action = (f'<form method="post" action="{PEOPLE}">{_hidden("c", session.csrf)}'
                          f'{_hidden("id", user_id)}<input name="u" value="{_e(username or "")}" '
                          'placeholder="nama pengguna" autocapitalize="none" required>'
                          '<button type="submit" class="kecil">Beri kata sandi sementara</button></form>')
                if self.members is not None:
                    action += (f'<form method="post" action="{PEOPLE}/cabut">{_hidden("c", session.csrf)}'
                               f'{_hidden("id", user_id)}<label class="cat"><input type="checkbox" name="yakin" '
                               'value="1"> yakin</label><button type="submit" class="kecil">Cabut akses</button>'
                               '</form>')
            rows += (f"<tr><td>{_e(name)}</td><td>{_e(role)}</td><td>{_e(username or '—')}</td>"
                     f"<td>{action}</td></tr>")
        if not rows:
            rows = '<tr><td colspan="4">Belum ada orang.</td></tr>'
        content += ('<p class="cat">Admin dan Karyawan masuk ke web dengan nama pengguna dan kata sandi. Beri '
                    'kata sandi sementara di sini; kata sandi lama dan semua sesinya langsung tidak berlaku. '
                    'Cabut akses: orang itu langsung keluar dari web.</p>'
                    '<div class="kotak"><table><thead><tr><th>Nama</th><th>Peran</th><th>Nama pengguna</th>'
                    f'<th>Kata sandi dan akses</th></tr></thead><tbody>{rows}</tbody></table></div>')
        if self.members is not None:
            content += ('<h2>➕ Tambah orang</h2><p class="cat">Untuk Admin atau Karyawan baru, tanpa perlu '
                        'Telegram. Setelah Simpan, kata sandi sementaranya tampil sekali di atas.</p>'
                        f'<form method="post" action="{PEOPLE}/tambah">{_hidden("c", session.csrf)}'
                        '<div class="kolom"><div><label for="nama">Nama</label><input id="nama" name="nama" '
                        'required></div><div><label for="peran">Peran</label><select id="peran" name="peran">'
                        '<option value="karyawan">Karyawan (hanya Stok)</option><option value="admin">Admin'
                        '</option></select></div><div><label for="u">Nama pengguna</label><input id="u" name="u" '
                        'autocapitalize="none" required></div></div><button type="submit" class="utama">'
                        '💾 Simpan</button></form>')
        return self._layout(session, "Pengguna web", content, PEOPLE)

    async def _add_person(self, session, form):
        """W4: the Owner adds an Admin or Karyawan who has no Telegram, with a temporary password."""
        value = lambda name: (form.get(name) or [""])[0]
        user_id, problem = await asyncio.to_thread(self.members.add_web_person, session.user_id,
                                                   value("nama")[:80], value("peran"))
        if user_id is None:
            session.state["problem"] = problem
            return self._redirect(PEOPLE)
        return await self._give_password(session, {"id": [str(user_id)], "u": [value("u")]})

    async def _revoke(self, session, form):
        value = lambda name: (form.get(name) or [""])[0]
        user_id = int(value("id")) if value("id").isdigit() and len(value("id")) < 20 else 0
        if not value("yakin"):
            session.state["problem"] = "Centang kotak yakin dulu untuk mencabut akses."
            return self._redirect(PEOPLE)
        name = next((row[2] for row in await asyncio.to_thread(self.login.people, session) if row[0] == user_id), "")
        problem = await asyncio.to_thread(self.members.revoke, session.user_id, user_id)
        session.state["problem" if problem else "notice"] = problem or f"Akses {name} sudah dicabut."
        return self._redirect(PEOPLE)

    async def _give_password(self, session, form):
        value = lambda name: (form.get(name) or [""])[0]
        user_id = int(value("id")) if value("id").isdigit() and len(value("id")) < 20 else 0
        password, problem = await asyncio.to_thread(self.login.give_password, session, user_id, value("u")[:64])
        if password is None:
            session.state["problem"] = problem
        else:
            name = next((row[2] for row in await asyncio.to_thread(self.login.people, session)
                         if row[0] == user_id), "")
            session.state["given"] = (name, value("u").strip().casefold(), password)
        return self._redirect(PEOPLE)

    @staticmethod
    def _sign_in_page(token):
        # A button, not an automatic sign-in: link previews and scanners open GET links too.
        return Response(200, _document(TITLE, '<div class="tengah"><h2>Masuk ke AIOS</h2>'
                                              '<form method="post" action="/masuk">' + _hidden("t", token)
                                       + '<button type="submit">Masuk</button></form></div>'))

    async def _sign_in(self, token):
        session = await asyncio.to_thread(self.login.redeem, token)
        if session is None:
            return Response(403, _document(TITLE, '<div class="tengah"><h2>Tautan tidak berlaku</h2><p>Tautan '
                                                  'sudah dipakai atau lewat 10 menit. Ketik <b>web</b> lagi di '
                                                  'bot untuk tautan baru.</p></div>'))
        return self._redirect(ACCOUNT if session.must_change else "/", (self._session_cookie(session),))

    def _file(self, session, key, file_id):
        found = self._page(session, key).files.get(file_id) if self._known(key, session) else None
        if found is None:
            return Response(404, _document(TITLE, '<div class="tengah">Berkas sudah tidak ada. '
                                                  '<a href="/">Kembali</a></div>'))
        filename, data = found
        kind = ("application/pdf" if filename.lower().endswith(".pdf") else "image/jpeg"
                if filename.lower().endswith(".jpg")
                else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                if filename.lower().endswith(".xlsx") else "application/octet-stream")
        return Response(200, data, kind, (("Content-Disposition", f"attachment; filename*=UTF-8''{quote(filename)}"),))
