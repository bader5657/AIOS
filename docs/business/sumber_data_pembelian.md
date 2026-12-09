# Sumber data: rekap pembelian bahan (dari Owner)

Dicatat 2026-12-09. Owner menyerahkan file Excel **"Shoegabox - Rekap Pembelian
Bahan Oktober 2026"** (asli di Google Sheets milik Owner). Dokumen ini hanya
mencatat **susunan** file itu. Angka, harga, nama pemasok dan link foto
**tidak** disimpan di repo, karena itu data keuangan bisnis. File aslinya tetap
di Google Drive Owner. Bila dibutuhkan, minta Owner mengirim salinan terbaru.

## Kegunaan (keputusan Owner 2026-12-09)

1. Acuan untuk **No 7** (produk dan resep), **No 8** (laporan pembelian) dan
   **No 9** (HPP).
2. Data awal, supaya produk dan resep tidak perlu diketik ulang dari nol.
3. **Data latih / contoh** untuk pekerjaan lain dan untuk agen AI berikutnya
   (lihat harapan jangka panjang HPP di `rencana_pengembangan.md`).
4. Bentuk laporan pembelian No 8 boleh meniru file ini.

## Isi file (7 tab)

| Tab | Isi | Kolom penting |
|---|---|---|
| EF | Pesanan lembar E-flute, satu baris per barang di PO | ID baris, ID foto, Tanggal PO, Bahan, Ukuran (mm), Gramatur, Dipesan (lbr), Harga/lbr, Nilai baris, Out/lbr, Potensi pcs, Potensi kodi, Bahan/pcs, Bahan/kodi, Diterima, Sisa, Status penerimaan, Sumber foto, Catatan |
| SF | Sama seperti EF untuk Single Face; konversi ke kardus (out) belum diisi | sama seperti EF |
| Rekap | Ringkasan pembelian satu bulan per ukuran | Ukuran, Gramatur, Dipesan, Diterima, Sisa, Status data, Out per lembar, Potensi pcs/kodi |
| PO | Rincian PO satu bulan ke pabrik | ID baris internal, Tanggal PO, Ukuran, Flute, Gramatur, Dipesan, Diterima, Bukti, Sisa, Harga/lbr, Nilai PO, Invoice, Konfirmasi pemasok, Jadwal kirim, Status, Out per lembar, Potensi pcs |
| Riwayat Foto | Semua baris order yang dibaca dari foto PO (Juli 2025 sampai Oktober 2026) | sama seperti EF |
| Dokumen Foto | Satu baris per foto PO | Nilai order, DP 50% diminta, DP 50% hitung, Selisih DP, Dibayar, Bukti transfer |
| Rekap Foto | Ringkasan per bulan | Dokumen, EF/SF (lbr), Nilai, DP diminta, Potensi pcs/kodi |

## Arti untuk resep dan HPP

- **Resep tahap pertama** sudah ada di file ini: ukuran lembar + gramatur +
  **out per lembar** (1 atau 2). Resep tidak perlu gambar; cukup form ketikan.
  Foto produk boleh ditambahkan nanti sebagai pilihan (disimpan saja, tidak
  dibaca AI).
- **Biaya bahan per pcs** = harga per lembar ÷ out. Contoh: out 2 berarti
  setengah harga lembar per pcs. 1 kodi = 20 pcs.
- Ukuran bisa ditulis terbalik (mis. 920x510 dan 510x920 adalah lembar yang
  sama); pencocokan harus memperhatikan ini.
- Gramatur (mis. K150/M125/M125 dan K125/M125/M125) membedakan harga, jadi
  bahan = ukuran **dan** gramatur.

## Catatan pemeriksaan (belum dikerjakan)

File itu sendiri mencatat beberapa DP yang diminta berbeda dari hitungan 50%,
dan satu baris yang harganya kosong. Pemeriksaan angka dapat dikerjakan bila
Owner meminta.
