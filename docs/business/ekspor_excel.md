# Ekspor ke Excel (rencana F4)

Disetujui Owner 2026-12-09 ("ok lakukan semua"). Tujuannya: bot mengirim
file Excel barang masuk dan stok, misalnya untuk pembukuan.

Rincian di bawah adalah **usulan awal**; Owner bisa minta diubah (mis.
kolom lain, atau lembar yang mirip Excel rekap pembelian Owner, lihat No 8).

## Cara pakai

| Ketik di Telegram | Hasil |
|---|---|
| `ekspor` | File barang masuk **bulan ini** (WIB) dan stok saat ini |
| `ekspor 11-2026` | File bulan November 2026 (juga `11/2026`) |

- **Hanya Owner dan Admin**, karena berisi harga beli.
- Nama file: `aios-barang-masuk-2026-12.xlsx`. Keterangan file menyebut
  jumlah surat jalan dan total rupiah (tanpa yang dibatalkan).
- Bulan dihitung dari **waktu dicatat** di bot, sama dengan rekap pagi.

## Isi file

Lembar **Barang masuk**: satu baris per barang di surat jalan, urut waktu
dicatat.

| Kolom | Isi |
|---|---|
| Tanggal SJ | tanggal di surat jalan (kosong bila tidak ditulis) |
| Dicatat, Jam | kapan dicatat di bot (WIB) |
| Supplier, No. Surat Jalan | seperti ditulis |
| Bahan, Jumlah, Satuan | jumlah total barang itu |
| Coli, Isi per coli | bila ditulis di form |
| Harga satuan, Total | kosong bila harga tidak diisi |
| Status | `dibatalkan` bila surat jalan itu sudah dibatalkan |

Surat jalan yang dibatalkan **tetap ada** di file supaya cocok dengan
kertasnya, tetapi tidak ikut total di keterangan file. Saat menjumlah di
Excel, saring kolom Status.

Lembar **Stok**: bahan aktif, stok saat file dibuat, satuan.

Angka disimpan sebagai angka (bisa dijumlah), tanggal sebagai tanggal.
Teks dari form tidak pernah dijalankan sebagai rumus.

## Pemasangan di server

Tidak ada migrasi, pengaturan, atau paket Python baru (file Excel dibuat
dengan pustaka bawaan Python). Aktif bersama barang masuk.

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| X1 | Ambil kode terbaru, restart `aios` | `KODE OK`; `Goods export: enabled` di journal |
| X2 | Telegram: `ekspor` | File Excel terkirim; terbuka di Excel/HP |

Mematikan: kembali ke kode sebelumnya. Tidak ada data yang berubah.
