# Riwayat harga bahan (rencana F3)

Disetujui Owner 2026-12-09 ("ok lakukan semua"). Tujuannya: melihat harga
beli setiap bahan dari surat jalan ke surat jalan, tanpa membuka Excel. Ini
juga potongan awal laporan pembelian (No 8).

Rincian di bawah adalah **usulan awal**; Owner bisa minta diubah.

## Cara pakai

| Ketik di Telegram | Hasil |
|---|---|
| `harga` | Harga terakhir setiap bahan, dengan tanggal dan supplier |
| `harga SH EF 600x1000` | Riwayat harga bahan itu, terbaru di atas, paling banyak 20 surat jalan |
| `harga 600x1000` | Sebagian nama juga boleh: satu bahan cocok → riwayatnya; beberapa → daftar nama lengkapnya |
| `harga Lem kg` | Satuan di akhir untuk memilih bila nama sama ada dalam dua satuan |

Contoh:

```
Riwayat harga SH EF 600x1000 (per lembar), terbaru di atas:
- 09-12-2026 · PT. A · SJ-3: Rp1.879 (naik 3%), 3.000 lembar
- 05-12-2026 · PT. A · SJ-2: Rp1.829 (sama), 6.022 lembar
- 01-12-2026 · CV. B · SJ-1: Rp2.000, 100 lembar
Terendah Rp1.829, tertinggi Rp2.000 dari 3 surat jalan.
```

- "naik/turun" dibandingkan dengan surat jalan sebelumnya untuk bahan yang
  sama.
- Tanggal: tanggal surat jalan; bila kosong, tanggal dicatat.
- Satu surat jalan yang menulis bahan yang sama di beberapa baris dihitung
  sekali: jumlahnya dijumlah, harganya rata-rata menurut jumlah.
- Nama yang sama dalam beberapa satuan: riwayat setiap satuan dikirim.
- Surat jalan yang sudah dibatalkan (`koreksi barang masuk`) dan baris tanpa
  harga tidak ikut.
- **Hanya Owner dan Admin** (harga beli dianggap rahasia usaha). Karyawan
  dijawab "Riwayat harga hanya untuk Owner dan Admin."

## Pemasangan di server

Tidak ada migrasi dan tidak ada pengaturan baru: hanya membaca data barang
masuk, aktif bersama barang masuk.

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| H1 | Ambil kode terbaru, restart `aios` | `KODE OK`; `Price history: enabled` di journal |
| H2 | Telegram: `harga`, lalu `harga <salah satu bahan>` | Daftar harga terakhir; riwayat bahan itu |

Mematikan: kembali ke kode sebelumnya. Tidak ada data yang berubah.
