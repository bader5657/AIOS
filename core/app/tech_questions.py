"""Tanya teknis (rencana CT5, Owner 2026-12-22: "Untuk ct4 sampe i3-b saya ok"; docs/business/cto.md).

The Owner asks about the server in plain words through 💬 Ketik ("kenapa bot tadi lambat?", "backup semalam
aman?"). The answer is written by the local AI from the summary the health check writes every 10 minutes
(core/app/tech_status.py): counts, times and names only, no secrets. Nothing is changed; when something has to be
done on the server, the answer says to ask for the box, never a command to type.
"""
from datetime import datetime, timedelta, timezone
import re

from core.app import tech_status

WIB = timezone(timedelta(hours=7))
LEAD = "🛠️ Teknis (dari pemeriksaan server, tidak mengubah apa pun):\n"
FACTS_LEAD = "\n\n📊 Keadaan server:\n"
NO_SUMMARY = ("🛠️ Ringkasan pemeriksaan server belum terbaca, jadi pertanyaan teknis belum bisa dijawab. "
              "Lihat 🛠️ Teknis di web; bila tetap kosong, minta panduan.")
THINGS = re.compile(
    r"\b(?:server|bot|backup|disk|memori|ram|database|basis data|migrasi|pembaruan server|update server|"
    r"nyala ulang|restart|reboot|teknis|ollama|ai lokal|web|versi kode|error|eror|kesalahan bot)\b")
ASKING = re.compile(
    r"\b(?:kenapa|mengapa|apakah|apa|gimana|bagaimana|kok|sehat|aman|lambat|lemot|lelet|mati|error|eror|gagal|"
    r"penuh|berapa|kapan|jalan|berjalan|normal|bermasalah|masalah)\b|\?")
INSTRUCTIONS = (
    "Kamu staf ahli teknis (CTO) untuk pemilik usaha kecil yang awam teknologi. Jawab pertanyaannya tentang "
    "server AIOS hanya dari KEADAAN SERVER di bawah (hasil pemeriksaan otomatis tiap 10 menit). Bahasa "
    "Indonesia sederhana, tanpa istilah teknis yang sulit, paling banyak 5 kalimat. Bila KEADAAN SERVER tidak "
    "memuat jawabannya, katakan jujur bahwa itu tidak tercatat. Bila perlu tindakan di server, katakan apa "
    "yang terjadi dan sarankan meminta kotak panduan; JANGAN menulis perintah, kata sandi, atau alamat. Jangan "
    "menjanjikan atau mengaku sudah mengubah apa pun. Jawab hanya JSON: {\"saran\": \"...\"}\n\n"
    "KEADAAN SERVER:\n")


def is_question(sentence):
    """A question about the server: a technical thing and a question or problem word."""
    text = " ".join(str(sentence or "").casefold().split())
    return bool(THINGS.search(text) and ASKING.search(text))


def facts(data, now=None):
    """Lines of the summary for the local AI and for the Owner to see: one per row, then the advice."""
    if not data:
        return []
    now = now or datetime.now(WIB)
    lines = [f"{row.lamp} {row.label}: {row.text}" for row in tech_status.rows(data, now)]
    tips = tech_status.advice(data)
    if tips:
        lines.append("Saran pemeriksaan: " + " ".join(tips))
    return lines


def instructions(lines):
    return INSTRUCTIONS + "\n".join(lines)
