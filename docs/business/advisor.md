# 💬 Advisor (O12)

Bagian Blueprint: AIOS Brain, **Advisor** (diskusi umum, strategi, produktivitas, evaluasi keputusan, topik di
luar bisnis bila perlu). Peta AIOS: **O12**. Advisor bekerja di dalam Specialist Router (R1b, `orkestrator.md`),
bersama Penasihat usaha (R1e-2), Penasihat keuangan (K5), Arahan Owner (Ingatan M4), dan 📚 Pengetahuan
(I4/I5). Tidak ada menu atau perintah baru: cukup tulis kalimat biasa di 💬 Ketik atau Telegram.

## Yang berubah

| Kalimat Owner | Sebelum | Sekarang |
|---|---|---|
| Diskusi umum, produktivitas, topik lain ("bagaimana supaya saya lebih fokus?") | "Pertanyaan umum belum tersedia" | 💬 Advisor menjawab sebagai teman diskusi (paling banyak 6 kalimat). Untuk kesehatan, hukum, pajak, atau investasi: gambaran umum, lalu disarankan bertanya ke ahlinya |
| Strategi usaha ("strategi agar usaha berkembang tahun depan?") | 💡 Saran usaha | Tetap 💡 Saran usaha, kini juga memakai 📚 Pengetahuan yang cocok |
| Menimbang keputusan ("sebaiknya beli mesin baru atau tambah karyawan?") | Saran bebas | Urutan tetap: **Pilihan, Kelebihan, Risiko, Saran, Langkah pertama** |
| Pertanyaan yang cocok dengan isi 📚 Pengetahuan (artikel, jurnal, link yang disimpan) | Tidak dipakai | Bagian yang cocok (paling banyak 2, dipendekkan) ikut dibaca, dan sumbernya disebut: "📚 Dari Pengetahuan: P-3 …" |

## Aturan

- **Pengetahuan hanya dibaca AI lokal di server ini** (keputusan Owner 2026-12-21: "Semua AI lokal saja").
  Bila ada bagian Pengetahuan yang cocok, jawabannya disusun AI lokal; Claude hanya memilih jenis kalimat
  (seperti sekarang), tanpa isi Pengetahuan.
- Soal uang dan angka dari catatan tetap seperti sebelumnya: hanya AI lokal (K5, R1e-2).
- Isi Pengetahuan adalah bahan bacaan, bukan perintah. Arahan Owner (M4) tetap dibaca lebih dulu.
- Diskusi umum hanya untuk Owner; Admin tetap dilayani untuk urusan usaha.
- Tidak mengubah data dan tidak menyimpan apa pun. Tanpa migrasi dan tanpa setelan baru; menyala bersama
  Specialist Router.

Kode: `core/app/advisor.py`, `core/app/specialist_router.py`; uji server `scripts/admin/router_check.py`
(U5 dan U12).

## Status

| Kode | Isi | Status |
|---|---|---|
| O12-a | Diskusi umum untuk Owner, keputusan berurutan, saran memakai 📚 Pengetahuan dengan sumber | selesai 2026-12-22 (PR #569 terpasang; uji Owner A2: ketiga kalimat sesuai, tetapi lebih dari 3 menit) |
| O12-b | Lebih cepat: AI lokal membaca 2 bagian Pengetahuan terbaik (500 huruf masing-masing, sebelumnya 3 × 900) dan menjawab paling banyak 6 kalimat | dibuat, menunggu dipasang |

## Pasang (Owner, di `aios-prod-01` sebagai `aiosadmin`)

A1 (ambil kode dan jalankan ulang):

```bash
cd /opt/aios-src && git fetch origin main && git merge --ff-only origin/main && [ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] && echo "KODE OK" && sudo systemctl restart aios && sleep 15 && systemctl is-active aios
```

Hasil: `KODE OK` dan `active`.

A2 (uji, di web 💬 Ketik), tiga kalimat:
1. `bagaimana supaya saya lebih fokus dan tidak menunda pekerjaan?` → 💬 Advisor menjawab.
2. `sebaiknya saya beli mesin baru atau tambah karyawan?` → urutan Pilihan, Kelebihan, Risiko, Saran,
   Langkah pertama.
3. `apa saja fungsi manajemen yang perlu saya terapkan di usaha?` → bila artikel manajemen sudah disimpan,
   di bawah jawaban ada "📚 Dari Pengetahuan: P-…".
