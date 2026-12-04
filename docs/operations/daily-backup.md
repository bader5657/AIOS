# Backup harian otomatis

Status: disiapkan 2026-12-05. Menjawab "Backup Strategy" di
`docs/engineering-journal.md`. Sebelumnya backup hanya dibuat manual saat
pembaruan.

## Yang dibackup setiap malam (02:17 WIB)

| File | Isi |
|---|---|
| `aios-db.dump` | Seluruh database `aios` (pelanggan, audit, registry, dll.), format `pg_dump -Fc` |
| `aios-roles.sql` | Akun/role PostgreSQL (`pg_dumpall --globals-only`) |
| `documents.tar.gz` | Foto, dokumen, suara, dan manifest di `/opt/aios/data/documents` |
| `runtime.env` | Konfigurasi bot (berisi rahasia) |
| `SHA256SUMS` | Sidik jari untuk memastikan file tidak rusak |

Lokasi: `/opt/aios/backups/daily/<tanggal-jam>/`. Folder hanya bisa dibaca
`root` (mode 700/600). Disimpan **14 hari**; yang lebih lama dihapus
otomatis. Backup gagal (mis. database mati) tidak meninggalkan folder
setengah jadi dan tercatat sebagai gagal di `systemctl`.

File: `scripts/admin/aios_daily_backup.sh`,
`deploy/systemd/aios-backup.service`, `deploy/systemd/aios-backup.timer`.

## Pemasangan (sekali, oleh Owner di server)

1. Pembaruan kode biasa (`git merge --ff-only origin/main`, cek `KODE OK`).
2. Salin dua file unit ke `/etc/systemd/system/`, `systemctl daemon-reload`.
3. Jalankan sekali secara manual: `systemctl start aios-backup.service`,
   lalu cek `journalctl -u aios-backup.service -n 5` berisi `BACKUP OK`.
4. Aktifkan jadwal: `systemctl enable --now aios-backup.timer`;
   `systemctl list-timers aios-backup.timer` menampilkan jadwal berikutnya.

## Pemeriksaan rutin

- `systemctl list-timers aios-backup.timer` — kapan terakhir dan berikutnya.
- `systemctl status aios-backup.service` — hasil terakhir (`BACKUP OK`).
- `sudo ls /opt/aios/backups/daily` — daftar backup yang ada.

## Memulihkan (hanya saat darurat, dipandu)

Database dipulihkan dengan `pg_restore` dari `aios-db.dump` ke database
baru/kosong, lalu bot diarahkan ke sana setelah diperiksa. File dokumen
diekstrak dari `documents.tar.gz`. Pemulihan tidak dijalankan otomatis dan
dilakukan langkah demi langkah agar data yang ada tidak tertimpa.

## Batasan

- Backup berada di **server yang sama**. Jika VPS rusak total, backup ikut
  hilang. Langkah berikutnya yang disarankan: salinan di luar server
  (mis. snapshot VPS Hostinger atau unduhan berkala ke komputer Owner).
- Backup dianggap gagal (tanpa folder baru) bila database, folder dokumen,
  atau `runtime.env` tidak ada.
- Belum ada notifikasi otomatis bila backup gagal; cek dengan
  `systemctl status` di atas.
