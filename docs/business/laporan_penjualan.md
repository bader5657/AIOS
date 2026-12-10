# Laporan penjualan dan piutang (rencana No 10c)

Keputusan Owner untuk No 10 (2026-12-10):

- ada laporan penjualan dan piutang;
- tagihan jatuh tempo diingatkan di rekap pagi;
- laba dihitung dari HPP perkiraan (No 9), dan **hanya Owner** yang
  melihatnya.

Dikerjakan sebagai usulan 2 dari 3 sesudah uji pesanan sungguhan pertama
(P-0001).

## Cara pakai

| Ketik di Telegram | Hasil | Siapa |
|---|---|---|
| `laporan penjualan` | Bulan ini, sampai hari ini | Owner, Admin |
| `laporan penjualan 11-2026` | Bulan November 2026 | Owner, Admin |
| `laporan penjualan bulan lalu` | Bulan sebelumnya | Owner, Admin |
| `laporan penjualan 01-06-2026 30-06-2026` | Dua tanggal (paling lama 366 hari) | Owner, Admin |
| `piutang` | Yang masih harus dibayar setiap pelanggan | Owner, Admin |

Isi laporan penjualan:

- **Penjualan**: nilai dan jumlah pesanan, dihitung menurut tanggal
  pesanan. Pesanan yang dibatalkan tidak dihitung. Jual langsung disebut
  terpisah.
- **Bulan sebelumnya** (laporan per bulan): naik atau turun berapa persen.
- **Uang masuk**: pembayaran menurut tanggal bayar, per tunai dan transfer.
- **Barang diserahkan**: pcs dan jumlah nota menurut tanggal nota.
- **Laba perkiraan** (hanya Owner):
  - laba = penjualan dikurangi pcs × HPP per pcs sekarang (yang lebih murah
    antara bikin sendiri dan beli jadi);
  - produk yang HPP-nya belum lengkap disebut namanya dan tidak ikut
    dihitung, tidak ditebak.
- **Piutang sekarang**: total belum dibayar, dan yang lewat jatuh tempo.
- **Per pelanggan** dan **per produk**, dari yang terbesar. Untuk Owner,
  setiap produk diberi labanya.

Contoh untuk Owner:

```
📊 Laporan penjualan Juni 2026
Penjualan: Rp3.576.000 dari 2 pesanan (1 jual langsung Rp26.000)
Bulan sebelumnya: belum ada penjualan.
Uang masuk: Rp1.576.000 (transfer Rp1.550.000, tunai Rp26.000)
Barang diserahkan: 1.810 pcs (2 nota)
Laba perkiraan: Rp596.000 (17% dari penjualannya), dari HPP perkiraan sekarang
💳 Piutang sekarang: Rp2.000.000, lewat jatuh tempo Rp2.000.000. Rincian: piutang

Per pelanggan:
- Toko Makmur (Surabaya): Rp3.550.000 · 1 pesanan
- Toko Jaya (Malang): Rp26.000 · 1 pesanan

Per produk:
- Inner EF Lea: 1.010 pcs · Rp2.376.000 · laba Rp356.000
- Inner EF Pelangi: 800 pcs · Rp1.200.000 · laba Rp240.000
```

`piutang`:

- Setiap pelanggan yang belum lunas, dengan pesanannya.
- Pesanan sudah lewat jatuh tempo diberi tanda "⚠️ lewat N hari".
- Pelanggan dengan tagihan lewat jatuh tempo ditulis paling atas, lalu dari
  yang terbesar.

## Rekap pagi

Bila penjualan aktif, rekap pagi (`rekap_harian.md`) memuat:

- pesanan dan pembayaran yang dicatat kemarin;
- **💳 Tagihan jatuh tempo**: pesanan belum lunas yang jatuh temponya sudah
  lewat, hari ini, atau dalam 3 hari.

Bila tabel penjualan belum ada, rekap tetap terkirim tanpa bagian ini.

## Database

Tidak ada migrasi. Laporan hanya membaca data pesanan, nota dan pembayaran.

## Pemasangan di server

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| L1 | Ambil kode terbaru dan restart | `KODE OK`, `active` |
| L2 | Telegram: `laporan penjualan 06-2026` | Penjualan Juni dengan P-0001 Irfan Rp3.550.000 dan laba perkiraan (Owner) |
| L3 | Telegram: `piutang` | "Tidak ada piutang" bila semua lunas |
| L4 | Jalankan rekap sekali: `sudo systemctl start aios-recap.service`, lalu `sudo journalctl -u aios-recap.service -n 5 --no-pager` | `RECAP OK`; rekap muncul di Telegram |
