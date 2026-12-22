# CTO (Staf Ahli Teknis)

Status: **CT1–CT3 terpasang 2026-12-21** (PR #550; KODE OK, active, HEALTH OK); uji CT-c lulus (PASANG OK, halaman 🛠️ Teknis tampil). **CT1–CT3 selesai.** Owner 2026-12-21:
"Setuju dibuat, laporan Senin 07.00". CT4 dan CT5 tetap usulan.
Rincian teknis dan pemasangan: `docs/operations/monitoring.md`.
Dasar: Owner memilih "CTO" sesudah prioritas jangka pendek Blueprint (1–4)
selesai.

## Dasar di pondasi

- Blueprint v1, "Initial Specialists": Admin, Finance, **CTO**, Content,
  Creative. Blueprint tidak merinci isinya. Rancangan ini mengisi tugas
  "penjaga teknis": memastikan server, data, dan pemasangan sehat, lalu
  melaporkannya dalam bahasa awam.
- Arah Owner: **web adalah tempat kendali penuh, Telegram hanya menerima
  laporan**. Owner awam, jadi laporan ditulis tanpa istilah teknis.
- Yang sudah ada dan dipakai ulang, tidak dibuat dua kali:
  - `aios_health_check.py` (timer setiap 10 menit, root): bot, database,
    AI lokal, umur backup (26 jam), disk (85%), peringatan ulang tiap 6 jam,
    laporan pagi 07.00.
  - Backup malam dan `aios_restore_test.sh` (uji pemulihan F5).
  - `core/mission/status.py` (perintah `status`: fitur aktif/nonaktif).
- Batas keamanan tetap: tidak menampilkan kata sandi, token, kunci API, DSN,
  atau isi `runtime.env`; tidak mengubah data usaha; tidak menjalankan
  perintah server sendiri. CTO **hanya membaca dan melapor**; tindakan tetap
  dijalankan Owner.

## Yang diusulkan dibuat lebih dulu

### CT1. Halaman 🛠️ Teknis di web

Satu halaman baca-saja: "Apakah AIOS sehat?"

- Lampu hijau/kuning/merah per bagian: bot, database, AI lokal (baca foto,
  hapus latar), backup terakhir (jam dan umur), uji pemulihan terakhir, disk,
  memori, lama server menyala.
- Versi kode yang terpasang (kode singkat dan tanggal PR terakhir) dan apakah
  semua migrasi database sudah terpasang (dibandingkan dengan daftar di repo).
- Fitur aktif/nonaktif (dari `status` yang sudah ada).
- Jumlah kesalahan di catatan bot 24 jam terakhir (**jumlah dan jenis saja,
  bukan isinya**, agar tidak ada data pribadi yang tampil).

Cara aman: layanan bot tidak berjalan sebagai root, jadi cek kesehatan
(root, 10 menit) **menulis satu berkas ringkasan** tanpa rahasia, lalu web
hanya membaca berkas itu. Bot tidak diberi hak tambahan.

### CT2. Laporan teknis mingguan (Telegram)

Sekali seminggu, satu pesan pendek: "Minggu ini AIOS sehat 7/7 hari; backup
7/7; disk 41% (naik 2%); 3 kali gangguan kecil, semuanya pulih sendiri."
Ditambah **saran** bila perlu, mis. "Disk naik cepat, perlu dibersihkan
bulan depan" atau "Ada pembaruan keamanan server; minta panduan pasang".
Dibuat oleh kode dari berkas ringkasan CT1; tidak memakai AI dan tidak
mengirim data ke luar.

### CT3. Cek sesudah pasang (satu perintah)

Sekarang setiap pemasangan memakai beberapa kotak dan Owner membaca hasil
`grep`. CT3 menjadi satu perintah sesudah restart yang menjawab satu baris:
**"PASANG OK"** atau daftar yang kurang, mis. "migrasi 0041 belum terpasang",
"hak akses kampanye belum diberikan", "fitur X DISABLED". Isinya: kode sama
dengan `origin/main`, semua migrasi terpasang, hak akses peran database
sesuai, layanan aktif, dan baris "enabled" saat bot mulai.

### CT4. Pembaruan keamanan server (Owner 2026-12-22: "Untuk ct4 sampe i3-b saya ok")

Pemeriksaan otomatis (CT1) juga menghitung paket Ubuntu yang bisa diperbarui
dan berapa yang **pembaruan keamanan**, dengan simulasi saja (tidak memasang
apa pun, tidak mengunci). Hasilnya:

- 🛠️ Teknis di web: baris **Pembaruan server** (hijau bila tidak ada
  pembaruan keamanan, kuning bila ada) dan baris Server bila perlu
  dinyalakan ulang (sudah ada sejak CT1).
- Laporan teknis Senin: "Pembaruan server: N paket, M di antaranya
  keamanan", dan saran bila ada pembaruan keamanan.
- Pemasangan **tetap oleh Owner** dengan kotak di bawah, saat usaha sepi.
  Tidak ada tombol di web yang memasang atau menyalakan ulang.

**CT4-u** (pasang pembaruan; sebagai `aiosadmin` di `aios-prod-01`, saat
tidak ada yang sedang memakai AIOS). Pembaruan Docker bisa membuat database,
n8n, dan web berhenti sebentar lalu menyala lagi sendiri.

```bash
sudo apt-get update && sudo env DEBIAN_FRONTEND=noninteractive apt-get -y -o Dpkg::Options::=--force-confold upgrade && sleep 20 && systemctl is-active aios docker && ([ -f /var/run/reboot-required ] && echo "PERLU NYALA ULANG SERVER" || echo "PEMBARUAN OK")
```

Hasil: dua baris `active`, lalu `PEMBARUAN OK`. Bila muncul `PERLU NYALA
ULANG SERVER`, minta panduan nyala ulang dulu (jangan langsung).

**Nyala ulang server** (bila CT4-u menjawab `PERLU NYALA ULANG SERVER`; saat usaha sepi):

1. **R1** cek semua akan menyala sendiri:
   `systemctl is-enabled aios docker aios-health.timer && sudo docker ps --format '{{.Names}}' | xargs -r sudo docker inspect -f '{{.Name}} {{.HostConfig.RestartPolicy.Name}}'`
   → tiga `enabled`, semua container `always` atau `unless-stopped` (bila tidak, berhenti dan minta panduan).
2. **R2** `sudo reboot`, tunggu 3–5 menit, masuk lagi.
3. **R3** `sleep 30; systemctl is-active aios docker && sudo docker ps --format '{{.Names}} {{.Status}}' && ([ -f /var/run/reboot-required ] && echo "MASIH PERLU NYALA ULANG" || echo "NYALA ULANG OK")`
   → dua `active`, semua `Up`, `NYALA ULANG OK`.

**CT4-a** (pasang kodenya): kotak deploy biasa (`KODE OK`, `active`).
**CT4-b** (uji): tunggu 10 menit, buka 🛠️ Teknis; baris **Pembaruan server**
tampil (hijau atau kuning). Jawab ya/tidak.
### CT5. Tanya teknis (Owner 2026-12-22: "lanjut CT5")

Owner bertanya lewat 💬 Ketik dengan kalimat biasa tentang server, mis.
"kenapa bot tadi lambat?", "backup semalam aman?", "disk server penuh
tidak?". Dikenali dari kata teknis (server, bot, backup, disk, memori,
database, web, error, nyala ulang, …) bersama kata tanya atau keluhan.

