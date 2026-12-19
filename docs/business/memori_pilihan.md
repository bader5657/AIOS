# Memori pilihan Owner (rencana M2)

Status: **disetujui Owner dengan tiga keputusan** (2026-12-16). Kode M2b–M2d selesai
(`memori_pilihan_pemasangan.md`); tabel sudah ada di server (dicek 2026-12-19). Uji web 2026-12-19 lulus
(`ingatan`, `ingat ... = ...` dengan Ya, `lupa ...`). M2 selesai.
Kode dikerjakan di proyek Admin usaha dan Keuangan di Duet (lihat bagian "Keputusan").

## Masalahnya

Bot sering bertanya hal yang sama. Contoh: hasil baca tulisan tangan
menulis "Batlle EF", padahal yang dimaksud "Battle EF". Setiap kali
foto seperti itu masuk, bot bertanya lagi. Pilihan Owner tidak diingat.

## Yang diusulkan

Bot mengingat pilihan Owner untuk dua hal saja:

1. **Ejaan.** Kata hasil baca dan arti yang dipilih Owner.
   Contoh: "Batlle EF" = "Battle EF".
2. **Nama.** Nama pengirim atau penerima yang dipilih Owner.
   Contoh: nama pengirim di transfer = pelanggan terdaftar tertentu.

Bot menampilkan ingatan itu sebelum memakainya, supaya Owner bisa
membenarkannya:

    Saya ingat: "Batlle EF" dibaca sebagai "Battle EF". Pakai ini?
    [Ya] [Ubah]

## Cakupan

- Hanya untuk **Admin usaha** (surat jalan, nota, PO, nama bahan dan
  supplier) dan **Keuangan** (nama pengirim dan penerima transfer).
- Bukan untuk Ingatan sebagai proyek terpisah. Itu nanti.

## Yang disimpan dan yang tidak

Disimpan (di database server):
- kata hasil baca, arti yang dipilih, jenis (ejaan, supplier, pelanggan,
  bahan), tanggal dibuat, dan berapa kali dipakai.

Tidak disimpan:
- nominal uang, nomor rekening, alamat, dan nomor telepon. Ini aturan
  tetap, karena data itu tidak boleh menjadi bagian dari ingatan.

## Di mana berjalan

- Ingatan dibaca dan ditulis oleh bot di server. Tidak ada salinan di
  Duet atau di repo.
- Bila Otak (Claude) perlu tahu ingatan, yang dikirim hanya daftar kata
  dan arti, tanpa nominal, rekening, atau alamat.
- Pembacaan foto tetap seperti sekarang: AI lokal untuk foto keuangan.

## Cara Owner mengatur

- Ingatan dibuat hanya kalau Owner menekan **Ya** pada pilihan yang
  ditampilkan. Bot tidak mengingat sendiri.
- Owner bisa menghapus ingatan dengan perintah `lupa <kata>`.
- Owner bisa melihat daftar ingatan dengan perintah `ingatan`.

## Tahapan

| Kode | Pekerjaan | Hasil yang diharapkan |
|---|---|---|
| M2a | Dokumen ini disetujui Owner | Keputusan tertulis |
| M2b | Tabel ingatan di database dan tes dengan data uji | Tes lulus, tidak ada data asli |
| M2c | Tanya-ingat di alur surat jalan, nota, PO, dan transfer | Owner menekan Ya, lalu bot tidak bertanya lagi untuk kata yang sama |
| M2d | Perintah `ingatan` dan `lupa <kata>` | Owner bisa melihat dan menghapus ingatan |

## Keputusan Owner (2026-12-16)

1. **Ya.** Bot mengingat hanya kalau Owner menekan Ya.
2. **Ya.** Untuk nama pengirim dan penerima, hanya nama yang disimpan, tanpa nominal dan rekening.
3. **Ya.** Kode dikerjakan di proyek Admin usaha dan Keuangan di Duet, dengan syarat yang sama seperti
   sebelumnya: tidak ada data asli di Duet, dan pembacaan foto keuangan tetap AI lokal di server.

## Pertanyaan untuk Owner (sudah dijawab, dipertahankan untuk catatan)

1. Setuju bot hanya mengingat kalau Owner menekan Ya?
2. Untuk nama pengirim dan penerima transfer, setuju bot mengingat
   nama saja, tanpa nominal dan rekening?
3. Setuju kode ini dikerjakan di proyek Admin usaha dan Keuangan di
   Duet, dengan syarat yang sama seperti sebelumnya?

## M3: "biasanya" dari catatan (R1e-1, Owner 2026-12-19)

Bagian dari rancangan Ingatan yang lengkap (lapis M2, M3, M4 dan hubungannya
dengan semua agent): `ingatan.md`.

Owner 2026-12-19 menyetujui R1e (`orkestrator.md`). M3 adalah ingatan untuk
pilihan yang sering diulang. Supaya tetap sesuai keputusan M2 (bot tidak
mengingat sendiri), M3 **tidak menyimpan apa pun**: "biasanya" dihitung
langsung dari catatan yang sudah disimpan Owner atau Admin.

- **Supplier biasa untuk bahan:** supplier yang paling sering mengirim bahan
  itu (paling sedikit 2 surat jalan, surat jalan batal tidak dihitung).
  Tampil di Ringkasan web, tabel 🚨 Stok bahan menipis, kolom "Biasanya dari".
- **Cara bayar biasa pelanggan:** tunai atau transfer yang paling sering
  dipakai pelanggan itu (paling sedikit 2 pembayaran, yang batal tidak
  dihitung). Tampil di isian ➕ Tambah pembayaran, di pilihan pesanan:
  "biasanya transfer".
- Hanya petunjuk. Tidak ada yang terisi atau tersimpan sendiri; Owner tetap
  memilih dan menekan simpan seperti biasa.
- Tidak ada nominal, rekening, alamat, atau nomor telepon. Tanpa migrasi.
