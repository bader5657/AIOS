# 🎬 Memahami video (I6)

Bagian Blueprint: Universal Ingestion, **Video**. Peta AIOS: **I6**. Disetujui Owner 2026-12-22 ("Setuju,
kerjakan I6 dulu").

Owner mengirim **berkas video** (📎 di web, di 💬 Ketik atau 📚 Pengetahuan). AIOS:

1. mengambil **suara** video itu dan menuliskan ucapannya di server ini (Whisper, sama dengan Perintah suara I3);
2. meminta **AI lokal** merangkum pengetahuannya: judul, ringkasan, poin. Aturannya sama dengan 🔗 Baca link
   (I5): tanpa nama narasumber, pembicara, produsen, atau merek, tanpa promosi;
3. menampilkan ringkasan dengan tombol **✅ Simpan ke Pengetahuan** dan **🗑️ Buang**.

Yang disimpan hanya pengetahuannya dan nama berkas videonya; kata-kata asli video tidak disimpan.

## Aturan

- Hanya Owner. Semua diproses di server ini; **tidak ada yang dikirim ke Claude** ("Semua AI lokal saja").
- Video paling lama **30 menit** dan paling besar **150 MB**; format .mp4, .mov, .webm, .mkv (juga .m4v, .3gp,
  .avi).
- Satu video sekaligus. Prosesnya di latar belakang: jawaban pertama "🎬 Video diterima …" langsung muncul,
  halaman web dimuat ulang sendiri, ringkasan muncul saat siap (perkiraan 10–30 menit untuk video 10–30 menit).
- Yang dipahami hanya **suara orang berbicara**, bukan gambar atau tulisan di layar. Video panjang diringkas
  per bagian (paling banyak 4 bagian, sekitar 32 ribu huruf ucapan pertama).
- Link YouTube tetap lewat 🔗 Baca link (dari server hanya judulnya terbaca). Untuk isi lengkapnya: unduh videonya,
  lalu kirim berkasnya.
- Rekaman 🎤 Rekam suara dan berkas suara (.m4a, .mp3, .ogg) tetap menjadi perintah suara (I3), bukan video.

Kode: `core/app/video_reader.py`, `core/app/link_reader.py` (`from_video`), `core/adapters/whisper_voice.py`
(`video`), `core/adapters/telegram/video_reader.py`, web `core/adapters/web/server.py` (`video_kind`, unggahan
sampai 150 MB dibaca tanpa menyalin berulang).

## Setelan

`AIOS_VIDEO_ENABLED=1`, dengan syarat yang sudah menyala: 🔗 Baca link (`AIOS_LINK_ENABLED=1`), model Whisper
Perintah suara (`AIOS_VOICE_MODEL_DIR`), dan AI lokal (`AIOS_BRAIN_ENABLED=1`). Pilihan: `AIOS_VIDEO_THREADS`
(bawaan sama dengan `AIOS_VOICE_THREADS`, atau 2). Tanpa migrasi.

## Status

| Kode | Isi | Status |
|---|---|---|
| I6-a | Berkas video → suara ditulis di server → diringkas AI lokal → ✅ Simpan / 🗑️ Buang | selesai 2026-12-22 (PR #575; V1–V2 `Video reader: enabled (AI lokal)`; V3 lulus: Owner "Ya sesuai, ringkasan video tersimpan") |

## Pasang (Owner, di `aios-prod-01` sebagai `aiosadmin`)

V1 (ambil kode dan jalankan ulang):

```bash
cd /opt/aios-src && git fetch origin main && git merge --ff-only origin/main && [ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] && echo "KODE OK" && sudo systemctl restart aios && sleep 15 && systemctl is-active aios
```

Hasil: `KODE OK` dan `active`.

V2 (nyalakan, oleh Owner; cadangan `runtime.env` dulu):

```bash
F=/opt/aios/runtime/config/runtime.env && sudo cp -p "$F" "$F.bak-video" && (sudo grep -q "^AIOS_VIDEO_ENABLED=" "$F" || echo "AIOS_VIDEO_ENABLED=1" | sudo tee -a "$F" >/dev/null) && sudo systemctl restart aios && sleep 15 && systemctl is-active aios && sudo journalctl -u aios -n 80 --no-pager | grep "Video reader"
```

Hasil: `active` dan `Video reader: enabled (AI lokal)`.

V3 (uji): di web 💬 Ketik, 📎 kirim video tutorial pendek (1–5 menit, ada orang berbicara). Langsung muncul
"🎬 Video diterima …"; beberapa menit kemudian ringkasan dengan ✅ / 🗑️. Tekan ✅: "📚 Disimpan ke Pengetahuan:
P-… (dari video …)".

Bila unggahan video besar gagal sebelum "🎬 Video diterima" muncul, coba video yang lebih kecil dulu; batas waktu
unggah dari pintu web (Traefik milik n8n) tidak diubah AIOS.
