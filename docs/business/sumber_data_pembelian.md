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
- Ukuran kadang ditulis terbalik oleh Owner (mis. 920x510 dan 510x920 adalah
  lembar yang **sama**, hanya beda urutan tulis); pencocokan harus
  menganggap keduanya satu ukuran.
- Gramatur (mis. K150/M125/M125 dan K125/M125/M125) membedakan harga, jadi
  bahan = ukuran **dan** gramatur.

## Catatan pemeriksaan (tidak wajib)

Keputusan Owner (2026-12-09): data yang salah, janggal atau belum pasti di
file ini **tidak dijadikan acuan** untuk sekarang. Data itu hanya **pengingat**
dan **data latih**: contoh nyata kesalahan yang perlu dikenali nanti (harga
tidak terbaca, DP yang tidak sama dengan 50%, ukuran terbalik). Memeriksa atau
membetulkannya tidak wajib.

Contoh yang tercatat di file:

- Satu baris order lama yang harganya kosong karena tulisan harga di foto
  tidak jelas (dua kemungkinan angka). DP yang diminta untuk foto itu memberi
  petunjuk angka ketiga, jadi harga baris itu belum pasti.
- Baris PO bulan terakhir yang harganya kosong karena belum ada catatan harga
  atau invoice dari pemasok (bukan salah tulis).
- Beberapa DP yang diminta berbeda dari hitungan 50%.

## Permintaan Owner: peringatan tulisan kurang jelas (2026-12-09, dikerjakan nanti)

Owner meminta: ke depan, bila ada **tulisan kurang jelas** atau **kemungkinan
salah tulis (human error)**, bot **memberi peringatan saja** (tidak menolak)
kepada yang bertugas, yaitu Owner atau Admin yang sedang mencatat.

Yang sudah ada (6a, aktif): peringatan di pratinjau barang masuk untuk surat
jalan ganda, harga beda lebih dari 20%, dan jumlah tidak biasa. Pencatatan
oleh Admin / Karyawan sudah diberitahukan ke Owner.

Usulan tambahan (1 dan 2 dikerjakan sebagai G1 pada 2026-12-09, kecuali coli x isi yang sudah ditolak oleh form; 3 menunggu No 8/9):

1. **Baca foto menandai tulisan yang tidak pasti.** AI diminta menandai angka
   atau tanggal yang sulit dibaca (mis. 1.829 atau 1.839). Pratinjau
   menulis: "Perhatian: harga/jumlah/tanggal baris N kurang jelas di foto,
   cocokkan dengan kertasnya."
2. **Peringatan salah tulis yang umum**: ukuran yang biasanya ditulis
   kebalikannya, gramatur yang belum pernah dipakai untuk ukuran itu, dan coli
   x isi yang tidak sama dengan jumlah.
3. **Nanti untuk PO/DP** (bersama No 8/9): DP yang diminta tidak sama dengan
   50% dari nilai order; harga yang belum ada.
