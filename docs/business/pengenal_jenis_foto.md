# Pengenal jenis foto (rencana P1)

Status: **menunggu persetujuan Owner** (dicatat 2026-12-15). Belum ada kode.

## Masalahnya

Sekarang bot memilih cara membaca foto dari **keterangan (caption)**:

| Keterangan | Dibaca sebagai |
|---|---|
| `barang masuk` | Surat jalan |
| `baca nota`, `pesanan` | Nota penjualan (pesanan) |
| `jual langsung` | Nota tunai |
| `catat po` | Form PO |
| tanpa keterangan | Hanya diarsipkan, tidak dibaca |

Bot tidak melihat isi foto untuk menentukan jenisnya. Akibatnya, foto yang
keterangannya salah dibaca dengan cara yang salah. Contoh: kertas yang
bertulisan **SURAT JALAN** dikirim dengan keterangan `baca nota`, sehingga
dibaca sebagai nota pesanan.

## Yang diusulkan

Owner ingin cukup mengirim foto, tanpa menjelaskan panjang. Alurnya:

1. Foto dikirim. Keterangan boleh kosong, atau tetap seperti sekarang.
2. Pengenal jenis membaca judul dan bentuk kertas, lalu memilih salah satu:
   surat jalan, nota penjualan, PO, bukti transfer, mutasi bank, atau
   tidak jelas.
3. Bot menampilkan tebakannya dengan tombol, misalnya:
   "Ini surat jalan. Baca sebagai barang masuk?" dengan tombol **Ya** dan **Ubah**.
4. Setelah **Ya**, foto masuk ke pembaca yang sudah ada. Hasil bacaannya tetap
   lewat pratinjau dengan tombol Simpan dan Batal. Tidak ada yang tersimpan
   hanya karena tebakan.
5. Bila tebakan tidak yakin, bot langsung meminta Owner memilih jenisnya.
6. Bila keterangan (caption) bertentangan dengan tebakan, bot bertanya dulu.

Pengenal hanya memilih jalur. Ia tidak menyimpan apa pun dan tidak mengubah
stok, keuangan, atau pesanan.

## Aturan yang tidak boleh dilanggar

- **Bukti transfer dan mutasi bank hanya dibaca AI lokal di server**
  (Ollama). Tidak boleh dikirim ke Claude (Anthropic). Aturan ini berasal dari
  keputusan Owner: data keuangan tetap di server sendiri.
- Surat jalan, nota, dan PO boleh memakai jalur yang sekarang (AI Router,
  dengan cadangan AI lokal).
- Keterangan (caption) yang sudah dikenal tetap berfungsi. Tidak ada perintah
  yang dihapus.
- Foto yang tidak jelas tetap ditolak dengan pesan biasa. Tidak ada yang
  disimpan.
- Hasil tebakan dan pilihan Owner boleh dicatat (jenis dan hasilnya saja, tanpa
  nama pelanggan, nominal, atau nomor rekening) untuk memperbaiki pengenal.

## Peran Otak

Otak (`otak_admin.md`) hanya mengubah kalimat teks menjadi perintah. Otak
**tidak** membaca foto. Pengenal jenis foto dibuat sebagai langkah sendiri di
depan pembaca foto. Setelah jenisnya diketahui, Otak bisa dipakai untuk
menentukan tujuan, tetapi itu tahap berikutnya dan tidak termasuk P1.

## Tahapan

| Kode | Pekerjaan | Hasil yang diharapkan |
|---|---|---|
| P1a | Pengenal jenis foto dengan tombol Ya / Ubah, memakai AI yang sudah ada; belum tersambung ke pembaca | Uji dengan beberapa contoh surat jalan, nota, PO, dan bukti transfer (contoh uji disimpan di luar repo) |
| P1b | Tebakan tersambung ke pembaca foto yang ada; tanpa keterangan, foto tidak lagi hanya diarsipkan | Foto tanpa keterangan dibaca setelah Ya |
| P1c | Jalur keuangan: bukti transfer dan mutasi hanya AI lokal, dengan tes yang memastikan tidak ada panggilan ke Claude | Tes otomatis lulus; tidak ada data keuangan keluar server |
| P1d | Pemasangan di server oleh Owner, dengan langkah uji di Telegram | Owner mengirim empat jenis foto dan semua jalurnya benar |

## Pertanyaan untuk Owner

1. Apakah tebakan selalu ditampilkan dulu dengan tombol **Ya / Ubah**, atau
   ada jenis yang langsung diproses? Saran: selalu tampilkan dulu.
2. Setujui bukti transfer dan mutasi bank hanya dibaca AI lokal?
3. Setujui pencatatan hasil tebakan (jenis dan hasilnya saja) untuk memperbaiki
   pengenal?

## Catatan

- Contoh uji tidak disimpan di repo, karena berisi nama pelanggan dan nominal.
- Dokumen ini dibuat sebelum kode. Pengerjaan P1a mulai setelah Owner menjawab
  tiga pertanyaan di atas.
