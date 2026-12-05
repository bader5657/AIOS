# Sistem peran: Owner, Admin, Karyawan

Status: **3a aktif di server** (PR #343, 2026-12-05); **3b-1 aktif di
server** (PR #344, barang masuk untuk Admin / Karyawan); **3b-2 aktif di
server** (PR #345, pelanggan untuk Admin / Karyawan). Rencana
kerja no 3 di `rencana_pengembangan.md`. Keputusan Owner 2026-12-05.

## Peran

| Peran | Siapa | Boleh apa |
|---|---|---|
| Owner | Satu orang, didaftarkan administrator (`business_owner`, migrasi 0007; tidak berubah) | Semua, termasuk menerima, menolak dan mencabut pengguna |
| Admin | Didaftarkan Owner lewat bot | Memakai fitur bisnis. **Tidak** boleh mengatur pengguna |
| Karyawan | Didaftarkan Owner lewat bot | Memakai fitur bisnis; data yang dikirim **langsung tersimpan**, dan Owner mendapat pemberitahuan |

Keputusan Owner:

- Hanya Owner yang menerima, menolak dan mencabut pengguna.
- Data dari Karyawan langsung tersimpan tanpa persetujuan, tetapi Owner
  selalu diberi tahu.

## Tahapan

- **3a (dokumen ini):** pendaftaran `daftar`, tombol Izinkan/Tolak,
  daftar `pengguna` dan tombol Cabut akses. Belum ada fitur bisnis yang
  terbuka untuk Admin/Karyawan; semua fitur tetap hanya untuk Owner.
- **3b-1:** barang masuk terbuka untuk Admin dan Karyawan: `catat barang
  masuk`, foto surat jalan, `stok`, Simpan sendiri. Setiap Simpan dari Admin
  atau Karyawan diberitahukan ke Owner (keputusan Owner: keduanya). Karyawan
  juga boleh memakai baca foto (antre satu per satu).
- **3b-2:** pelanggan terbuka untuk Admin dan Karyawan, dengan pemberitahuan
  yang sama. Fitur baru (no 4 dan seterusnya) langsung mengikuti aturan
  peran ini.

## Cara pakai

**Calon pengguna** membuka chat pribadi dengan bot dan mengirim `daftar`.
Bot menjawab "Permintaan akses sudah dikirim ke Owner".

**Owner** menerima pesan "Permintaan akses baru dari: (nama Telegram)" dengan
tombol **Izinkan Karyawan**, **Izinkan Admin** dan **Tolak**. Setelah dipilih,
orang itu diberi tahu hasilnya.

**Owner** mengirim `pengguna` untuk melihat semua pengguna aktif dan
permintaan yang menunggu. Setiap pengguna aktif punya tombol **Cabut akses**.

Aturan pengaman:

- Hanya chat pribadi; pesan terusan dan grup ditolak.
- Permintaan yang masih menunggu tidak dikirim ulang ke Owner.
- Orang yang ditolak atau dicabut baru bisa meminta lagi setelah 24 jam.
- Paling banyak 10 permintaan menunggu sekaligus; selebihnya diminta mencoba
  lagi nanti, tanpa mengganggu Owner.
- Nama yang ditampilkan adalah nama Telegram orang itu (karakter kontrol
  dibuang, maks. 80 karakter), ditambah @username bila ada.
- Menekan tombol dua kali tidak mengubah apa pun; setiap tekan diperiksa ulang.
- Setiap tombol terikat pada satu permintaan. Tombol dari permintaan lama
  (misalnya yang dulu ditolak) tidak berlaku untuk permintaan baru dari orang
  yang sama; bot membalas "Tombol ini sudah tidak berlaku".
- Daftar `pengguna` dikirim satu pesan per detik, sesuai batas Telegram, jadi
  daftar panjang butuh beberapa detik sampai lengkap.

## Data

Migrasi `0010_business_members`:

- `business_members`: satu baris per orang (ID Telegram, nama, peran, status
  `pending`/`active`/`rejected`/`revoked`, waktu minta dan waktu diputuskan,
  dan nomor permintaan ke-berapa).
- `business_member_events`: catatan siapa meminta, siapa mengizinkan,
  menolak atau mencabut, dan kapan. Hanya bisa ditambah, tidak bisa diubah
  atau dihapus.

Bot memakai role database barang masuk (`aios_goods_receipt_runtime`) dan
koneksinya (`AIOS_GOODS_RECEIPT_DATABASE_URL`), dengan hak tambahan dari
`scripts/admin/business_members_runtime_role.sql`. Jadi tidak ada role,
password atau koneksi baru. Role itu tetap hanya bisa **membaca**
`business_owner`; bot tidak pernah bisa mengubah Owner.

## Pemasangan di server (sekali)

Prasyarat: PR sudah di-merge, barang masuk sudah aktif.

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| R1 | Backup (`aios-backup.service`) | `BACKUP OK` |
| R2 | Ambil kode terbaru | `KODE OK` |
| R3 | Migrasi 0010 dalam satu transaksi: `docker exec -i aios-postgres psql -U aios -d aios -v ON_ERROR_STOP=1 --single-transaction < /opt/aios-src/migrations/postgres/0010_business_members.up.sql` | `CREATE TABLE`, `CREATE INDEX`, `CREATE TABLE`, `CREATE FUNCTION`, `CREATE TRIGGER`, `REVOKE` |
| R4 | Hak akses: perintah yang sama dengan `scripts/admin/business_members_runtime_role.sql` | `GRANT` ×2 |
| R5 | Tambah `AIOS_BUSINESS_MEMBERS_ENABLED=1` ke `runtime.env` dengan `sudo tee -a`, restart `aios` | `Business members: enabled` di journal |
| R6 | Telegram: `status`, lalu `pengguna` | `Pendaftaran : aktif`; "Belum ada pengguna lain" |

## Tahap 3b-1: barang masuk untuk Admin / Karyawan

- Setiap orang punya draft sendiri; draft orang lain tidak ikut batal dan
  tombol Simpan hanya berlaku untuk pembuat draftnya.
- Catatan barang masuk menyimpan referensi pembuatnya
  (`created_by_actor_reference`), jadi bisa dilacak siapa yang menyimpan.
- Pemberitahuan ke Owner, contoh: "ℹ️ Budi (Karyawan) mencatat barang masuk.
  Supplier: … — 4 barang. No. catatan: d9bc1ebb". Pemberitahuan dikirim
  setelah data tersimpan; kalau gagal terkirim, data tetap tersimpan.
- Bila Owner dinonaktifkan, barang masuk tertutup untuk semua orang.
- Migrasi `0011_goods_receipt_members` melepas kunci "draft harus milik
  Owner" pada `goods_receipt_confirmations`. Tidak ada hak akses database
  baru.

Pemasangan: backup, ambil kode, jalankan migrasi 0011 dengan perintah yang
sama seperti R3 (`ALTER TABLE`, `COMMENT`), restart `aios`.

## Tahap 3b-2: pelanggan untuk Admin / Karyawan

- `catat pelanggan`, isi form, Simpan: sama seperti Owner. Pemberitahuan ke
  Owner, contoh: "ℹ️ Budi (Karyawan) mencatat pelanggan baru. Nama: …
  Kota: … ID: …".
- Setiap orang punya urutan draft sendiri (`customer_draft_cursors` untuk
  Admin / Karyawan; Owner tetap memakai `business_owner.last_draft_message_id`).
  Draft, batal dan edit dari satu orang tidak membatalkan draft orang lain.
- Catatan audit (`customer_registration_audit`) menyimpan ID pembuatnya.
- Semua permintaan pelanggan tetap diproses satu per satu dengan kunci baris
  Owner, seperti sebelumnya.
- Migrasi `0012_customer_registration_members` melepas kunci "draft harus
  milik Owner" dan menambah `customer_draft_cursors`.
  `scripts/admin/customer_members_runtime_role.sql` memberi
  `aios_customer_runtime` hak **baca** `business_members` dan hak tulis
  `customer_draft_cursors`; role itu tetap tidak bisa mengatur pengguna.
- Kontrak `minimum_business_authorization_p1.md` (Owner tunggal) diperluas
  oleh keputusan Owner 2026-12-05 ini; pendaftaran Owner sendiri tidak berubah.

Pemasangan: backup, ambil kode, migrasi 0012 (perintah seperti R3:
`ALTER TABLE`, `COMMENT`, `CREATE TABLE`, `REVOKE`), hak akses
`customer_members_runtime_role.sql` (seperti R4: `GRANT` ×2), restart `aios`.

## Kembali ke kondisi semula

- Matikan: hapus baris `AIOS_BUSINESS_MEMBERS_ENABLED=1` dari `runtime.env`,
  restart. `daftar` dan `pengguna` dijawab "Pendaftaran pengguna belum
  diaktifkan."
- Hapus tabel (hanya bila belum dipakai): `0010_business_members.down.sql`.
- Kembalikan barang masuk ke Owner saja: `0011_goods_receipt_members.down.sql`.
  Catatan lama dari Admin / Karyawan tetap tersimpan sebagai riwayat; draft
  baru hanya bisa dibuat Owner.
- Kembalikan pelanggan ke Owner saja: `0012_customer_registration_members.down.sql`
  (riwayat tetap tersimpan, sama seperti 0011).
