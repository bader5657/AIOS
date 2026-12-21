# Monitoring sederhana lewat Telegram

Status: disiapkan 2026-12-05, berdasarkan rencana kerja no 2
(`docs/business/rencana_pengembangan.md`). Menjawab poin "Monitoring" di
`docs/engineering-journal.md`.

## Yang diperiksa setiap 10 menit

| Pemeriksaan | Dianggap bermasalah bila |
|---|---|
| Bot (`aios.service`) | tidak `active` |
| Database (`aios-postgres`) | status kesehatan Docker bukan `healthy` |
| AI baca foto (`aios-ollama`) | container tidak berjalan (hanya diperiksa bila `AIOS_GOODS_RECEIPT_PHOTO_ENABLED=1`) |
| Backup malam | `aios-backup.service` terakhir gagal, atau tidak ada folder backup baru dalam 26 jam |
| Disk `/` | terpakai 85% atau lebih |

## Pesan yang dikirim ke Owner

- Sekali saat pertama kali aktif: "Pemantauan AIOS aktif".
- **⚠️ PERLU DICEK** begitu ada masalah baru. Selama masalahnya belum beres,
  pesan **MASIH BERMASALAH** diulang setiap 6 jam.
- **✅ normal kembali** setelah masalahnya beres.
- **Laporan pagi** setiap hari mulai pukul 07.00 WIB: status, persentase disk
  terpakai, dan waktu backup terakhir. Kalau laporan pagi tidak datang, itu
  tanda pemantauannya sendiri bermasalah.

Pesan dikirim ke chat pribadi Owner aktif. ID diambil dari tabel
`business_owner`, jadi tidak ada ID yang disimpan di konfigurasi. Pengiriman
memakai token bot dari `runtime.env`. Pemeriksaan ini tetap mengirim pesan
walaupun bot sendiri sedang mati, karena berjalan terpisah dengan `python3`
milik sistem dan tidak memakai library tambahan.

File: `scripts/admin/aios_health_check.py`,
`deploy/systemd/aios-health.service`, `deploy/systemd/aios-health.timer`.
Catatan status tersimpan di `/var/lib/aios-health/state.json` (hanya root).

## CTO: ringkasan teknis, laporan mingguan, cek sesudah pasang (2026-12-21)

Rancangan dan aturan: `docs/business/cto.md`.

- **CT1**: setiap pemeriksaan juga menulis `/opt/aios/data/status/teknis.json`
  (hanya jumlah, tanggal, dan nama; tanpa rahasia, tanpa isi catatan): bot,
  database, AI baca foto, model hapus latar, backup, uji pemulihan terakhir,
  disk, memori, lama menyala, perlu nyala ulang, versi kode, migrasi yang
  belum terpasang (tabel dan kolom dari `migrations/postgres/*.up.sql`
  dibandingkan dengan database), hak akses yang belum diberikan (dari
  `scripts/admin/*_runtime_role.sql`), jumlah dan jenis kesalahan bot 24 jam,
  fitur aktif/nonaktif, dan saran. Web 🛠️ Teknis (Owner) hanya membaca berkas
  ini; bot tidak diberi hak tambahan. `aios_restore_test.sh` menulis
  `pemulihan.json` (tanggal dan hasil) di folder yang sama.
- **CT2**: setiap **Senin mulai 07.00 WIB** ikut terkirim laporan teknis
  mingguan: hari sehat, backup, gangguan per jenis, disk awal dan akhir minggu,
  memori, kesalahan bot, dan saran.
- **CT3**: sesudah pasang dan restart, satu perintah:
  `sudo /usr/bin/python3 -I /opt/aios-src/scripts/admin/aios_health_check.py --pasang`
  menjawab **PASANG OK** atau **PASANG BELUM OK** dengan baris yang kurang
  (kode belum sama dengan GitHub, bot belum dinyalakan ulang, migrasi atau hak
  akses belum terpasang, kesalahan sejak bot dinyalakan). Hanya membaca.

## Pemasangan (sekali, oleh Owner di server)

1. Pembaruan kode biasa (`git merge --ff-only origin/main`, cek `KODE OK`).
2. Salin dua file unit ke `/etc/systemd/system/`, lalu `systemctl daemon-reload`.
3. Jalankan sekali secara manual: `systemctl start aios-health.service`.
   Di journal muncul `HEALTH OK sent=...`, dan di Telegram muncul pesan
   "Pemantauan AIOS aktif".
4. Aktifkan jadwal: `systemctl enable --now aios-health.timer`.

## Pemeriksaan dan mematikan

- `systemctl list-timers aios-health.timer`: kapan terakhir dan berikutnya.
- `journalctl -u aios-health.service -n 5`: hasil terakhir (`HEALTH OK` atau
  `HEALTH PROBLEM ...`).
- Mematikan: `systemctl disable --now aios-health.timer`.

## Batasan

- Kalau server mati total atau jaringannya putus, pesan tidak bisa dikirim.
  Satu-satunya tandanya adalah laporan pagi yang tidak datang.
- Hanya pemeriksaan dasar. Belum ada grafik atau pemantauan dari luar server;
  riwayat hanya 14 hari terakhir (untuk laporan mingguan).
- Migrasi yang hanya mengubah indeks atau aturan (tanpa tabel atau kolom baru)
  tidak bisa dicek dengan cara ini.
