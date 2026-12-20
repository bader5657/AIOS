# Stok barang jadi (rencana No 10a)

Keputusan Owner 2026-12-10:

1. Ada **dua stok**:
   - **stok bahan**: lembaran, lem, tali, dan lain-lain. Ini yang sudah ada,
     dan tetap dihitung lewat sisa bahan. Resep **tidak** memotong stok bahan
     otomatis.
   - **stok barang jadi**: produk siap jual, dalam pcs.
2. Stok barang jadi **bertambah** dari dua sumber: **hasil produksi**
   (selesai dalam 1–3 hari, dicatat setelah jadi) dan **beli jadi** dari
   rekan.
3. Stok barang jadi **berkurang** lewat nota penjualan, diambil atau dikirim (No 10b, `penjualan.md`).
4. Kalau jumlah fisik berbeda, **update stok** menghitung ulang barang jadi
   dan bahan dalam satu form.
5. **Owner, Admin dan Karyawan** boleh mencatat produksi, beli jadi dan
   update stok. Owner mendapat pemberitahuan setiap kali orang lain mencatat.
   Semua boleh melihat `stok barang`.

## Cara pakai

Satu form untuk semua (Owner 2026-12-17): ketik `catat stok`. Bot mengirim cara, lalu satu form berisi semua
produk terdaftar (nama tanpa ukuran), tanpa bagian Produksi/Beli jadi. Isi jumlah yang masuk; baris kosong dilewati.
- Jenis diambil dari daftar produk: produk beli jadi (harga Beli jadi, tanpa Bahan) dicatat sebagai beli jadi
  masuk, lainnya sebagai hasil produksi.
- Angka tanpa satuan = satuan dasar: ikat bila produk punya isi per ikat, selain itu pcs. Satuan yang ditulis
  (pcs, kodi, ikat) menang. Produk yang dijual/dibeli per ikat tetapi belum punya isi ikat dilewati dengan pesan.
- Pratinjau punya bagian "Akan dicatat" dan "Perlu diperbaiki". Simpan hanya mencatat "Akan dicatat"; baris yang
  salah tidak membatalkan yang benar. Pratinjau memakai tabel konfirmasi sisa bahan (0015), tanpa migrasi baru.
- `Produksi:`, `Beli jadi:` dan `update stok` tetap berjalan seperti sebelumnya.

Form kosong (Owner 2026-12-17): ketik `produksi` atau `beli jadi`. Bot mengirim dua pesan: cara mengisi, lalu
form saja (mudah disalin). Form dibuat dari daftar produk saat perintah diketik, tanpa contoh tetap:
produk yang punya Bahan masuk `Produksi:`, produk beli jadi (ada harga Beli jadi, tanpa Bahan) masuk `Beli jadi:`.
Nama ditulis tanpa ukuran. Isi jumlah di belakang nama; baris yang dikosongkan dilewati.

```
Produksi:
<nama produk>:
<nama produk>:
```

Saat membaca form: tanda `- ` di awal baris, bagian `· ukuran` / `· 1 bahan` yang ikut tersalin, dan huruf
besar-kecil diabaikan. Nama yang tidak ada dijawab dengan dua atau tiga nama terdaftar yang paling mirip.
Form pesanan juga dibuat dari daftar produk; pesan caranya menyebut pelanggan yang terdaftar.

Perintah satu baris di bawah tetap bisa dipakai. Menu 📦 Stok punya tombol terpisah: Catat produksi dan Catat beli jadi.

| Ketik di Telegram | Hasil |
|---|---|
| `stok barang` | Stok barang jadi per produk |
| `produksi Box Nasi 2.000` | Stok Box Nasi bertambah 2.000 pcs |
| `beli jadi Kardus Pizza 500 harga 2.000` | Stok bertambah 500 pcs; harga beli jadi produk menjadi Rp2.000 (dipakai HPP) |
| `produksi` atau `beli jadi` saja | Cara menulisnya |
| `update stok` | Form hitung ulang: barang jadi dan bahan |
| `stok` | Stok bahan (tidak berubah) |

