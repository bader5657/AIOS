# Baca foto nota penjualan (rencana No 10b-3)

Keputusan Owner 2026-12-10: nota penjualan harian ditulis tangan, dan foto
nota itu boleh dibaca bot. Seperti foto surat jalan dan PO, **tidak ada yang
tersimpan sebelum tombol Simpan ditekan**.

## Cara pakai

| Kirim di Telegram | Hasil | Siapa |
|---|---|---|
| Foto nota dengan keterangan `baca nota` atau `pesanan` | Form `Pesanan:` (tempo 30 hari bila tidak ditulis) | Owner, Admin, Karyawan |
| Foto nota dengan keterangan `jual langsung` | Form `Jual langsung:` (dibayar tunai saat itu) | Owner, Admin, Karyawan |
| Balas foto yang sudah terkirim dengan `baca nota` / `jual langsung` | Sama | Owner, Admin, Karyawan |

Langkah bot:

1. Membaca foto: AI Router dulu, AI lokal sebagai cadangan.
2. Mengirim form hasil baca, misalnya:
   ```
   Pesanan:
   Pelanggan: Irfan (Daleman)
   Tanggal: 10-12-2026
   Barang:
   Inner EF Pelangi; 40 kodi; 30.000
   Inner EF Lea; 50 kodi; 47.000
   ```
3. Mengirim pratinjau: pelanggan, baris dengan hitungannya, total, dan
   peringatan, dengan tombol **✅ Simpan** dan **❌ Batal**. Berlaku 15 menit.
4. Simpan mencatat pesanan seperti form yang diketik. Owner mendapat
   pemberitahuan bila orang lain yang mencatat.

Ada yang salah: salin teks form, perbaiki, lalu kirim. Form yang diketik
langsung tersimpan.

## Kolom nota yang dibaca

Nota Suplier Box mempunyai kolom: **Banyaknya**, **Nama Barang**, **Isi coli**
(dua kolom: **coli** dan **Lembar**), **Harga satuan** dan **Jumlah**.

Keputusan Owner 2026-12-10: **kolom Banyaknya menjadi acuan hitungan**, dengan
pilihan kodi, lembar atau box, lalu dikalikan harga satuan. Kolom Isi coli
hanya keterangan pengepakan; tidak dicocokkan, karena coli terakhir sering
berisi sisa.

| Banyaknya | Isi coli: coli / Lembar | Baris form |
|---|---|---|
| `40 kd` | apa saja | `40 kodi` |
| `800 lbr` | apa saja | `800 lembar` |
| `120 box` | apa saja | `120 box` |
| `16 coli` | – / 40 | `16 coli isi 40` |
| kosong | 10 / 100 | `10 coli isi 100` |

Harga satuan mengikuti satuan di kolom Banyaknya: per kodi untuk `40 kd`, per
lembar untuk `800 lbr`, per box untuk `120 box`.

## Pemeriksaan otomatis (peringatan, tidak menolak)


- Jumlah per baris di nota berbeda dari jumlah × harga: `⚠️ Inner EF
  Pelangi: di nota Rp1.100.000, dihitung Rp1.200.000.`
- Total di nota berbeda dari total hitungan bot.
- Nama produk yang sedikit berbeda (mis. `Inner Ef Pelangy`) dicocokkan ke
  produk terdekat, dengan peringatan.
- Pelanggan yang namanya sama dibedakan dengan tempat yang tertulis di nota
  (mis. `Daleman`).
- Tulisan yang kurang jelas disebutkan, agar dicocokkan dengan kertasnya.
- Tanggal di nota lebih dari 30 hari dari hari ini (uji P-0001: 09-06-2026
  terbaca, padahal pesanan Desember).
- Plafon Rp20 juta, tempo lebih dari 60 hari dan tagihan lewat jatuh tempo,
  seperti pada form pesanan.

Tidak bisa disimpan (tanpa tombol, dengan alasannya):
- pelanggan belum terdaftar;
- produk tidak ada;
- jumlah tidak terbaca.

## Yang tidak dibaca

Nomor HP, alamat, rekening bank, tanda tangan dan stempel tidak diminta dan
tidak disimpan. Hanya isi form yang dipakai.

## Teknis

- `core/app/sales_photo.py`: instruksi dan skema baca, form dari hasil baca.
- `Sales.prepare_read` / `Sales.press`: pratinjau dan tombol (`jn:` / `jnx:`).
  - Draft disimpan di memori bot saja, satu per orang, 15 menit.
  - Bot di-restart: draft hilang, kirim fotonya lagi.
  - Satu draft hanya bisa disimpan sekali.
- Pembaca foto sama dengan surat jalan (`AIOS_GOODS_RECEIPT_PHOTO_ENABLED`, AI Router bila ada kuncinya).
- Tidak ada migrasi dan hak akses baru. Membutuhkan penjualan (0025) dan,
  untuk kodi/ikat, satuan (0026).

## Pemasangan di server

Setelah PR satuan (No 10b-2) dan PR ini di-merge:

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| F1 | Ambil kode terbaru dan restart | `KODE OK`, `active` |
| F2 | Telegram: kirim foto nota dengan keterangan `baca nota` (pelanggan dan produknya sudah terdaftar) | Form hasil baca, lalu pratinjau dengan tombol Simpan |
| F3 | Tekan ❌ Batal | "Dibatalkan, tidak ada yang disimpan." |
