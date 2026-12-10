# Pesanan, nota penjualan dan pembayaran (rencana No 10b)

Keputusan Owner 2026-12-10:

1. Ada **pesanan** (dibuat atau dikirim kemudian) dan **jual langsung**.
2. Pesanan dicatat oleh **Owner, Admin dan Karyawan**, dan dilihat semua.
3. **Pembayaran** (DP, pelunasan tempo) dicatat oleh **Owner dan Admin**.
   Pada jual langsung, Karyawan boleh mencatat uang yang diterima.
4. Pelanggan **wajib** dari daftar pelanggan (`catat pelanggan`).
5. Harga otomatis dari harga jual produk, **boleh diganti** per pesanan.
6. Tempo: **plafon Rp20 juta per pelanggan** dan **paling lama 60 hari**.
   Keduanya diperingatkan, tidak ditolak.
7. Stok barang jadi berkurang lewat **nota penjualan**: barang **diambil**
   atau **dikirim**. Satu pesanan boleh punya lebih dari satu nota.
8. Owner mendapat pemberitahuan setiap kali orang lain mencatat pesanan,
   nota, pembayaran atau pembatalan.

## Cara pakai

| Ketik di Telegram | Hasil | Siapa |
|---|---|---|
| Form `Pesanan:` | Pesanan baru (P-0001, P-0002, ...) | Owner, Admin, Karyawan |
| Form `Jual langsung:` | Pesanan, nota diambil dan pembayaran, sekaligus | Owner, Admin, Karyawan |
| `nota P-1 ambil` / `nota P-1 kirim` | Nota untuk semua sisa pesanan; stok berkurang | Owner, Admin, Karyawan |
| `Nota P-1 kirim:` lalu baris `Box Nasi; 1.000` | Nota untuk sebagian | Owner, Admin, Karyawan |
| `bayar P-1 5.000.000 transfer` | Pembayaran (tanpa kata: transfer) | Owner, Admin |
| `pesanan` | Pesanan yang belum selesai atau belum lunas | Semua |
| `pesanan P-1` | Rincian: barang, nota, pembayaran, sisa | Semua |
| `pesanan Toko Makmur` | Semua pesanan satu pelanggan dan total belum lunas | Semua |
| `batal pesanan P-1` | Dibatalkan (hanya bila belum ada nota dan pembayaran) | Owner, Admin |
| `jual langsung`, `nota`, `bayar` | Cara pakai | Semua |
| `pelanggan`, `ubah pelanggan <nama>`, tanggal di `nota`/`bayar`, `ubah tanggal` | Lihat `ubah_pelanggan_tanggal.md` (No 10b-5, migrasi 0027) | |

Form pesanan:

```
Pesanan:
Pelanggan: Toko Makmur
Tempo: 30 hari
Barang:
Box Nasi; 2.000
Kardus Pizza; 500; 2.800
```

- **Pelanggan**: nama seperti di daftar pelanggan. Bila ada dua pelanggan
  dengan nama sama, tulis kotanya: `Toko Jaya (Malang)`.
- **Tempo**: `tunai`, `30 hari`, `1 bulan`, `2 bulan`. Kalau tidak ditulis,
  30 hari. **Jatuh tempo** = tanggal pesanan + tempo.
- **Tanggal** (mis. `10-12-2026`) dan **Catatan** boleh ditulis. Kalau
  tanggal tidak ditulis, dipakai hari ini.
- **Barang**: `nama produk; jumlah` memakai harga jual produk, atau
  `nama produk; jumlah; harga` untuk harga lain.

Jual langsung: sama, dengan baris pertama `Jual langsung:` dan `Bayar:
tunai` atau `Bayar: transfer` (tanpa Tempo). Barang langsung dianggap
diambil dan lunas.

## Peringatan (tidak menolak)

- Total belum lunas pelanggan itu, termasuk pesanan baru, di atas **Rp20
  juta**.
- Tempo lebih dari **60 hari**.
- Pelanggan masih punya tagihan **lewat jatuh tempo**.
- Stok barang jadi menjadi **minus** setelah nota. Catat produksi atau
  betulkan dengan `update stok`.
- Nota melebihi sisa pesanan, atau pembayaran melebihi total (lebih bayar).

## Database

- Migrasi `0025_sales`:
  - `sales_orders`: nomor, pelanggan, tanggal, tempo, jual langsung,
    catatan, dibatalkan;
  - `sales_order_lines`: produk, jumlah, harga;
  - `sales_notes` dan `sales_note_lines`: nota ambil/kirim;
  - `sales_payments`: jumlah, tunai/transfer, tanggal;
  - gerakan stok barang jadi jenis `SALE` yang terhubung ke notanya.
  - Stok barang jadi sekarang boleh minus, supaya nota tidak ditolak saat
    stok belum dicatat.
- `scripts/admin/sales_runtime_role.sql`:
  - bot hanya **membaca** daftar pelanggan;
  - pesanan, nota dan pembayaran hanya **ditambah**, tidak diubah atau
    dihapus;
  - pesanan hanya bisa ditandai batal.
  Bot menolak berjalan bila role-nya punya hak lebih dari itu.
- Tidak ada flag baru: ikut `AIOS_PRODUCTS_ENABLED`. Sebelum migrasi 0025,
  perintah penjualan menjawab "belum dipasang".

## Satuan kodi dan ikat/coli

Jumlah dan harga boleh ditulis per kodi atau per ikat/coli (No 10b-2): lihat
`satuan_barang.md`.

## Baca foto nota

Foto nota tulisan tangan dengan keterangan `baca nota` atau `jual langsung`
dibaca bot menjadi form, lalu disimpan dengan tombol Simpan (No 10b-3):
lihat `baca_nota_penjualan.md`.

## Belum di tahap ini

- **Nota/invoice PDF** ke Owner dan Admin (10b-4). Keputusan Owner 2026-12-10: tempo dan jatuh tempo
  **tidak dicetak** di nota/invoice untuk pelanggan (catatan bisnis saja); di bot tetap terlihat.
- Laporan penjualan per bulan dan per produk, dan pengingat jatuh tempo di
  rekap pagi (10c).

## Pemasangan di server

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| J1 | Backup | `BACKUP OK` |
| J2 | Ambil kode terbaru dan restart | `KODE OK`, `active` |
| J3 | Migrasi 0025, lalu hak akses `scripts/admin/sales_runtime_role.sql` | `ALTER TABLE` ×2, `CREATE TABLE`, `CREATE INDEX`, `CREATE TABLE`, `CREATE TABLE`, `CREATE INDEX`, `CREATE TABLE`, `CREATE TABLE`, `CREATE INDEX`, `ALTER TABLE`, `REVOKE`; lalu `GRANT` ×4 |
| J4 | Telegram: produk uji, `produksi`, lalu form `Pesanan:` untuk pelanggan yang sudah terdaftar | Pesanan P-0001 tersimpan |
| J5 | Telegram: `nota P-1 kirim`, lalu `bayar P-1 <total>` | Stok berkurang; lunas |
| J6 | Telegram: `pesanan P-1` | Rincian nota dan pembayaran |

## Kembali ke kondisi semula

- `0025_sales.down.sql` menghapus tabel penjualan dan gerakan stok `SALE`.
  Stok yang minus dikembalikan ke 0.
