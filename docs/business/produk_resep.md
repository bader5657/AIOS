# Produk dan resep bahan (rencana No 7)

Keputusan Owner 2026-12-10:

1. Yang boleh menambah, mengubah dan menghapus produk: **Owner dan Admin**.
2. Satu produk boleh memakai **lebih dari satu bahan** (lembaran, lem,
   tali, ...).
3. Per produk dicatat **ukuran** dan **harga jual**.

Usulan awal yang bisa diubah Owner: semua yang boleh memakai barang masuk
(Owner, Admin, Karyawan) bisa melihat produk dan bahannya; **harga jual
hanya terlihat oleh Owner dan Admin**. Bila Admin menambah, mengubah atau
menghapus produk, Owner mendapat pemberitahuan.

Ini dasar untuk HPP (No 9) dan penjualan (No 10). Sejak No 9 form produk
juga punya **Sambungan**, **Beli jadi** dan **Kerja**, dan Owner melihat
HPP di bawah resep: lihat `hpp.md`.

## Cara pakai

| Ketik di Telegram | Hasil | Siapa |
|---|---|---|
| `produk` | Daftar produk: ukuran, harga jual, jumlah bahan | Semua (harga jual: Owner, Admin) |
| `produk Box Nasi` | Satu produk dengan bahannya per pcs | Semua |
| Form `Produk:` (di bawah) | Produk baru tersimpan; nama yang sudah ada = diubah | Owner, Admin |
| `hapus produk Box Nasi` | Produk dihapus dari daftar (tetap tersimpan sebagai riwayat) | Owner, Admin |
| Foto daftar produk dengan keterangan `baca produk` | Banyak produk sekaligus dari tulisan tangan, dengan pratinjau dan Simpan (`baca_produk.md`) | Owner, Admin |

Form:

```
Produk:
Nama: Box Nasi 20x20
Ukuran: 20x20x8 cm
Harga jual: 2.500
Bahan:
SH EF 700x565 K125/M125/M125; out 2
Lem; 0,01 kg
```

- **Nama** wajib; huruf besar/kecil dan spasi ganda dianggap sama. Paling
  banyak 80 huruf.
- **Ukuran** dan **Harga jual** boleh dikosongkan (atau `-`). Harga jual per
  pcs, ditulis seperti `2.500` atau `Rp2.500`.
- **Bahan**: satu baris per bahan, paling banyak 20, ditulis persis seperti
  di daftar `stok` (huruf besar/kecil tidak masalah). Lembaran juga dikenali
  bila ukurannya ditulis terbalik atau ditulis "Sheet E Flute ...".
  - Lembaran: `out 1` atau `out 2` (satu lembar menjadi 1 atau 2 pcs; boleh
    sampai `out 99`). Bisa juga jumlah lembar per pcs, mis. `0,5 lembar`.
  - Bahan lain: jumlah **per pcs**, mis. `0,01 kg`, `0,002 roll`, `1 pcs`.
    Koma selalu berarti desimal di sini.
  - Bila nama bahan ada dalam dua satuan (mis. Lem kg dan Lem pcs), tulis
    satuannya.
- Form yang salah tidak menyimpan apa pun; bot menyebut yang perlu
  dibetulkan dan memberi contoh.


### Memberi resep ke produk yang sudah ada (Owner 2026-12-20)

Produk yang tadinya beli jadi bisa dijadikan produk buatan sendiri:
🏷️ Produk → ✏️ Ubah → pilih produk → ✏️ Isi / ubah di isian. Di tabel Bahan
isi satu baris per bahan: nama bahan dari daftar stok (bisa dipilih), lalu
takaran (`out N` untuk lembaran, 1 lembar jadi N pcs; bahan lain jumlah untuk
1 pcs, mis. `0,01 kg`). Kosongkan Beli jadi bila produk tidak pernah dibeli
jadi. Setelah disimpan, produk masuk daftar utama 🏭 Produksi.
## Database

- Migrasi `0022_products`: tabel `products` (nama, ukuran, harga jual,
  aktif, siapa dan kapan terakhir diubah; satu produk aktif per nama) dan
  `product_materials` (satu baris per bahan: out atau jumlah per pcs).
- `scripts/admin/products_runtime_role.sql`: bot boleh membaca, menambah dan
  mengubah produk, tetapi **tidak menghapus** (dihapus = tidak aktif); baris
  bahan diganti saat produk diubah (hapus lalu tambah), tidak diubah di
  tempat. Bot menolak berjalan bila role-nya punya hak lebih dari itu.
- Stok, surat jalan, PO dan gerakan stok tidak berubah sama sekali.

## Pemasangan di server

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| R1 | Backup | `BACKUP OK` |
| R2 | Ambil kode terbaru | `KODE OK` |
| R3 | Migrasi 0022 (`docker exec -i aios-postgres psql -U aios -d aios -v ON_ERROR_STOP=1 --single-transaction < /opt/aios-src/migrations/postgres/0022_products.up.sql`) | `CREATE TABLE`, `CREATE INDEX`, `CREATE TABLE`, `REVOKE`, `REVOKE` |
| R4 | Hak akses: perintah yang sama dengan `scripts/admin/products_runtime_role.sql` | `GRANT`, `GRANT` |
| R5 | Tambah `AIOS_PRODUCTS_ENABLED=1` ke `runtime.env` (cadangan dulu, `sudo tee -a`), restart `aios` | `Products: enabled` di journal |
| R6 | Telegram: `status`, lalu `produk` | `Produk      : aktif`; "Belum ada produk." dengan contoh form |
| R7 | Telegram: kirim satu form produk yang benar, lalu `produk` | Produk tersimpan dan muncul di daftar |

## Kembali ke kondisi semula

- Hapus baris `AIOS_PRODUCTS_ENABLED=1`, restart `aios`. `produk` dijawab
  "Produk belum diaktifkan."; fitur lain tidak berubah.
- `0022_products.down.sql` menghapus tabel produk (hanya pengaturan; stok
  tidak berubah). Matikan pengaturannya dulu.
