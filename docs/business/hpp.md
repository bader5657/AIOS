# HPP perkiraan (rencana No 9)

Keputusan Owner 2026-12-10:

1. **Harga bahan = harga terakhir.** Lembaran memakai harga PO terbaru
   (bila tidak ada: harga surat jalan terakhir); bahan lain memakai harga
   surat jalan terakhir.
2. **Upah dan listrik ikut dihitung.**
   - Upah dicatat **per hari masuk**, mis. tukang plong (operator pond):
     upah, makan dan gorengan per hari, dijumlah jadi satu angka. Dibagi
     jumlah pcs yang selesai dalam sehari.
   - Listrik dicatat **per bulan**, dibagi **20 hari kerja** (boleh diganti,
     mis. 26), lalu dibagi pcs per hari yang sama.
   - Pekerja lain (lem, sablon, tenaga kasar) belum ada. Nanti cukup
     ditambah sebagai biaya baru, tanpa ubah program.
3. **Hanya Owner** yang melihat dan mengatur biaya, HPP dan laba. Admin dan
   Karyawan tidak melihatnya.
4. Per produk dicatat **sambungan**: lem, stitching atau langsung (mis.
   kardus pizza).
5. Produk yang **dibeli jadi** (kulak) dicatat dengan harga belinya. Bila
   produk itu juga bisa dibuat sendiri, bot membandingkan keduanya.

Angkanya **perkiraan**, dari harga dan angka yang dicatat. HPP nyata dari
catatan produksi menyusul di No 10.

## Cara pakai (Owner)

Form kosong (Owner 2026-12-17): ketik `atur biaya` (atau `Biaya:`). Bot mengirim dua pesan: cara mengisi, lalu
form saja. Satu biaya per baris; tiap baris dibaca seperti `biaya <baris>`:

```
Biaya:
Pond: 135.000 per hari
```

Perintah satu baris di bawah tetap bisa dipakai.

| Ketik di Telegram | Hasil |
|---|---|
| `biaya` | Daftar biaya (upah per hari, listrik per bulan) |
| `biaya Pond: 135.000 per hari` | Biaya per hari masuk disimpan (nama sama = diubah) |
| `biaya Listrik: 1.000.000 per bulan` | Biaya per bulan, dibagi 20 hari kerja |
| `biaya Listrik: 1.000.000 per bulan 26 hari` | Sama, dibagi 26 hari kerja |
| `biaya Pond: 0` | Biaya dihapus (ditolak bila masih dipakai di produk) |
| `hpp` | Daftar HPP semua produk, harga jual dan laba |
| `produk Box Nasi` | Rincian HPP per pcs di bawah resep |

Form produk mendapat tiga bagian baru (semua boleh dikosongkan):

```
Produk:
Nama: Box Nasi 20x20
Ukuran: 20x20x8 cm
Harga jual: 2.500
Sambungan: lem
Beli jadi: 3.000
Bahan:
SH EF 700x565 K125/M125/M125; out 2
Lem; 0,01 kg
Kerja:
Pond; 2.000 per hari
```

- **Sambungan**: `lem`, `stitching` atau `langsung`.
- **Beli jadi**: harga beli per pcs bila produk dibeli dari rekan. Produk
  yang hanya dibeli jadi tidak perlu bagian Bahan.
- **Kerja**: satu baris per pekerjaan dari daftar `biaya` (yang per hari),
  dengan jumlah pcs yang selesai **dalam sehari**. Biaya per bulan tidak
  ditulis; bot membaginya otomatis.
- Mengubah produk = mengirim form lengkap lagi. Bagian yang tidak ditulis
  dikosongkan (sama seperti Bahan).

## Cara menghitung

Per pcs:

- Lembaran: harga per lembar ÷ out (out 2 = setengah lembar).
- Bahan lain: jumlah per pcs × harga terakhir.
- Biaya per hari: jumlah ÷ pcs per hari.
- Biaya per bulan: jumlah ÷ hari kerja ÷ pcs per hari (pekerjaan dengan pcs
  per hari paling sedikit). Hanya dihitung bila produk punya bagian Kerja.
- Setiap baris dibulatkan ke rupiah, lalu dijumlah.

Contoh (angka contoh, bukan data): lembar Rp1.898 out 2 = Rp949; lem
0,01 kg × Rp30.000 = Rp300; Pond Rp135.000 ÷ 2.000 = Rp68; Listrik
Rp1.000.000 ÷ 20 ÷ 2.000 = Rp25. **HPP Rp1.342.** Harga jual Rp2.500, laba
Rp1.158 (46%).

- Bila harga bahan belum ada, bot menulis "HPP sementara" dan **tidak**
  menampilkan laba, supaya tidak menyesatkan.
- Bila bagian Kerja kosong, bot mengingatkan bahwa upah dan listrik belum
  masuk.
- Bila ada Beli jadi, bot menulis mana yang lebih murah; laba memakai yang
  lebih murah.
- Harga jual di bawah HPP ditulis sebagai **Rugi**.

## Database

- Migrasi `0023_product_costs`: kolom `joining` (lem/stitching/langsung) dan
  `buy_price` di `products`; tabel `cost_rates` (nama, jumlah, per hari atau
  per bulan, hari kerja) dan `product_work` (pekerjaan per produk, pcs per
  hari).
- `scripts/admin/product_costs_runtime_role.sql`: bot boleh membaca,
  menambah, mengubah dan menghapus biaya; baris kerja diganti saat produk
  diubah. Bot menolak berjalan bila role-nya punya hak lebih dari itu.
- Tidak ada flag baru: ikut `AIOS_PRODUCTS_ENABLED`. Sebelum migrasi 0023,
  produk tetap jalan seperti biasa dan `biaya`/`hpp` menjawab "belum
  dipasang".

## Pemasangan di server

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| H1 | Backup | `BACKUP OK` |
| H2 | Ambil kode terbaru dan restart | `KODE OK`, `active` |
| H3 | Migrasi 0023 (`docker exec -i aios-postgres psql -U aios -d aios -v ON_ERROR_STOP=1 --single-transaction < /opt/aios-src/migrations/postgres/0023_product_costs.up.sql`) | `ALTER TABLE`, `CREATE TABLE`, `CREATE INDEX`, `CREATE TABLE`, `REVOKE`, `REVOKE` |
| H4 | Hak akses: perintah yang sama dengan `scripts/admin/product_costs_runtime_role.sql` | `GRANT`, `GRANT` |
| H5 | Telegram: `biaya Pond: 135.000 per hari`, lalu `biaya Listrik: 1.000.000 per bulan`, lalu `biaya` | Dua biaya tersimpan dan tampil |
| H6 | Telegram: form produk dengan Sambungan dan Kerja | Produk tersimpan dengan rincian HPP di bawahnya |
| H7 | Telegram: `hpp` | Daftar HPP per produk |

## Kembali ke kondisi semula

- `0023_product_costs.down.sql` menghapus `product_work`, `cost_rates` dan
  dua kolom baru di `products`. Produk dan resepnya tetap ada.
