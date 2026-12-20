# Ubah pelanggan dan tanggal penjualan (rencana No 10b-5)

Ditemukan saat uji pesanan sungguhan pertama (P-0001, 2026-12-10):

- data pelanggan belum bisa diubah setelah disimpan;
- nota dan pembayaran yang dicatat belakangan memakai tanggal hari
  pencatatan, bukan tanggal kejadiannya.

Owner menyetujui perbaikannya pada 2026-12-10.

## Cara pakai

Form kosong ubah tanggal (Owner 2026-12-17): ketik `ubah tanggal`. Bot mengirim dua pesan: cara mengisi, lalu
form saja:

```
Ubah tanggal:
Nomor: P-7
Tanggal: 15-06-2026
```

Nomor boleh `P-7` (tanggal pesanan), `N-3` (tanggal nota) atau `bayar P-7` / `bayar P-7 2` (tanggal
pembayaran). Perintah satu baris di bawah tetap bisa dipakai.

| Ketik di Telegram | Hasil | Siapa |
|---|---|---|
| `pelanggan` | Daftar pelanggan (nama dan kota) | Semua |
| `ubah pelanggan Irfan` | Data pelanggan dikirim sebagai form | Owner, Admin |
| Form `Ubah pelanggan Irfan (Daleman):` | Data yang ditulis diubah, langsung tersimpan | Owner, Admin |
| `nota P-1 kirim 15-06-2026` | Nota dengan tanggal penyerahan barang | Owner, Admin, Karyawan |
| `bayar P-1 3.550.000 transfer 15-06-2026` | Pembayaran dengan tanggal bayar | Owner, Admin |
| `ubah tanggal P-1 09-06-2026` | Tanggal pesanan (jatuh tempo ikut berubah) | Owner, Admin |
| `ubah tanggal N-1 15-06-2026` | Tanggal nota | Owner, Admin |
| `ubah tanggal bayar P-1 15-06-2026` | Tanggal pembayaran; bila ada beberapa: `ubah tanggal bayar P-1 2 15-06-2026` | Owner, Admin |
| `ubah tanggal`, `ubah pelanggan` | Cara pakai | Owner, Admin |

Contoh form ubah pelanggan:

```
Ubah pelanggan Irfan (Daleman):
Nama: Irfan
Alamat: Jl. Contoh 1
Kota: Daleman
No. Telp:
Ket:
```

Aturan form:

- Baris yang tidak perlu diubah boleh dihapus.
- No. Telp atau Ket yang dikosongkan dihapus datanya.
- Nama, Alamat dan Kota tidak boleh kosong.
- Bila nama dan kota sama dengan pelanggan lain, perubahan ditolak, supaya
  pelanggan tetap bisa dibedakan.

Tanggal ditulis seperti 15-06-2026. Hanya hari yang dicatat; jumlah, barang,
harga dan stok tidak bisa diubah lewat perintah ini.

## Peringatan (tidak menolak)

- Tanggal sesudah hari ini.
- Tanggal nota atau bayar sebelum tanggal pesanan.
- Tanggal yang tidak terbaca dijawab dengan contoh perintah utuh, mis.
  `ubah tanggal P-0001 15-06-2026` (tanggal harus satu pesan dengan
  perintahnya).
- Tanda kurung yang membungkus seluruh isi (mis. `Alamat: (Jl. Mawar 5)`,
  tersalin dari teks contoh) dibuang; hasilnya terlihat di balasan.

Pada jual langsung, mengubah tanggal pesanan ikut mengubah tanggal nota dan
pembayarannya, karena terjadi di hari yang sama.

## Database (migrasi 0027)

- `sales_notes.note_date`: tanggal barang diserahkan. Nota lama diisi dari
  waktu pembuatannya (WIB).
- `sales_changes`: catatan setiap perubahan, berisi:
  - jenis;
  - yang diubah;
  - data lama dan baru;
  - waktu;
  - siapa yang mengubah.
  
  Catatan ini hanya ditambah, tidak pernah diubah.
