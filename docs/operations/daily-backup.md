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
| `postgres.env` | Pengaturan container database `/opt/aios/docker/postgres/.env` (berisi rahasia; sejak 2026-12-09, F6) |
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

## Uji pemulihan (F5, 2026-12-09)

Backup 2026-12-09 20:57 WIB dipulihkan ke container sementara
`postgres:17-alpine` tanpa jaringan (`--network none`), ke database kosong
`aios_restore` dengan `pg_restore --no-owner --no-privileges --exit-on-error`.
Database asli hanya dibaca. Hasil:

- sidik `SHA256SUMS`: semua file `OK`;
- jumlah baris **24 dari 24 tabel sama** dengan database asli;
- `documents.tar.gz`: 521 file, sama dengan folder asli;
- `runtime.env`: 24 baris, sama (isi tidak ditampilkan);
- container sementara dihapus sesudahnya.

Ulangi uji ini sesekali (mis. tiap 3 bulan) dengan langkah yang sama.

## Uji pemulihan ulang (F5, 2026-12-20)

Diulang karena sejak 2026-12-09 database bertambah banyak (penjualan,
keuangan, akun web, ingatan). Backup baru `20261220-143920` dipulihkan dengan
cara yang sama (container sementara tanpa jaringan, database asli hanya
dibaca). Hasil:

- sidik `SHA256SUMS`: `SIDIK OK`; pemulihan: `PULIH OK`;
- **50 dari 50 tabel**, jumlah baris setiap tabel sama (`ISI SAMA`);
- `documents.tar.gz`: **548 file**, sama dengan folder asli;
- `runtime.env`: `PENGATURAN SAMA` (dibandingkan dengan `cmp`, isi tidak
  ditampilkan; berkas di backup hanya bisa dibaca root);
- container sementara dihapus (`PERCOBAAN DIHAPUS`).

Mulai sekarang uji ini cukup satu perintah (skrip
`scripts/admin/aios_restore_test.sh`, langkah yang sama dengan di atas,
hanya mencetak jumlah, tidak pernah isi atau rahasia):

```bash
sudo systemctl start aios-backup.service && sudo bash /opt/aios-src/scripts/admin/aios_restore_test.sh
```

Hasil yang benar: `SIDIK OK`, `PULIH OK`, `TABEL ASLI n PULIH n` (sama),
`ISI SAMA`, `DOKUMEN BACKUP n ASLI n` (sama), `PENGATURAN SAMA`,
`PERCOBAAN DIHAPUS`. Bila AIOS dipakai di antara backup dan uji, `BEDA` bisa
muncul untuk tabel yang bertambah; ulangi tanpa memakai AIOS.

## Salinan di luar server (F6, 2026-12-09)

Owner menyimpan satu salinan backup lengkap (termasuk `postgres.env`) di
komputer sendiri, diambil dengan `scp`. File itu berisi rahasia: simpan di
tempat aman milik Owner, bukan GitHub dan bukan chat. Ulangi sesekali,
terutama setelah perubahan besar.

## Lapisan perlindungan (dicek 2026-12-05)

| Lapisan | Frekuensi | Lokasi | Disimpan |
|---|---|---|---|
| Backup AIOS (dokumen ini) | Setiap malam 02:17 WIB | VPS yang sama | 14 hari |
| Backup VPS Hostinger | Mingguan, otomatis (seluruh disk) | Server backup Hostinger, terpisah dari VPS | 2 titik terakhir terlihat (25 Nov, 3 Des 2026) |
| Snapshot VPS Hostinger | Manual dari hPanel (VPS → Snapshot & Backup) | Hostinger | **24 jam**, hanya satu; snapshot baru menimpa yang lama |

Kebiasaan: buat snapshot **tepat sebelum** pembaruan besar di server.
Pemasangan backup AIOS pertama berhasil 2026-12-05 02:41 WIB
(`BACKUP OK`, 728 KB); timer aktif.

## Batasan

- Backup AIOS berada di **server yang sama**. Jika VPS rusak total, yang
  tersisa adalah backup mingguan Hostinger; data paling banyak hilang
  sekitar satu minggu.
- Backup dianggap gagal (tanpa folder baru) bila database, folder dokumen,
  `runtime.env` atau `postgres.env` tidak ada.
- Belum ada notifikasi otomatis bila backup gagal; cek dengan
  `systemctl status` di atas.
