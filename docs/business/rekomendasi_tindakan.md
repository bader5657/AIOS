# Rekomendasi tindakan untuk foto tanpa keterangan (Q2)

Status: **menyala di server 2026-12-20** (Tahap B, Q2-1:
`AIOS_PHOTO_RECOMMENDATION_ENABLED=1`, journal `Photo recommendation: enabled`;
disetujui Owner). Uji R1 dan R2 lulus di web.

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

Q2 dibangun di atas pengenal jenis foto Q1 (`pengenal_jenis_foto.md`, PR #447).
Owner memilih "Pakai 448" (2026-12-14): Q2 memakai pengenal Q1 dan tidak
punya penebak jenis sendiri.

1. Foto dikirim **tanpa keterangan**. Q1 menebak jenisnya dengan AI lokal di
   server, lalu bertanya: **Ya / Ubah / Batal**.
2. Setelah Ya (atau memilih jenis), untuk surat jalan, nota, dan PO bot
   menulis **Maksud Anda** dulu, seperti Otak (`otak_admin.md`):
   - **Maksud jelas** (satu perintah cocok): surat jalan → `barang masuk`,
     PO → `catat po`.
     ```
     🧠 Maksud Anda:
     barang masuk
     [✅ Jalankan] [❌ Batal]
     ```
   - **Maksud tidak jelas** (lebih dari satu perintah bisa dimaksud): bot
     bertanya dengan paling banyak 4 tombol, termasuk Batal. Nota →
     Pesanan (`baca nota`) / Nota tunai (`jual langsung`) / Batal. Bot tidak
     menebak.
   - **Bukti transfer dan mutasi bank**: tidak ada tombol Jalankan. Keduanya
     tetap mengikuti jalur Q1, tidak berubah.
   - Tombol berlaku 10 menit, sekali pakai, hanya untuk pengirim foto. Peran
     diperiksa lagi saat ditekan. Batal: foto tidak dibaca, tidak ada yang
     dicatat.
   - Jalankan meneruskan foto lewat jalur perintah yang sudah ada, sama
     seperti foto dengan keterangan itu. Bila Q2 menyala dan perintahnya
     `barang masuk`, `baca nota`, atau `catat po`, foto masuk ke Q2 (langkah
     3 dan seterusnya). `jual langsung` langsung ke pembaca nota tunai.
3. Isi foto dibaca dengan pembaca yang sudah ada untuk kertas itu, sama
   seperti foto dengan keterangan (Claude dulu, AI lokal sebagai cadangan),
   karena jenisnya sudah dipastikan pengirim. PO hanya dibaca bila pengirimnya
   Owner atau Admin. Kertas dengan barang lebih dari batas satu catatan tidak
   dicatat; bot menyarankan form dibagi dua.
4. Hanya Owner, Admin, dan Karyawan yang dilayani.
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
foto, dan hanya sekali tekan. Foto baru menutup pertanyaan foto sebelumnya. Hak akses tetap seperti biasa: PO hanya Owner
dan Admin.

## Yang tidak berubah

- Foto dengan keterangan (`barang masuk`, `baca nota`, `pesanan`,
  `jual langsung`, `catat po`, `baca produk`) tetap seperti sebelumnya.
- Bila Q2 dimatikan, Q1 berjalan persis seperti sebelumnya (setelah Ya, foto
  langsung ke pembacanya dengan tombol Simpan).

## Menyalakan di server

Tambahkan di `runtime.env`, lalu mulai ulang bot:

```
AIOS_PHOTO_RECOMMENDATION_ENABLED=1
```

Syarat: barang masuk, baca foto, dan pengenal jenis foto sudah aktif
(`AIOS_GOODS_RECEIPT_ENABLED=1`, `AIOS_GOODS_RECEIPT_PHOTO_ENABLED=1`,
`AIOS_PHOTO_CLASSIFIER_ENABLED=1`). Di journal muncul
`Photo recommendation: enabled`. Tanpa migrasi baru.

## Uji di server (R1 dan R2 lulus 2026-12-20 di web; R3–R6 dicoba saat ada fotonya)

| Kode | Langkah | Hasil yang diharapkan |
|---|---|---|
| R1 | Kirim foto surat jalan dari supplier yang sudah terdaftar, tanpa keterangan, lalu tekan Ya | Rekomendasi "catat barang masuk" dan pratinjau dengan Jalankan / Batal (lulus 2026-12-20) |
| R2 | Tekan Batal | Tidak ada barang masuk, stok sama (lulus 2026-12-20) |
| R3 | Kirim foto nota pelanggan terdaftar, tanpa keterangan | Rekomendasi pesanan, pratinjau dengan Jalankan |
| R4 | Foto dengan nama supplier yang ditulis berbeda | Bot bertanya dan menawarkan nama mirip |
| R5 | Foto bukti transfer tanpa keterangan, tekan Ya | Jalur bukti transfer Q1 seperti biasa, tanpa rekomendasi Q2 |
| R6 | Foto dengan keterangan `barang masuk` | Sama persis seperti sebelumnya |
