# 🎬 AIOS Media: PRD (rancangan produk)

Status: **draf untuk dibaca Owner, belum disetujui** (disusun 2026-12-26 dari diskusi Owner 2026-12-23 sampai
2026-12-26). Belum ada kode, migrasi, atau perubahan server. Dokumen lama `media_youtube.md` (MD1–MD7) tidak
diubah; PRD ini menggantikan usulan tahapnya bila disetujui.

## 1. Tujuan

Kata Owner (dipegang sebagai ukuran keberhasilan):

- "Tujuan dari buat sistem adalah agar saya kerja tidak terus menjadi operator, karena saya sambil kerja."
- "Semuanya saya ingin otomatis yang menjalankan ai. Saya hanya mengontrol dan acc saja."
- "bagaimana saya bekerja lebih sedikit, kerja se efektif dan se efisien mungkin, memanfaatkan yang ada, dengan
  biaya rendah tapi hasil maksimal tidak ai slop, bisa memahami kontek dengan baik."
- "Fokus untuk bisa digunakan dan bisa upload dulu, barangkali bisa menutup pengeluaran, dengan harapan nya bisa
  monetisasi."
- "Buat ai bisa membaca sendiri vidio sudah layak atau tidak diposting, dengan membuat pengontrol sebagai sudut
  pandang viewer."
- "Tetap integrasi dengan aios yang sudah saya bangun, jangan rubah file lama, jika memang ada rancangan baru kita
  buat sebagai dibawah rancangan lama."
- "Jika memang meminta akses penuh boleh saja, asal tidak membaca data bisnis."

Ukuran keberhasilan:

| Ukuran | Target |
|---|---|
| Waktu Owner per video | ± 5–10 menit (baca naskah, tonton cepat hasil akhir) |
| Biaya AI per video 10 menit | diukur di Video Uji 1; perkiraan Rp 18–33 rb (bagian 10) |
| Video ditolak pemeriksa sebelum sampai ke Owner | semua video yang terasa cetakan, membosankan, atau melanggar aturan YouTube |
| Kepatuhan monetisasi | tidak ada video yang masuk tiga golongan "tidak dibayar" YouTube (bagian 11) |

## 2. Ruang lingkup

Masuk:

- **2 kanal YouTube** di luar usaha: **edukasi** dan **hiburan/cerita**, bahasa Indonesia, video panjang
  **± 10 menit**.
- Video dibuat **AI penuh**: naskah, suara narasi, **ilustrasi kartun dan animasi** (bukan orang atau rekaman yang
  tampak nyata), video stok gratis bila cocok.
- Unggah dan jadwal otomatis ke YouTube setelah Owner ✅.
- Dari video panjang dipotong **klip tegak** untuk **TikTok, Instagram, Facebook** lewat Buffer yang sudah berjalan
  (KT4; paket gratis 3 akun = tepat tiga media ini). **YouTube Shorts** diunggah langsung lewat API YouTube
  (tahap MP6), bukan lewat Buffer, supaya tidak butuh akun Buffer keempat.
