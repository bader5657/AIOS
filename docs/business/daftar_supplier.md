# Daftar supplier

Status: **4a aktif di server** (PR #347, 2026-12-05); **4b aktif di server**
(PR #349, ganti nama dan gabung; tombol ✏️ / 🔗 di daftar: PR #351). Rencana kerja no 4 di
`rencana_pengembangan.md`. Keputusan Owner 2026-12-05.

## Tujuan

Satu supplier dihitung satu kali walaupun namanya ditulis berbeda di surat
jalan ("PT Maju Jaya", "pt maju jaya", "Maju-Jaya"). Ini syarat laporan
pembelian (no 8).

## Siapa boleh apa

| | Owner | Admin | Karyawan |
|---|---|---|---|
| Melihat daftar (`supplier`) | ✅ | ✅ | ✅ |
| Memakai supplier yang sudah ada | ✅ | ✅ | ✅ |
| Menambah supplier baru | ✅ | ✅ | ❌ |
| Memilih "sama dengan supplier …" | ✅ | ✅ | ❌ |
| Mengganti nama, menggabungkan (4b) | ✅ | ✅ | ❌ |

## Cara kerja (tahap 4a)

Surat jalan tetap disimpan **persis seperti ditulis**; yang dicatat adalah
ke supplier mana nama itu menunjuk.

Saat **Simpan barang masuk**:

- Nama sudah dikenal (huruf besar/kecil dan spasi tidak dihitung): langsung
  terhitung ke suppliernya. Di pratinjau tertulis
  `[terdaftar sebagai "PT Maju Jaya"]` bila tulisannya berbeda.
- Nama baru dari **Owner/Admin**, tidak ada yang mirip: otomatis masuk
  daftar sebagai supplier baru (`[supplier baru, masuk daftar saat Simpan]`).
- Nama baru dari **Owner/Admin**, ada yang mirip: barang masuk tetap
  tersimpan, lalu bot bertanya dengan tombol **➕ Supplier baru** atau
  **= (nama yang mirip)**.
- Nama baru dari **Karyawan**: barang masuk dan stok **tetap tersimpan**.
  Owner dan semua Admin mendapat pertanyaan yang sama dengan tombol. Tombol
  yang sudah dipakai orang lain menjawab "Tidak ada yang diubah".

`supplier` (atau `daftar supplier`) menampilkan semua supplier dengan jumlah
surat jalannya, dan nama yang belum ada di daftar. Owner/Admin mendapat
tombol untuk setiap nama itu (paling banyak 10 sekali kirim).

"Mirip" artinya: sama setelah tanda baca dan kata PT/CV/UD/Toko dibuang,
yang satu memuat yang lain, atau ejaannya hampir sama. Tidak ada yang
digabung otomatis.

## Data

Migrasi `0013_suppliers`:

- `suppliers`: satu baris per supplier (nama, kapan dan oleh siapa dibuat).
- `supplier_names`: setiap tulisan nama yang pernah dipakai, dan ke supplier
  mana menunjuk; kosong berarti menunggu pilihan Owner/Admin. Mencatat siapa
  dan kapan memilih.
- Supplier dari surat jalan lama dibuat saat migrasi: nama yang **persis
  sama** (abaikan huruf besar/kecil dan spasi) menjadi satu supplier; nama
  yang mirip tetap terpisah dan bisa digabung di tahap 4b.

Bot memakai role dan koneksi barang masuk. `suppliers_runtime_role.sql`
memberi hak baca dan tambah; **tidak** ada hak hapus, dan nama supplier
belum bisa diubah oleh bot (tahap 4b).

## Pemasangan di server (sekali)

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| S1 | Backup | `BACKUP OK` |
| S2 | Ambil kode terbaru | `KODE OK` |
| S3 | Migrasi 0013 (`docker exec -i aios-postgres psql -U aios -d aios -v ON_ERROR_STOP=1 --single-transaction < /opt/aios-src/migrations/postgres/0013_suppliers.up.sql`) | `CREATE FUNCTION` ×2, `CREATE TABLE`, `CREATE INDEX`, `CREATE TABLE`, `CREATE INDEX` ×3, `INSERT 0 n` ×2, `REVOKE` |
| S4 | Hak akses: perintah yang sama dengan `scripts/admin/suppliers_runtime_role.sql` | `GRANT` ×2 |
| S5 | Tambah `AIOS_SUPPLIERS_ENABLED=1` ke `runtime.env` (`sudo tee -a`), restart `aios` | `Suppliers: enabled` di journal |
| S6 | Telegram: `status`, lalu `supplier` | `Supplier    : aktif`; daftar supplier dari surat jalan lama |

## Kembali ke kondisi semula

- Matikan: hapus baris `AIOS_SUPPLIERS_ENABLED=1`, restart. Barang masuk
  kembali seperti sebelumnya; `supplier` dijawab "Daftar supplier belum
  diaktifkan."
- Hapus data daftar: `0013_suppliers.down.sql` (surat jalan tidak berubah).

## Tahap 4b: ganti nama dan gabung

Hanya Owner dan Admin. Bila Admin yang melakukan, Owner diberi tahu.

- Di daftar `supplier`, Owner/Admin mendapat satu pesan berisi tombol untuk
  setiap supplier: **✏️ (nama)** dan **🔗 Gabung**.
- **Ganti nama:** tekan **✏️**; bot bertanya "Ketik nama baru untuk supplier
  … (no. …)". Ketik nama barunya sebagai balasan pesan itu. Bisa juga
  diketik langsung: `ganti nama supplier NAMA LAMA menjadi NAMA BARU`.
  Tulisan lama tetap dihitung ke supplier ini, dan nama baru juga dikenali
  di surat jalan berikutnya. Kalau nama baru sudah dipakai supplier lain,
  bot menyarankan menggabungkan.
- **Gabung:** tekan **🔗 Gabung** pada supplier yang mau digabung, lalu
  pilih supplier tujuan (**→ nama**). Bisa juga diketik:
  `gabung supplier NAMA ke NAMA YANG DIPAKAI`. Bot juga menawarkan pasangan
  supplier yang namanya mirip (paling banyak 5 pasang), dengan dua tombol
  **🔗 (nama)** untuk memilih nama yang dipakai; kalau ternyata berbeda,
  pesannya diabaikan saja. Perintah ketik yang bisa dibaca dua cara (nama
  memuat kata "ke") tidak mengubah apa pun.
- Setelah digabung, semua tulisan nama dan surat jalan supplier itu dihitung
  ke supplier yang dipakai; supplier yang digabung hilang dari daftar.
  Surat jalan tidak diubah, dan tidak ada data yang dihapus.

Migrasi `0014_supplier_changes`:

- `suppliers` mendapat kolom "digabung ke" dan "kapan digabung". Nama harus
  berbeda hanya di antara supplier yang masih dipakai.
- `supplier_events`: riwayat setiap ganti nama dan gabung (siapa, kapan,
  nama lama, nama baru, digabung ke mana). Hanya bisa ditambah.
- `supplier_changes_runtime_role.sql`: bot boleh mengubah **hanya** nama dan
  kolom gabung, dan menambah riwayat. Tetap tidak ada hak hapus.

Pemasangan:

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| G1 | Backup | `BACKUP OK` |
| G2 | Ambil kode terbaru | `KODE OK` |
| G3 | Migrasi 0014 (perintah seperti S3 dengan `0014_supplier_changes.up.sql`) | `ALTER TABLE`, `DROP INDEX`, `CREATE INDEX`, `CREATE TABLE`, `CREATE FUNCTION`, `CREATE TRIGGER`, `REVOKE` |
| G4 | Hak akses `scripts/admin/supplier_changes_runtime_role.sql` (seperti S4) | `GRANT` ×2 |
| G5 | Restart `aios` | `Suppliers: enabled` |
| G6 | Telegram: `supplier` | Daftar tampil, lalu pesan tombol ✏️ / 🔗 per supplier |

Kembali: `0014_supplier_changes.down.sql` menghapus riwayat dan kolom gabung.
Gabungan yang sudah terjadi tetap (tulisan nama tetap menunjuk ke supplier
yang dipakai). Langkah ini berhenti dengan error bila nama supplier yang
sudah digabung dipakai lagi oleh supplier lain; tidak ada yang berubah.
