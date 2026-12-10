# Satuan barang jadi: pcs, kodi, ikat/coli (rencana No 10b-2)

Keputusan Owner 2026-12-10 (dari nota harian Suplier Box):

1. Stok barang jadi tetap dihitung dalam **pcs (lembar)**.
2. **1 kodi = 20 lembar**, selalu.
3. **Ikat = coli.** Isinya tidak pasti: 20, 40, 50 atau 100 lembar.
   - Produk boleh mencatat isi ikat yang biasa, misalnya `Isi ikat: 50`.
   - Satu baris boleh menulis isinya sendiri: `16 coli isi 40`.
4. **Kolom Banyaknya menjadi acuan hitungan**, dengan pilihan **lembar, box
   atau kodi**; lalu dikalikan harga satuan. Lembar dan box masing-masing
   1 buah. Isi coli hanya keterangan.
5. **Harga mengikuti satuan yang ditulis.** `40 kodi; 30.000` artinya
   Rp30.000 per kodi. Harga jual dan beli jadi produk boleh per kodi atau
   per ikat: `Harga jual: 30.000 per kodi`.

## Cara menulis jumlah

| Ditulis | Artinya |
|---|---|
| `800`, `800 pcs` | 800 pcs |
| `800 lbr`, `800 lembar` | 800 lembar (harga per lembar) |
| `120 box`, `120 bx`, `120 dus` | 120 box (harga per box) |
| `40 kodi`, `40 kd` | 800 pcs (40 × 20) |
| `16 ikat`, `16 coli` | 16 × isi ikat produk (mis. 50 → 800 pcs) |
| `16 coli isi 40` | 640 pcs, khusus baris ini |
| `2,5 kodi` | 50 pcs |

Berlaku di form `Pesanan:` dan `Jual langsung:`, di `Nota P-1 kirim:`, di
`produksi` dan `beli jadi`, dan di bagian `Barang jadi:` pada `update stok`.

Contoh nota harian:

```
Pesanan:
Pelanggan: Irfan (Daleman)
Barang:
Inner EF Pelangi; 40 kodi; 30.000
Inner EF Lea; 50 kd; 47.000
```

Hasilnya Rp1.200.000 + Rp2.350.000 = **Rp3.550.000**. Bila harga tidak
ditulis, bot memakai harga jual produk dan mengubahnya ke satuan baris:
harga Rp30.000 per kodi menjadi Rp1.500 per pcs atau Rp75.000 per ikat isi 50.

Form produk:

```
Produk:
Nama: Inner EF Pelangi
Harga jual: 30.000 per kodi
Beli jadi: 60.000 per ikat
Isi ikat: 50
```

- Harga per ikat wajib disertai `Isi ikat`.
- HPP dan laba tetap per pcs. Harga per kodi/ikat dibagi isinya.
- `beli jadi Inner EF Pelangi 16 coli harga 75.000` menyimpan harga per ikat.
- Bila isi ikat baris itu berbeda dari isi ikat produk, harga beli jadi
  disimpan per pcs.
- `stok barang` menampilkan kodi dan ikat untuk produk yang memakai satuan
  itu, misalnya `800 pcs (40 kodi · 16 ikat)`.

## Database (migrasi 0026)

- `products`: `pieces_per_bundle` (isi ikat), `sale_unit`, `buy_unit`
  (`pcs`/`kodi`/`ikat`). Harga per ikat hanya boleh bila isi ikat ada.
- `sales_order_lines`: `unit`, `unit_size`, `unit_quantity`.
  - `quantity` (pcs) = `unit_quantity` × `unit_size`; `unit_price` per satuan
    baris.
  - Pesanan lama menjadi `pcs`, isi 1.
- `product_stock_movements`: `price_unit`, `price_unit_size` untuk harga beli
  jadi.
- Tidak ada hak akses baru: tabelnya sudah diberikan di 0022–0025.

## Pemasangan di server

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| K1 | Backup | `BACKUP OK` |
| K2 | Ambil kode terbaru dan restart | `KODE OK`, `active` |
| K3 | Migrasi 0026 | `ALTER TABLE`, `ALTER TABLE`, `UPDATE 0` (atau jumlah baris pesanan), `ALTER TABLE`, `ALTER TABLE` |
| K4 | Telegram: form produk uji dengan `Harga jual: 30.000 per kodi` dan `Isi ikat: 50` | Harga Rp30.000 per kodi (Rp1.500 per pcs) |
| K5 | Telegram: `produksi <produk uji> 40 kodi` | +40 kodi = 800 pcs |
| K6 | Telegram: `Jual langsung:` dengan `<produk uji>; 16 coli` | 16 ikat isi 50 (800 pcs) × Rp75.000/ikat = Rp1.200.000 |

Sebelum migrasi 0026, kode baru tetap jalan:

- jumlah kodi/ikat sudah bisa ditulis;
- harga per kodi/ikat pada form produk ditolak dengan pesan "migrasi 0026";
- harga beli jadi disimpan per pcs.

Status: dipasang 2026-12-10, K1–K5 lulus. K6 (update stok dalam kodi) diuji
lewat tes otomatis. Catatan: baris `Uji Satuan: 30 kodi` tanpa judul
`Update stok:` di atasnya tidak dibaca sebagai form.

## Kembali ke kondisi semula

`0026_product_units.down.sql` mengubah semua harga per kodi/ikat kembali
menjadi per pcs (dibulatkan ke rupiah), lalu menghapus kolom satuan.