Beberapa produk sekaligus:

```
Produksi:
Box Nasi: 2.000
Kardus Pizza: 500
```

```
Beli jadi:
Kardus Pizza: 500 harga 2.000
```

- Nama produk ditulis seperti di daftar `produk` (huruf besar/kecil dan
  spasi ganda tidak masalah). Jumlah dalam pcs bulat.
- Produksi dan beli jadi **langsung tersimpan**. Kalau angkanya salah,
  betulkan dengan `update stok`.
- Harga pada beli jadi boleh tidak ditulis. Kalau ditulis, harga itu menjadi
  "Beli jadi" di produk, sesuai keputusan No 9 (harga terakhir).

## Update stok

`update stok` mengirim form seperti ini:

```
Update stok:
Barang jadi:
Box Nasi: 2.000 pcs
Kardus Pizza: 500 pcs
Bahan:
Lem Pelangi: 5 kg
SH EF 700x545 K125/M125/M125: 2.000 lembar
```

- Ganti angkanya dengan hasil hitung. Yang tidak dihitung: hapus angkanya
  atau hapus barisnya.
- Bot menampilkan selisihnya:
  - barang jadi "berkurang", atau "bertambah, mohon dicek";
  - bahan "terpakai", atau "selisih lebih".
  Lalu tekan **Simpan**. Barang jadi dan bahan tersimpan bersama.
- Kalau stok berubah sejak pratinjau (misalnya ada produksi yang baru
  dicatat), Simpan ditolak. Kirim form baru.
- `sisa bahan` tetap seperti biasa, hanya untuk bahan.

## Semua produk di form (Owner 2026-12-20)

Owner: "di beli jadi tidak ada, di stok barang jadi ada, tapi di produksi
belum ada, kan aneh". Form web 🏭 Produksi dan 🛍️ Beli jadi sekarang memuat
semua produk aktif: yang biasa (beli jadi = ada harga beli dan belum ada
resep; produksi = sisanya) di atas, lalu **Produk lain**. Perintah ketik
`produksi <nama> <jumlah>` dan `beli jadi <nama> <jumlah>` sejak awal
menerima produk apa pun. Tanpa migrasi.

## Database

- Migrasi `0024_product_stock`:
  - kolom `stock_qty` di `products` (tidak boleh minus);
  - tabel `product_stock_movements`, satu baris per perubahan: produksi,
    beli jadi (dengan harga), atau hitung ulang (terhubung ke `stock_counts`
    yang sama dengan bahan).
- `scripts/admin/product_stock_runtime_role.sql`: bot hanya boleh membaca dan
  menambah catatan gerakan, tidak boleh mengubah atau menghapusnya. Bot
  menolak berjalan bila role-nya punya hak lebih dari itu.
- Tidak ada flag baru: ikut `AIOS_PRODUCTS_ENABLED`. Sebelum migrasi 0024,
  `stok barang` menjawab "belum dipasang", dan `update stok` mengirim form
  sisa bahan biasa.

## Pemasangan di server

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| S1 | Backup | `BACKUP OK` |
| S2 | Ambil kode terbaru dan restart | `KODE OK`, `active` |
| S3 | Migrasi 0024, lalu hak akses `scripts/admin/product_stock_runtime_role.sql` | `ALTER TABLE`, `CREATE TABLE`, `CREATE INDEX`, `REVOKE`, `GRANT` |
| S4 | Telegram: `stok barang` | Daftar produk dengan stok 0 pcs |
| S5 | Telegram: `produksi <produk> 10` | Stok bertambah 10 pcs |
| S6 | Telegram: `update stok`, isi produk itu 0, kirim, Simpan | Stok kembali 0 pcs |

## Kembali ke kondisi semula

- `0024_product_stock.down.sql` menghapus tabel gerakan dan kolom stok.
  Produk, resep dan HPP tetap ada.
