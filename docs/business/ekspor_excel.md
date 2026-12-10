# Ekspor ke Excel (rencana F4, diperluas di 8f)

Disetujui Owner 2026-12-09 ("ok lakukan semua"). Tujuannya: bot mengirim
file Excel barang masuk dan stok, misalnya untuk pembukuan.

Rincian di bawah adalah **usulan awal**; Owner bisa minta diubah (mis.
kolom lain, atau lembar yang mirip Excel rekap pembelian Owner, lihat No 8).

## Cara pakai

Sejak 8f (Owner 2026-12-10, "ok lanjut") `ekspor` mengirim **satu file
terpadu** yang susunannya mirip Excel rekap pembelian Owner, dengan rumus.

| Ketik di Telegram | Hasil |
|---|---|
| `ekspor` | File terpadu **bulan ini** (WIB): semua lembar di bawah |
| `ekspor 11-2026` | File terpadu bulan November 2026 (juga `11/2026`) |
| `ekspor po` / `ekspor po 11-2026` | Hanya lembar PO bulan itu |
| `ekspor barang masuk` / `ekspor barang masuk 11-2026` | Hanya lembar Barang masuk bulan itu |
| `ekspor stok` | Hanya stok saat ini |
| `ekspor harga` | Harga terakhir per bahan dan supplier (dari surat jalan dan PO) |

- **Hanya Owner dan Admin**, karena berisi harga beli.
- Nama file: `aios-rekap-2026-12.xlsx`, `aios-po-2026-12.xlsx`,
  `aios-barang-masuk-2026-12.xlsx`, `aios-stok-<tanggal>.xlsx`,
  `aios-harga-<tanggal>.xlsx`. Keterangan file menyebut jumlah PO dan
  nilainya, jumlah surat jalan dan total rupiah (tanpa yang dibatalkan),
  dan jumlah bahan di stok.
- Bulan barang masuk dihitung dari **waktu dicatat** di bot, sama dengan
  rekap pagi; bulan PO dari **tanggal PO**.
- `ekspor stok` dan `ekspor harga` tidak memakai bulan.

## Isi file terpadu

| Lembar | Isi |
|---|---|
| Rekap | Per bahan (kategori, ukuran, gramatur) bulan itu: dipesan, diterima, sisa, nilai; baris Total. Semua **rumus** dari lembar PO (PO dibatalkan tidak dihitung) |
| PO | Satu baris per baris PO bulan itu: Bulan, Tanggal PO, Supplier, No. PO, No. catatan, Kategori, Ukuran, Gramatur, Bahan, Dipesan, Harga/lbr, **Nilai** (rumus Dipesan × Harga), Diterima, **Sisa** (rumus), Status |
| EF, SF | Sama dengan PO, hanya kategori itu |
| Dokumen DP | Satu baris per PO: **Nilai PO** (rumus dari lembar PO), DP diminta, **DP 50% hitung** (rumus), **Selisih DP** (rumus), Status |
| Barang masuk | Seperti sebelumnya (lihat di bawah) |
| Stok | Bahan aktif, stok saat file dibuat, satuan |
| Riwayat PO | Semua PO dari awal, kolom sama dengan PO |
| Rekap bulan | Per bulan: jumlah PO, EF dan SF (lbr), nilai, DP diminta, diterima. Angka lembar dan nilai **rumus** dari Riwayat PO |

Status baris PO: Lengkap / Sebagian (sisa X lembar) / Belum diterima,
`Dibatalkan`, atau `Diterima (lama)` untuk PO lama yang sudah ditutup.
Sisa PO yang dibatalkan atau ditutup = 0.

**Rumus:** bila Owner mengubah angka (mis. harga atau jumlah dipesan) di
Excel, Nilai, Sisa, Rekap, Dokumen DP dan Rekap bulan ikut berubah. Angka
hasil rumus juga sudah tersimpan di file, jadi tetap terlihat di HP yang
tidak menghitung ulang. Teks dari form tidak pernah dijalankan sebagai rumus.

Lembar PO hanya muncul bila tabel PO sudah ada di server (migrasi 0018).

### Lembar Barang masuk

Satu baris per barang di surat jalan, urut waktu dicatat.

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

Angka disimpan sebagai angka (bisa dijumlah), tanggal sebagai tanggal.

## Pemasangan di server

Tidak ada migrasi, pengaturan, atau paket Python baru (file Excel dibuat
dengan pustaka bawaan Python). Aktif bersama barang masuk.

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| X1 | Ambil kode terbaru, restart `aios` | `KODE OK`; `Goods export: enabled` di journal |
| X2 | Telegram: `ekspor` | File Excel terkirim; terbuka di Excel/HP |

8f (file terpadu, PR #388) juga tanpa migrasi:

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| E1 | Ambil kode terbaru, restart `aios` | `KODE OK`, `active` |
| E2 | Telegram: `ekspor` | File `aios-rekap-2026-12.xlsx`; lembar Rekap, PO, EF, SF, Dokumen DP, Barang masuk, Stok, Riwayat PO, Rekap bulan |
| E3 | Di Excel, ubah satu Harga/lbr di lembar Riwayat PO | Nilai baris itu dan Rekap bulan ikut berubah (jangan disimpan) |
| E4 | Telegram: `ekspor po`, `ekspor stok`, `ekspor harga`, `ekspor barang masuk` | Masing-masing satu file dengan satu lembar |

Mematikan: kembali ke kode sebelumnya. Tidak ada data yang berubah.
