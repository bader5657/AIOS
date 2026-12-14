# Rekomendasi tindakan untuk foto tanpa keterangan (Q2)

Status: **kode selesai (PR berikut), belum dipasang di server**. Fitur mati
sampai Owner menyalakan `AIOS_PHOTO_RECOMMENDATION_ENABLED=1`.

## Permintaan Owner (2026-12-14)

Untuk surat jalan, nota, dan PO yang sudah dibaca bot tetapi belum punya
keterangan, bot merekomendasikan tindakan:

1. Nama supplier, pelanggan, produk, dan bahan dicocokkan dengan daftar di
   database server, bukan dengan file dari chat.
2. Tindakan:
   - surat jalan dari supplier yang cocok → catat barang masuk (stok bertambah);
   - nota untuk pelanggan yang cocok → pesanan dari nota;
   - PO dari supplier yang cocok → catat PO;
   - nama tidak cocok → bot bertanya dulu dan menawarkan nama yang mirip.
3. Rekomendasi tampil dengan tombol **Jalankan** dan **Batal**. Tidak ada
   yang tersimpan sebelum tombol ditekan.
4. Bila nama cocok di dua daftar (supplier dan pelanggan), bot bertanya dulu.
5. Perintah yang sudah ada tidak berubah perilakunya.

## Alurnya

1. Foto dikirim **tanpa keterangan**. Seperti sebelumnya, foto diarsipkan dan
   bot menjawab "AIOS menerima input".
2. Hanya untuk Owner, Admin, dan Karyawan: bot menanyakan jenis kertas ke
   **AI lokal di server** (bukan Claude). Jadi bukti transfer dan mutasi bank
   tidak pernah keluar dari server.
3. Bukan surat jalan, nota, atau PO → bot hanya memberi tahu jenisnya; tidak
   ada yang dibaca lagi.
4. Surat jalan, nota, atau PO → isi foto dibaca dengan petunjuk baca yang
   sudah ada untuk kertas itu, **juga oleh AI lokal**. Jenisnya hanya tebakan,
   jadi bukti transfer yang salah tebak pun tidak keluar dari server. Akibatnya
   lebih lambat (bisa beberapa menit). Foto dengan keterangan tetap dibaca
   Claude seperti biasa. PO hanya dibaca bila pengirimnya Owner atau Admin.
   Kertas dengan barang lebih dari batas satu catatan tidak dicatat; bot
   menyarankan form dibagi dua.
5. Nama dicocokkan dengan daftar:
   - **Supplier**: nama dan ejaan yang sudah dikenal (daftar supplier).
   - **Pelanggan**: nama, atau nama dengan kota bila ada dua pelanggan senama.
   - **Produk** (nota): nama produk aktif.
   - **Bahan** (surat jalan): nama di stok; lembaran ditulis seragam dulu
     seperti saat barang masuk biasa ("Sheet E Flute 565x700" = "SH EF 700x565").
6. Bila ada yang tidak cocok, bot bertanya satu per satu, dengan tombol nama
   yang mirip:
   - supplier tidak ada → pilih nama mirip, atau **Supplier baru**;
   - pelanggan tidak ada → pilih nama mirip; bila belum terdaftar, Batal lalu
     `catat pelanggan`;
   - produk tidak ada → pilih nama mirip; bila belum ada, Batal lalu daftarkan;
   - bahan tidak ada tetapi ada yang mirip (ukuran sama) → pilih, atau
     **Bahan baru**. Bahan tanpa nama mirip cukup ditulis "bahan baru".
7. Bila nama ada di daftar supplier **dan** daftar pelanggan, atau jenis
   kertas tidak cocok dengan daftarnya (mis. "nota" tetapi namanya supplier),
   bot bertanya: **Barang masuk** atau **Pesanan**. Pilihan lain membuat foto
   dibaca ulang sebagai kertas itu.
8. Semua cocok → bot menulis rekomendasinya, lalu menampilkan pratinjau yang
   sama seperti biasa dengan tombol **Jalankan** dan **Batal**. Jalankan sama
   dengan Simpan yang sudah ada (pemeriksaan, peringatan, dan hak akses sama).

Pertanyaan dan tombolnya berlaku 15 menit, hanya untuk orang yang mengirim
foto, dan hanya sekali tekan. Foto baru menutup pertanyaan foto sebelumnya.
Foto yang gagal diarsipkan tidak diberi rekomendasi. Hak akses tetap seperti biasa: PO hanya Owner
dan Admin.

## Yang tidak berubah

- Foto dengan keterangan (`barang masuk`, `baca nota`, `pesanan`,
  `jual langsung`, `catat po`, `baca produk`) tetap seperti sebelumnya.
- Foto tanpa keterangan tetap diarsipkan dengan jawaban yang sama.
- Bila fitur dimatikan, tidak ada yang berbeda sama sekali.

## Hubungan dengan Q1 (pengenal jenis foto)

Q2 memakai tebakan jenis yang paling sederhana: AI lokal memilih satu jenis.
Tombol **Ubah** dari rencana Q1 belum ada; bila jenisnya salah, tekan Batal
lalu kirim ulang foto dengan keterangan. Q1 tetap berlaku sebagai rencana
tersendiri.

## Menyalakan di server

Tambahkan di `runtime.env`, lalu mulai ulang bot:

```
AIOS_PHOTO_RECOMMENDATION_ENABLED=1
```

Syarat: barang masuk dan baca foto sudah aktif (`AIOS_GOODS_RECEIPT_ENABLED=1`,
`AIOS_GOODS_RECEIPT_PHOTO_ENABLED=1`). Di journal muncul
`Photo recommendation: enabled`. Tanpa migrasi baru.

## Uji di server (belum dilakukan)

| Kode | Langkah | Hasil yang diharapkan |
|---|---|---|
| R1 | Kirim foto surat jalan dari supplier yang sudah terdaftar, tanpa keterangan | Arsip, lalu rekomendasi "catat barang masuk" dan pratinjau dengan Jalankan / Batal |
| R2 | Tekan Batal | Tidak ada barang masuk, stok sama |
| R3 | Kirim foto nota pelanggan terdaftar, tanpa keterangan | Rekomendasi pesanan, pratinjau dengan Jalankan |
| R4 | Foto dengan nama supplier yang ditulis berbeda | Bot bertanya dan menawarkan nama mirip |
| R5 | Foto bukti transfer tanpa keterangan | Hanya "terbaca sebagai bukti transfer"; journal tidak menunjukkan `read with Claude` |
| R7 | Catat lama baca AI lokal untuk satu surat jalan tanpa keterangan | Owner menilai apakah lamanya bisa diterima |
| R6 | Foto dengan keterangan `barang masuk` | Sama persis seperti sebelumnya |
