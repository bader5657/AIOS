# Laporan pemakaian bahan (rencana F2)

Disetujui Owner 2026-12-10, dengan pesan "jangan terlalu berkembang dulu":
satu perintah, per bulan, tanpa migrasi.

## Cara pakai

| Ketik di Telegram | Hasil | Siapa |
|---|---|---|
| `pemakaian` | Pemakaian bahan bulan ini (sampai hari ini) | Owner, Admin |
| `pemakaian 11-2026` | Pemakaian bahan bulan lain | Owner, Admin |

Contoh balasan:

```
📉 Pemakaian bahan Desember 2026 (sampai 10-12-2026)
Dari 2 laporan sisa bahan.

- SH EF 700x545: 500 lembar
- Lem Pelangi: 2,5 kg

⚠️ Lebih dari stok sistem (mohon dicek, tidak dihitung pemakaian):
- Tali: 4 roll
```

## Asal angkanya

- Pemakaian diambil dari **laporan sisa bahan** (`sisa bahan` atau
  `update stok`, No 5): bahan yang dihitung lebih sedikit dari stok sistem.
- Pemakaian masuk ke **tanggal laporan sisa bahan**. Kalau sisa bahan baru
  dihitung awal bulan, pemakaian bulan lalu tercatat di bulan ini.
- Hitungan yang **lebih banyak** dari stok sistem tidak mengurangi pemakaian;
  bahan itu ditampilkan terpisah supaya dicek.
- Barang masuk tidak ikut dihitung; lihat `laporan pembelian`.

## Pemasangan di server

Tanpa migrasi dan tanpa pengaturan baru; aktif bersama sisa bahan
(`AIOS_STOCK_COUNT_ENABLED=1`). Journal: `Material usage: enabled`.

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| P1 | Ambil kode terbaru dan restart | `KODE OK`, `active` |
| P2 | Telegram: `pemakaian` | Laporan bulan ini, atau "Belum ada laporan sisa bahan bulan ini" |

## Kembali ke kondisi semula

Pasang kode sebelumnya; tidak ada data yang dibuat atau diubah.