- Laman sendiri di subdomain **`media.<domain>`** dengan 5 halaman (disetujui Owner 2026-12-26: "Untuk halaman saya
  setujui sesuai dengan harapan saya").

Tidak masuk (sekarang):

- Orang atau pemandangan realistis buatan AI video (Veo, Kling, Higgsfield): mahal; bisa jadi tambahan nanti.
- Foto seseorang diubah jadi kartun: butuh AI gambar; tambahan nanti, hanya foto Owner atau yang sudah memberi izin.
- Membalas komentar otomatis tanpa ✅ Owner.
- Data usaha (penjualan, uang, pelanggan, stok) dalam bentuk apa pun.

## 3. Kesesuaian dengan rancangan lama

| Rancangan lama | Bagaimana PRD ini menyesuaikan |
|---|---|
| Blueprint `AIOS_ARCHITECTURE_v1.md`, Long-Term Direction: "menghasilkan konten otomatis", "mendukung banyak bisnis" | AIOS Media adalah bagian dari arah ini. **Blueprint tidak diubah** (terkunci SHA). |
| Blueprint: satu antarmuka, satu Otak | Satu server, satu program, satu login. Media hanya punya **pintu masuk sendiri** (subdomain) dengan menu sendiri, supaya menu admin usaha tidak bertambah. |
| Core Platform: satu program `aios.service`, satu penerima Telegram, tanpa antrean atau pekerja tambahan tanpa keputusan Owner | Pekerjaan berat (render) berjalan sebagai **proses anak** dari program yang sama, satu per satu, pada jam malam (bagian 9). Tidak ada layanan, antrean, atau pekerja baru. |
| Intelligence: AI lokal dulu; AI berbayar dari luar harus disetujui Owner dengan 6 hal | Gemini dan Pixabay diajukan dengan 6 hal itu (bagian 7.2). Claude sudah disetujui Owner sejak 2026-12-11. |
| Aturan data: angka uang, rekening, Pengetahuan tidak pernah ke AI luar | Media memakai **akses database sendiri** yang tidak bisa membaca data usaha (bagian 8). |
| Keputusan dan perubahan data hanya setelah Owner ✅ (Arahan A5, Penentu Keputusan) | Cek 1 (naskah) dan cek 2 (video jadi); tidak ada unggahan tanpa ✅ (bagian 5). |
| Versi 0.2.0 hanya diubah dengan izin Owner (GD-005) | PRD ini tidak mengubah versi. |

Catatan lama yang diperbarui saat PRD disetujui (Owner 2026-12-26: "bisa diganti datanya yang sekarang"): server
sekarang **KVM 4** (4 CPU, 16 GB RAM, 200 GB disk), bukan "KVM2 / 2 CPU / 8 GB" seperti di catatan Intelligence
tahap awal. Catatan tahap lama tidak diubah (riwayat); data baru dicatat di `docs/operations/isi_server.md`.

## 4. Tampilan

### 4.1 Subdomain `media.<domain>` (gratis)

Dicek 2026-12-26 (hanya melihat): web AIOS sudah memakai subdomain `aios.` di domain milik Owner yang mengarah ke
server KVM 4. Subdomain baru di domain yang sama **gratis**, tanpa beli domain atau paket.

Teknisnya:

| Langkah | Siapa | Isi |
|---|---|---|
| S1 DNS | Owner di hPanel (atau Claude lewat Hostinger dengan izin Owner) | Tambah catatan **A** bernama `media` yang mengarah ke alamat IP server yang sama dengan `aios`. TTL 300. Berlaku 5–30 menit. |
| S2 Pintu web | kode (PR) + Owner menjalankan | `deploy/web/docker-compose.yml`: aturan Traefik menjadi ``Host(`${AIOS_WEB_HOST}`) || Host(`${AIOS_MEDIA_HOST}`)``. Sertifikat HTTPS Let's Encrypt dibuat otomatis oleh Traefik (gratis). Owner: `docker compose up -d` di folder itu. |
| S3 AIOS | kode (PR) | Pengaturan baru `AIOS_MEDIA_HOST=media.<domain>` di `runtime.env`. Server web membaca nama alamat yang dibuka: `media.` hanya menampilkan 5 halaman Media; `aios.` tetap seperti sekarang. Halaman Media di `aios.` tidak ditampilkan. |
| S4 Login | kode | Akun dan cara login sama (Owner). Kuki login berlaku per alamat, jadi login sekali di `media.`. Hanya **Owner** yang boleh masuk ke Media. |
| S5 Cek | Owner | Buka `https://media.<domain>`: gembok HTTPS ada, halaman masuk muncul, setelah masuk hanya 5 menu Media. |

Keamanan tetap sama dengan web sekarang: aturan CSP `script-src 'self'`, hanya HTTPS, tanpa skrip dari luar.

### 4.2 Lima halaman (disetujui Owner)

| Halaman | Isi |
|---|---|
| ✅ **Menunggu Anda** (utama) | Naskah baru (✅ Setuju / ✏️ Minta ubah / 🎤 Tambah sudut pandang / ❌ Buang / 📄 Baca lengkap); video jadi dengan nilai dan catatan pemeriksa (✅ Jadwalkan / ▶ Tonton / ✏️ Minta ubah / ❌ Buang); pilihan ide minggu depan |
| 🎬 **Video** | Semua video dengan garis tahap (hijau selesai, kuning dikerjakan, merah gagal) dan keadaannya; saringan per kanal dan "bermasalah" |
| 📺 **Kanal** | Profil 2 kanal: tema, gaya bahasa dan suara, jadwal tayang, klip ke media lain; ubah dengan ketik atau 🎤 |
| 📊 **Laporan** | Penonton, pelanggan baru, jam tayang menuju syarat monetisasi (dari YouTube Analytics API), **biaya AI bulan ini vs batas**, video terbaik, saran Analis Kanal (✅ Terapkan / Abaikan), rincian biaya per video |
| ⚙️ **Pengaturan** | Batas biaya per bulan, jumlah video per minggu, panjang video, sakelar cek 1 dan cek 2, jeda semua, kabar Telegram, jam merakit |

Tampilan mengikuti gaya web AIOS (warna, tombol, tampilan HP). Gambaran disetujui dari gambar contoh 2026-12-26.

### 4.3 Alur harian Owner

1. Telegram memberi kabar (hanya kabar, aturan lama): "2 naskah menunggu ✅".
2. Owner membuka tautan di HP → **Menunggu Anda**.
3. Baca atau tonton → tekan ✅. Sisanya dikerjakan AI.

Cek 1 bisa dimatikan setelah hasil dipercaya; Owner lalu cukup sekali di akhir (Owner: "kamu bisa melakukannya
sekali atau 2 kali dalam mengeceknya").

## 5. Alur produksi satu video

```
ide → naskah → [cek 1 Owner] → suara → gambar & animasi → rakit → pemeriksa penonton → [cek 2 Owner]
    → unggah terjadwal → klip tegak → Buffer (TikTok, IG, FB, Shorts) → laporan
```

| Tahap | Agen | Skill / alat | AI | Hasil |
|---|---|---|---|---|
| 1 Ide | Pencari Ide | `yt-viral`, `yt-plan`, profil kanal | Claude + YouTube Data API (baca publik) | 3–5 ide per kanal per minggu. `yt-viral` butuh data: daftar 5–10 kanal pembanding per tema (diisi Owner atau diusulkan AI lalu ✅), video publiknya dikumpulkan lewat API (minimal 4 video per kanal) menjadi `collected.json` |
| 2 Naskah | Penulis Naskah | `yt-script` (21 rumus pembuka, dinilai) | Claude Opus | Naskah ± 1.400–1.600 kata, bagian bertanda, saran sudut pandang Owner |
| 3 Cek 1 | Owner | halaman Menunggu Anda | — | ✅ / ✏️ / 🎤 sudut pandang / ❌ |
| 4 Judul & paket | Judul & Thumbnail | `yt-package`, `yt-seo`, `yt-chapters` | Claude | Judul + tulisan thumbnail sepasang, deskripsi, tag, bab |
| 5 Suara | Pengisi Suara | `media-suara` (buat sendiri) | Gemini TTS | Narasi .wav per bagian, suara sesuai profil kanal |
| 6 Rapikan suara | Penyunting | `yt-edit` (jeda kosong), Whisper lokal | lokal | Subtitle berwaktu (.srt), jeda dipotong |
| 7 Gambar & animasi | Animator | `media-animasi`, `media-tokoh` (buat sendiri) | Claude Opus 5.6 menulis kode | Adegan kartun, tulisan bergerak, peta, diagram; video stok Pixabay bila cocok |
| 8 Rakit | Perakit | ffmpeg + browser di server | lokal | MP4 1080p ± 10 menit, subtitle, musik latar bebas royalti, thumbnail |
| 9 Pemeriksa | Pemeriksa Penonton | `media-periksa` (buat sendiri) + pemeriksaan teknis ffmpeg | Gemini (menonton) + Claude (naskah) | Nilai 1–10 dan catatan; di bawah ambang → kembali ke tahap yang lemah, paling banyak 2 kali |
| 10 Cek 2 | Owner | halaman Menunggu Anda | — | ✅ Jadwalkan / ✏️ / ❌ |
| 11 Unggah | Pengunggah | API resmi YouTube | — | Video terjadwal, label "konten buatan AI" dipasang |
| 12 Klip | Pemotong Klip | `yt-shorts`, skill TikTok/IG/FB | Claude + ffmpeg | 3 klip tegak per video dengan keterangan per media → Buffer (TikTok, IG, FB) dan Shorts lewat API YouTube (setelah ✅, bisa ikut cek 2) |
| 13 Laporan | Analis Kanal | `yt-retention`, `yt-audit`, `yt-comment` | Claude | Laporan mingguan, saran, draf balasan komentar (Owner ✅) |

Pemeriksa Penonton menilai dari sudut pandang penonton: apakah 15 detik pertama membuat ingin menonton, apakah ada
bagian lambat, apakah suara jelas, apakah gambar sesuai ucapan, apakah terasa seperti cetakan (aturan YouTube),
apakah judul dan thumbnail jujur, dan apakah video ini terlalu mirip dengan 10 video terakhir kanal itu. Pemeriksaan teknis ffmpeg: kekerasan suara (loudnorm), jeda sunyi (silencedetect),
layar hitam (blackdetect), panjang, ukuran.

## 6. Agen dan skill

### 6.1 Skill YouTube (diambil, MIT)

Dari `github.com/Jakeschincariol/youtube-agent-skill` (MIT, 11 skill, alat Python tanpa paket tambahan, tanpa
internet). Ditemukan dari video TikTok yang dikirim Owner 2026-12-26. Semua dipakai (Owner: "untuk yt edit
masukkan saja tidak papa").

| Skill | Dipakai oleh |
|---|---|
| `yt-script` | Penulis Naskah |
| `yt-package` | Judul & Thumbnail |
| `yt-seo` | Judul & Thumbnail |
| `yt-chapters` | Judul & Thumbnail |
| `yt-edit` | Penyunting (jeda kosong narasi) |
| `yt-shorts` | Pemotong Klip |
| `yt-plan` | Pengarah Media |
| `yt-viral` | Pencari Ide |
| `yt-retention` | Analis Kanal |
| `yt-comment` | Analis Kanal (draf balasan, Owner ✅) |
| `yt-audit` | Analis Kanal (laporan bulanan) |

Penyesuaian: rumus dan contoh diterjemahkan dan disesuaikan ke **bahasa Indonesia** dan aturan YouTube 2026; berkas
lisensi MIT dan nama pembuatnya tetap ikut. Berkas `templates/voice.md` menjadi **"suara kanal"** per kanal, dibaca
semua skill di semua media.

### 6.2 Skill media lain (buat sendiri, pola yang sama)

Owner 2026-12-26: "buat juga seperti itu untuk media lainya", "Cukup tiga itu".

| Media | Skill |
|---|---|
| TikTok | `tt-hook` (3 detik pertama), `tt-caption` (keterangan + tagar), `tt-trend`, `tt-plan`, `tt-comment`, `tt-audit` |
| Instagram | `ig-reels`, `ig-caption`, `ig-carousel`, `ig-plan`, `ig-comment`, `ig-audit` |
| Facebook | `fb-reels`, `fb-post`, `fb-plan`, `fb-comment`, `fb-audit` |

### 6.3 Skill pembuat video (buat sendiri)

| Skill | Isi |
|---|---|
| `media-animasi` | Aturan menulis kode animasi per adegan (ukuran 1920×1080 dan 1080×1920, gerak, tulisan, transisi), gaya per kanal |
| `media-tokoh` | Tokoh kartun tetap per kanal (bentuk, warna, ekspresi) supaya sama di setiap video |
| `media-suara` | Pilihan suara Gemini per kanal, cara membagi naskah per bagian, pengucapan kata sulit |
| `media-periksa` | Daftar nilai Pemeriksa Penonton dan ambang lolos |

### 6.4 Tempat skill

- Untuk Claude Code (membangun dan merapikan): `.claude/skills/<nama>/SKILL.md`, seperti skill `foto-produk` yang
  sudah ada.
- Untuk AIOS yang berjalan otomatis: isi skill yang sama dibaca kode Media dan dikirim ke Claude lewat API sebagai
  panduan kerja. Satu sumber, dua pemakai.

## 7. Layanan dan alat

### 7.1 Daftar

| Bagian | Layanan / alat | Bayar | Keterangan |
|---|---|---|---|
| Otak, naskah, kode animasi, judul | **Claude API** (sudah ada kunci) | per pakai | Opus terbaru (5.6) untuk naskah dan animasi; model murah untuk tugas kecil |
| Suara narasi | **Gemini TTS** (Google AI Studio) | per pakai, ada jatah gratis harian | ± Rp 2.300 per 10 menit sekarang, ± Rp 4.500 mulai Januari 2027 |
| Menonton video jadi | **Gemini** (Flash) | per pakai | ± Rp 1–3 rb per video |
| Video dan foto stok | **Pixabay API** | gratis | Boleh untuk usaha; tanpa orang dikenal atau merek |
| Merakit, subtitle, klip | **ffmpeg** | gratis | **Belum terpasang** di server (dicek Owner 2026-12-25); dipasang di tahap MP0 |
| Merender animasi | browser Chromium tanpa layar + ffmpeg di server | gratis | CPU saja, **tanpa kartu grafis** |
| Subtitle dan mencari klip | Whisper lokal (sudah ada) | gratis | — |
| Unggah dan Shorts | **YouTube Data API** | gratis | Perlu proyek Google Cloud dan izin akun kanal |
| Angka Laporan (penonton, pelanggan baru, jam tayang) | **YouTube Analytics API** | gratis | Izin baca analitik (`yt-analytics.readonly`) diminta bersama izin unggah |
| Klip ke media lain | **Buffer** (sudah ada) | paket gratis (3 akun) | TikTok, Instagram, Facebook. Penghubung Buffer sekarang hanya mengirim gambar; MP7 menambah unggah **video** (API video Buffer) |

Claude tidak bisa membuat suara atau gambar realistis (dicek 2026-12-26). Video iklan "realistis" yang ditonton Owner
dibuat dengan kode animasi atau AI video lain; yang kita pakai adalah kode animasi.

### 7.2 Persetujuan layanan baru (aturan Intelligence: 6 hal)

| Hal | Gemini | Pixabay |
|---|---|---|
| Kegunaan | Suara narasi, menonton video jadi | Video dan foto stok |
| Batas biaya | Ikut batas biaya Media per bulan (diisi Owner) | Gratis |
| Data yang dikirim | Naskah video dan video jadi milik kanal; **tidak ada data usaha** | Kata kunci pencarian |
| Kunci | `AIOS_GEMINI_API_KEY` di `runtime.env`, diketik Owner di server | `AIOS_PIXABAY_API_KEY`, sama |
| Jaringan keluar | API Google (generativelanguage) | `pixabay.com` |
| Bila gagal | Coba lagi pada putaran berikut; tetap gagal → kabar ke Owner, video berhenti di tahap itu | Pakai gambar animasi saja |

Owner menyetujui dua baris ini bersama PRD.

## 8. Data dan keamanan

- **Pemisahan data.** Database sama, tetapi Media memakai **kunci akses sendiri** (role `aios_media_runtime`, alamat
  `AIOS_MEDIA_DATABASE_URL`) yang hanya bisa membuka tabel Media. Penjualan, uang, pelanggan, stok, dan Pengetahuan
  tidak bisa dibaca. Ini cara menjaga pesan Owner "asal tidak membaca data bisnis".
- Tabel Media (migrasi baru, nomor berikut setelah yang terakhir): kanal, video beserta tahapnya, naskah, catatan
  pemeriksa, jadwal, biaya per pemanggilan AI, persetujuan Owner. Riwayat persetujuan hanya bisa ditambah.
- Berkas kerja di `/opt/aios/data/media/` (bukan folder dokumen usaha). Berkas besar (gambar adegan, suara, video)
  **dihapus otomatis 7 hari setelah tayang**; yang disimpan hanya naskah, thumbnail, dan catatan. Folder ini
  **tidak ikut backup malam** (database Media tetap ikut).
- Kunci (Claude, Gemini, Pixabay, YouTube, Buffer) hanya di `runtime.env`, diketik Owner, tidak pernah lewat chat.
- Izin YouTube memakai OAuth resmi Google; layar izin dipublikasikan supaya izin tidak habis setiap 7 hari.

## 9. Server dan kapasitas

- KVM 4: 4 CPU, 16 GB RAM, 200 GB disk. AI lokal (Ollama) dibatasi 10 GB RAM.
- Render berjalan **satu video sekali**, sebagai proses anak dari `aios.service`, pada **jam merakit** (bawaan
  22.00–05.00 WIB, bisa diubah di Pengaturan) supaya web dan AI lokal tetap ringan siang hari.
- **Pemicu jam merakit**: putaran waktu di dalam program yang sama (`app.create_task`), sama seperti putaran
  Saran bulanan K5b yang sudah berjalan (`core/adapters/telegram/main.py`). Tidak ada timer systemd, cron, atau
  layanan baru. Kontrak layanan Core (`stage-9.1.1`) mengecualikan penjadwal terpisah; putaran di dalam proses
  sudah dipakai fitur bisnis yang disetujui. **Owner menyetujui cara ini bersama PRD** (keputusan D1, bagian 13).
- Perkiraan waktu render video 10 menit: 15–40 menit (belum diuji; diukur di Video Uji 1).
- Aturan disk (Owner 2026-12-26: "bisa disesuaikan kembali"): Media berhenti membuat video baru bila disk kosong
  kurang dari **15% (± 30 GB)** dan memberi kabar. Pemantauan malam yang sudah ada tetap memberi peringatan di 85%
  terpakai.
- Tambahan di server (dipasang Owner, dipandu): `ffmpeg`, browser Chromium tanpa layar, huruf (font) untuk tulisan
  bahasa Indonesia.

## 10. Biaya

Perkiraan per video 10 menit (dipastikan di Video Uji 1):

| Bagian | Layanan | Perkiraan |
|---|---|---|
| Ide, naskah, judul, deskripsi | Claude | Rp 5–10 rb |
| Kode animasi semua adegan | Claude Opus 5.6 | Rp 10–15 rb |
| Suara narasi 10 menit | Gemini | Rp 2–5 rb |
| Pemeriksa penonton (per video + kanal) | Gemini + Claude | Rp 1–3 rb |
| Video stok | Pixabay | gratis |
| Render, subtitle, 3 klip | server | gratis |
| **Jumlah** | | **± Rp 18–33 rb per video** |

- 3 video per minggu (2 kanal): ± Rp 235–430 rb per bulan.
- **Batas biaya bulanan** diisi Owner; Media memberi kabar di 80% dan berhenti di 100%.
- Setiap pemanggilan AI dicatat biayanya; tampil di Laporan.
- Owner 2026-12-26: "Nanti kita coba saja dulu satu video berapa biaya yang dibutuhkan." → **Video Uji 1**.

## 11. Monetisasi dan kepatuhan

Aturan YouTube per Juli 2026 (diperjelas lagi akhir 2026):

- AI boleh dipakai sebagai alat. Tiga golongan **tidak dibayar**: (1) video seragam atau cetakan massal,
  (2) video mengganggu atau judul menipu, (3) tokoh AI yang berlagak ahli kesehatan, keuangan, hukum, atau politik.
- Video harus membawa sudut pandang asli pembuatnya → tombol **🎤 Tambah sudut pandang** di cek 1; Pemeriksa
  menolak video yang terasa cetakan; tiap kanal punya gaya dan tokoh sendiri.
- Konten sintetis yang tampak nyata wajib diberi label; label tidak mengurangi penghasilan. Media memasang label AI
  pada setiap unggahan.
- Syarat Program Partner YouTube (bagi hasil iklan): **1.000 pelanggan**, ditambah salah satu: 4.000 jam tayang
  setahun, atau 10 juta penonton Shorts dalam 90 hari. Kemajuan tampil di Laporan.
- **Pemeriksaan tingkat kanal**: YouTube menilai kanal secara keseluruhan, bukan hanya per video. Pemeriksa
  membandingkan video baru dengan 10 video terakhir kanal itu (pembuka, susunan, judul, gaya gambar); bila terlalu
  mirip, video dikembalikan untuk dibuat berbeda. Analis Kanal juga memeriksa keragaman ini setiap bulan.
- Pixabay: tanpa orang dikenal, merek, atau tempat bermerek; "sumber: Pixabay" ditulis di deskripsi.
- Musik latar hanya yang bebas royalti untuk usaha.
- Remotion **tidak dipakai** (gratis hanya untuk usaha paling banyak 3 orang).

## 12. Tahapan kerja (usulan, satu tahap satu PR, Owner memasang)

| Kode | Isi | Hasil yang dicek Owner |
|---|---|---|
| MP0 | Persiapan: catat KVM 4 dan aturan disk di dokumen server; pasang ffmpeg, Chromium, huruf; kunci Gemini dan Pixabay diketik Owner; DNS `media` | `FFMPEG: ADA`, kunci `enabled` di journal |
| MP1 | Subdomain + 5 halaman (kosong) + migrasi tabel Media + role database sendiri + profil 2 kanal | `media.<domain>` terbuka, hanya 5 menu |
| MP2 | Skill YouTube (11, bahasa Indonesia) + ide + naskah + cek 1 | Naskah pertama muncul di Menunggu Anda |
| MP3 | Suara Gemini + Whisper subtitle + `yt-edit` | Narasi bisa didengar di halaman Video |
| MP4 | Skill animasi dan tokoh + render + rakit | MP4 10 menit jadi |
| MP5 | Pemeriksa Penonton + cek 2 | Nilai dan catatan muncul |
| **Uji 1** | **Video Uji 1** dari awal sampai akhir, belum diunggah; biaya nyata per bagian dicatat | Owner menonton dan menilai; biaya dilaporkan |
| MP6 | Unggah dan jadwal ke YouTube (API resmi, 2 kanal) | Video uji terjadwal **privat** dulu, lalu umum setelah Owner ✅ |
| MP7 | Klip tegak + skill TikTok, Instagram, Facebook + unggah video lewat Buffer + Shorts lewat API YouTube | 3 klip masuk antrean Buffer dan Shorts terjadwal setelah ✅ |
| MP8 | Laporan (YouTube Analytics API) + Analis Kanal + komentar (draf, Owner ✅) | Halaman Laporan terisi |

Setiap tahap: uji otomatis, cek di browser, pemeriksaan bot review, dokumen diperbarui (rencana, peta, kesesuaian
blueprint, web, isi server, CHANGELOG).

## 13. Yang diisi Owner (ditanyakan satu per satu saat PRD dibahas)

1. Nama dan tema 2 kanal; apakah kanal YouTube-nya sudah ada.
2. Akun Google untuk YouTube dan Gemini.
3. Jumlah video per minggu per kanal.
4. Batas biaya AI per bulan.
5. Gaya suara tiap kanal (dari contoh suara Gemini).
6. Jam tayang tiap kanal.
7. Akun TikTok, Instagram, Facebook untuk klip (Buffer: paket gratis 3 akun).
8. Kanal pembanding per tema untuk `yt-viral` (boleh diusulkan AI lalu ✅).

Keputusan yang disetujui bersama PRD:

- **D1** Pemicu jam merakit: putaran waktu di dalam `aios.service` (bagian 9), tanpa layanan atau timer baru.
- **D2** Gemini dan Pixabay sebagai layanan baru (bagian 7.2).

## 14. Risiko

| Risiko | Penanganan |
|---|---|
| Hasil terasa "AI murahan" | Pemeriksa Penonton, sudut pandang Owner, tokoh dan gaya tetap per kanal, Video Uji dulu |
| Video tidak dimonetisasi | Kepatuhan bagian 11; tidak ada topik kesehatan/keuangan/hukum dengan tokoh AI sebagai ahli |
| Biaya membengkak | Batas biaya bulanan, catatan per pemanggilan, berhenti di 100% |
| Server berat | Render satu-satu di malam hari; aturan disk 15% |
| Kunci atau izin YouTube habis | Layar izin dipublikasikan; kabar ke Owner bila unggahan gagal |
| Harga layanan berubah | Dicek ulang di setiap laporan bulanan |
| Skill MIT berubah di sumbernya | Disalin ke repo (versi tetap) beserta lisensinya |

## 15. Setelah PRD disetujui

- `rencana_pengembangan.md` (baris MD), `peta_aios.md` (S5 → tahap MP), `kesesuaian_blueprint.md`, `web.md`,
  `menu_tombol.md` (catatan bahwa Media ada di subdomain sendiri), `docs/operations/isi_server.md` (KVM 4, aturan
  disk, alat baru), CHANGELOG.
- `media_youtube.md` diberi satu baris rujukan ke PRD ini (isi lama tetap).
- Mulai MP0.