- Jawaban ditulis **AI lokal** dari ringkasan pemeriksaan otomatis (tiap
  10 menit), bahasa awam, paling banyak 5 kalimat; di bawahnya ringkasan
  keadaan server (lampu per bagian) supaya Owner bisa mencocokkan.
- Bila perlu tindakan di server, jawaban menyarankan meminta kotak panduan;
  tidak pernah menulis perintah. Tidak ada yang diubah.
- Bila AI lokal sibuk atau gagal, yang tampil ringkasan keadaannya saja.
- Hanya Owner; pertanyaan Admin berjalan seperti biasa.

**CT5-a** pasang: kotak deploy biasa (`KODE OK`, `active`).
**CT5-b** uji: di 💬 Ketik tulis "backup semalam aman?"; jawaban diawali
🛠️ Teknis lalu 📊 Keadaan server. Jawab ya/tidak.

## Usulan sesudahnya (belum dibuat)

- Belum ada; usulan baru dicatat di sini.

## Aturan

- Baca-saja. Tidak ada tombol yang menyalakan ulang, menghapus, atau
  mengubah server dari web.
- Tidak menampilkan rahasia, isi catatan, alamat, atau angka uang.
- Tidak menambah hak bot. Berkas ringkasan ditulis root, dibaca bot.
- Tanpa migrasi database dan tanpa paket baru untuk CT1–CT3.

## Pertanyaan untuk Owner

1. CT1–CT3 setuju dibuat? **Setuju dibuat** (2026-12-21).
2. Laporan mingguan dikirim hari apa? **Senin 07.00** (2026-12-21).

## Tahapan

| Kode | Isi | Status |
|---|---|---|
| CT1 | Halaman 🛠️ Teknis di web (baca-saja) | selesai 2026-12-21 |
| CT2 | Laporan teknis mingguan | selesai 2026-12-21 |
| CT3 | Cek sesudah pasang, satu perintah | selesai 2026-12-21 |
| CT4 | Pembaruan keamanan server (laporan + kotak CT4-u) | selesai 2026-12-22 (PR #582; KODE OK, active; uji CT4-b lulus: baris Pembaruan server kuning; CT4-u dijalankan Owner: pembaruan terpasang, server dinyalakan ulang, R1–R3 lulus) |
| CT5 | Tanya teknis lewat 💬 Ketik | selesai 2026-12-22 (PR #585; KODE OK, active; uji CT5-b lulus: jawaban 🛠️ Teknis muncul di Ketik) |
