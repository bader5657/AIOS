# Aktivasi pencatatan pelanggan di produksi — 2026-12-05

Catatan operasional. Dikerjakan oleh Owner di server `aios-prod-01`,
dipandu langkah demi langkah. Tidak ada nilai rahasia, ID numerik Telegram,
atau token konfirmasi yang dicatat di sini.

## Kondisi awal

- `aios.service` aktif; kode produksi `/opt/aios-src` pada `b5fa2ac` (PR #302),
  ditambah `main.py` dan `auth_evidence.py` yang dipasang manual pada
  2026-09-28. Keduanya identik dengan versi resmi di Git (blob `60245a0d…`
  dan `447b169a…`).
- Tabel 0006–0008 (pelanggan, Owner, konfirmasi, audit, kolom `phone`) dan
  role `aios_customer_runtime` sudah ada dengan hak akses sesuai uji
  integrasi; semua tabel kosong.
- Tabel `registry_records` (migrasi 0001) **tidak ada** di produksi, sehingga
  pencatatan file/foto ke Registry gagal diam-diam.

## Langkah yang dilakukan

1. Backup `pg_dump`, `pg_dumpall --globals-only` dan `runtime.env` ke
   folder privat Owner.
2. Dua file manual disalin ke backup, folder kode dikembalikan bersih, lalu
   `git merge --ff-only origin/main` ke `7df4ea7` (PR #326); uji import, lalu
   restart `aios.service`.
3. Password baru (acak, tidak ditampilkan) untuk `aios_customer_runtime`;
   `AIOS_CUSTOMER_REGISTRATION_DATABASE_URL` ditambahkan ke `runtime.env`.
4. Verifikasi Owner: challenge `AIOS-PO-AUTH-PR326-…` dikirim dari chat
   pribadi, ditangkap `auth_evidence`, diverifikasi dan dikonsumsi dengan
   `verify_and_consume` (ID dicocokkan dengan ID yang dibaca Owner sendiri di
   aplikasi Telegram), lalu satu baris `business_owner` aktif dibuat.
5. `AIOS_CUSTOMER_REGISTRATION_ENABLED=1`, restart `aios.service`.
6. Uji nyata: form → pratinjau → konfirmasi → 1 pelanggan + 1 audit.
   Data uji "Pelanggan Uji Coba" tetap tersimpan (audit tidak bisa dihapus).
7. Backup ulang, lalu migrasi `0001_create_registry_records.up.sql`
   dijalankan dalam satu transaksi. Foto uji tercatat sebagai
   `registry_records` nomor 1.

## Kembali ke kondisi semula

- Kode: `git -C /opt/aios-src reset --hard b5fa2ac`, salin kembali dua file
  manual dari backup, restart.
- Fitur: hapus baris `AIOS_CUSTOMER_REGISTRATION_ENABLED=1`, restart.
- Registry: `0001_create_registry_records.down.sql`.
- Database: pulihkan dari dump yang dibuat sebelum langkah terkait.

## Catatan lanjutan

- Balasan bot untuk foto menampilkan `Mime : None`; jenis format foto belum
  tercatat di metadata.
- Pemeriksaan otomatis `verify_customer_registration_disposable.sh` bisa
  gagal acak saat PostgreSQL di Docker sedang inisialisasi; diperbaiki di
  PR #328 (cek kesiapan lewat TCP).