- `scripts/admin/sales_changes_runtime_role.sql`: bot hanya boleh mengubah
  data pelanggan dan tanggal (pesanan, nota, pembayaran). Bot berhenti bila
  hak aksesnya lebih dari itu.

## Pemasangan di server

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| U1 | Backup | `BACKUP OK` |
| U2 | Ambil kode terbaru dan restart | `KODE OK`, `active` |
| U3 | Migrasi 0027, lalu hak akses `scripts/admin/sales_changes_runtime_role.sql` | `ALTER TABLE`, `UPDATE 1`, `ALTER TABLE`, `CREATE TABLE`, `CREATE INDEX`, `REVOKE`; lalu `GRANT` ×5 |
| U4 | Telegram: `ubah pelanggan Irfan`, salin form, isi alamat sebenarnya, kirim | Alamat berubah |
| U5 | Telegram: `ubah tanggal N-1 <tanggal kirim>` dan `ubah tanggal bayar P-1 <tanggal bayar>` | `pesanan P-1` menunjukkan tanggal yang benar |

Sebelum migrasi 0027 dipasang, perintah ubah pelanggan, ubah tanggal dan nota
bertanggal menjawab bahwa fitur belum dipasang. `bayar` bertanggal sudah
berjalan tanpa migrasi.

## Kembali ke kondisi semula

`migrations/postgres/0027_sales_corrections.down.sql` menghapus catatan
perubahan dan tanggal nota. Data pelanggan dan tanggal yang sudah diubah
tetap seperti sesudah diubah.

## Hapus pelanggan (Owner 2026-12-17, migrasi 0032)

Dipasang di server 2026-12-20 (Tahap B: backup, H3 `ALTER TABLE` ×3 dan
`GRANT`, `active`; `hapus pelanggan` menampilkan petunjuk).

- `hapus pelanggan <nama>`: hanya Owner. Bot bertanya "Hapus pelanggan ... ?"
  dengan [✅ Jalankan] [❌ Batal] (berlaku 10 menit, sekali tekan). Peran
  Owner dicek lagi saat Jalankan ditekan.
- Hanya untuk pelanggan yang **belum pernah punya pesanan**, juga yang sudah
  dibatalkan. Bila ada pesanan yang dibuat sesudah pertanyaan, Jalankan
  menolak.
- Pelanggan tidak dihapus permanen (data pendaftarannya dicatat di audit
  yang hanya bisa ditambah). Kolom `customers.hidden_at` diisi, lalu pelanggan
  itu tidak tampil lagi di `pelanggan`, tombol `ubah pelanggan`, form pesanan,
  dan pembacaan foto. Setiap penghapusan dicatat di `sales_changes`
  (bidang `hidden`).
- `scripts/admin/customer_hide_runtime_role.sql`: bot hanya boleh mengisi
  `hidden_at`. Bot berhenti bila hak aksesnya lebih dari itu.
- Sebelum migrasi 0032 dipasang, perintah ini menjawab "Hapus pelanggan belum
  dipasang di server (migrasi 0032)."; fitur lain tetap berjalan.
- Mendaftarkan lagi pelanggan dengan nama yang sama memakai `catat pelanggan`
  seperti biasa (tidak diuji khusus).

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| H1 | Backup | `BACKUP OK` |
| H2 | Ambil kode terbaru | `KODE OK` |
| H3 | Migrasi 0032, lalu hak akses `scripts/admin/customer_hide_runtime_role.sql` | `ALTER TABLE` ×3; lalu `GRANT` |
| H4 | Restart `aios` | `active` |
| H5 | Telegram: `hapus pelanggan <pelanggan uji>`, tekan Jalankan | "✅ Pelanggan ... dihapus dari daftar."; `pelanggan` tidak menampilkannya lagi |

Kembali ke semula: `migrations/postgres/0032_customer_hidden.down.sql`
menampilkan lagi pelanggan yang dihapus dan membuang catatan penghapusannya.
