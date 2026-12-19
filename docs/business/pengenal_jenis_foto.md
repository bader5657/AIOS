# Pengenal jenis foto (rencana Q1)

Status: **disetujui Owner dengan tiga keputusan** (2026-12-15). Q1a, Q1b, dan Q1c
dibuat dalam satu PR (menunggu Owner), mati sampai `AIOS_PHOTO_CLASSIFIER_ENABLED=1`.
Lihat "Cara kerja (kode Q1a–Q1c)" di bawah.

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
5. Bila tebakan tidak yakin, atau bot tidak paham maksud Owner, bot bertanya
   dan memberi usulan pilihan (misalnya: update stok, catat barang masuk,
   atau lainnya). Bot tidak menebak sendiri.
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
menentukan tujuan, tetapi itu tahap berikutnya dan tidak termasuk Q1.

## Tahapan

| Kode | Pekerjaan | Hasil yang diharapkan |
|---|---|---|
| Q1a | Pengenal jenis foto dengan tombol Ya / Ubah, memakai AI yang sudah ada; belum tersambung ke pembaca | Uji dengan beberapa contoh surat jalan, nota, PO, dan bukti transfer (contoh uji disimpan di luar repo) |
| Q1b | Tebakan tersambung ke pembaca foto yang ada; tanpa keterangan, foto tidak lagi hanya diarsipkan | Foto tanpa keterangan dibaca setelah Ya |
| Q1c | Jalur keuangan: bukti transfer dan mutasi hanya AI lokal, dengan tes yang memastikan tidak ada panggilan ke Claude | Tes otomatis lulus; tidak ada data keuangan keluar server |
| Q1d | Pemasangan di server oleh Owner, dengan langkah uji di web (PK1–PK4 di bawah) | Owner mengirim empat jenis foto dan semua jalurnya benar |

## Keputusan Owner (2026-12-15)

1. **Ya.** Tebakan selalu ditampilkan dulu dengan tombol **Ya / Ubah**.
2. **Ya, harus di server.** Bukti transfer dan mutasi bank hanya dibaca AI
   lokal di server, tidak pernah ke Claude.
3. **Bot bertanya dulu bila tidak paham maksud Owner.** Bot tidak menebak
   sendiri. Ia menanyakan maksudnya, lalu memberi usulan pilihan yang bisa
   dipilih Owner. Contoh: "Maksud Anda: update stok, catat barang masuk, atau
   lainnya?" Pilihan Owner menjadi tindakan berikutnya.

Dengan keputusan 3, bot tidak mencatat hasil tebakan untuk memperbaiki diri
sendiri. Pilihan Owner yang diambil tetap dicatat seperti catatan biasa.
Pencatatan hasil tebakan untuk perbaikan belum disetujui dan tidak dikerjakan.

## Cara kerja (kode Q1a–Q1c)

- Hanya foto **tanpa keterangan** dari Owner atau anggota aktif, di chat
  pribadi, setelah semua perintah lain tidak mengambilnya. Foto berketerangan
  tetap seperti sekarang. Foto yang diteruskan (forward) dan foto orang lain
  tetap diarsipkan seperti sekarang.
- Dilihat oleh **AI lokal saja** (Ollama di server), tidak pernah Claude atau
  AI Router. AI hanya menyebut jenisnya dan judul kertas; tidak diminta
  menyalin nama, nominal, atau nomor rekening.
- Model: `qwen3.5:4b` (Owner 2026-12-15: "sesuaikan sendiri mana yang paling
  cepat"). Model ini sudah dipakai Otak dan biasanya sudah ada di memori, jadi
  tidak perlu memuat model kedua; gambar diperkecil ke 768 piksel. Menyebut
  jenis kertas tidak perlu menyalin angka, jadi model kecil cukup. Pembaca
  yang menyalin isi (surat jalan, nota, PO, bukti transfer) tetap memakai
  modelnya sendiri. Ganti dengan `AIOS_PHOTO_CLASSIFIER_MODEL` bila perlu.
- Jawaban: "Foto ini sepertinya … Tekan Ya, Ubah, atau Batal." Bila AI tidak
  yakin, menjawab "lainnya", atau gagal, bot bertanya dan memberi pilihan
  (surat jalan, nota penjualan, PO, bukti transfer, mutasi bank, Batal).
- Ya / pilihan: untuk surat jalan, nota, dan PO bot menulis **Maksud Anda**
  dulu dengan Jalankan / Batal, atau bertanya dengan paling banyak 4 tombol
  bila maksudnya tidak jelas (`rekomendasi_tindakan.md`, langkah 2). Setelah
  Jalankan (atau langsung untuk bukti transfer), foto masuk ke pembaca yang
  sudah ada seperti foto dengan keterangan `barang masuk`, `baca nota`,
  `jual langsung`, `catat po`, atau `bukti transfer`.
  Pembacanya memeriksa akses lagi dan menampilkan pratinjau sendiri.
- Bukti transfer (Q1c): dibaca pembaca bukti transfer, juga hanya AI lokal
  (`keuangan.md`, "Bukti transfer dari foto"). Tes memastikan pembaca cepat
  tidak dipanggil.
- Mutasi bank: foto tidak dibaca; bot memberi cara impor PDF e-Statement.
- Foto tanpa keterangan yang dilihat pengenal tidak lagi masuk arsip file
  umum. Foto dan pilihannya disimpan di memori bot 1 jam (hilang bila bot
  dimulai ulang). Tebakan tidak dicatat.
- Belum termasuk: foto berketerangan yang bertentangan dengan isinya (butir 6
  di atas); keterangan tetap diikuti seperti sekarang.

## Pemasangan Q1d (lewat web)

Owner 2026-12-18: "Lakukan semua bertahap" (Q1d dikerjakan pertama). Telegram
sekarang hanya laporan (W2), jadi uji dilakukan di web.

- Web: unggah foto di halaman **💬 Ketik perintah** dengan **keterangan
  kosong**. Kalau keterangan diisi (atau halaman mengisinya sendiri, misalnya
  Barang masuk), pengenal tidak dipakai.
- Selama bot bekerja, halaman dimuat ulang sendiri tiap 5 detik. Ini berlaku
  sejak foto dikirim sampai bot menjawab (paling lama 1 menit), dan selama
  pesan terakhir bot berbunyi "tidak perlu kirim ulang" (paling lama 12 menit).
  Ini berlaku untuk semua pembaca foto, bukan hanya pengenal.

| Langkah | Yang dilakukan | Hasil yang benar |
|---|---|---|
| PK1 | Ambil kode terbaru dan restart | `KODE OK`, `active` |
| PK2 | Pastikan model `qwen3.5:4b` ada di Ollama | angka `1` |
| PK3 | Cadangkan `runtime.env`, tambah `AIOS_PHOTO_CLASSIFIER_ENABLED=1` (`sudo tee -a`), restart | `Photo kind (uncaptioned photos): enabled (local AI only)` di journal |
| PK4 | Di web, 💬 Ketik perintah: unggah foto surat jalan, nota, PO, dan bukti transfer tanpa keterangan, satu per satu | setiap foto ditebak dengan Ya / Ubah / Batal; setelah Ya, pembaca yang benar berjalan |

Hasil uji Owner 2026-12-18: PK1–PK3 lulus. Foto surat jalan tanpa keterangan
ditebak benar ("tertulis SURAT JALAN"). PDF e-Statement tanpa keterangan
belum terbaca, karena pengenal hanya melihat foto. Itu diperbaiki di Q1e.

**Q1e (web):** berkas tanpa keterangan yang tidak dibaca siapa pun (PDF, atau
foto bila pengenal mati atau tidak yakin) disimpan sementara di memori web,
satu per halaman, paling lama 30 menit. Bot lalu bertanya "Berkas ini apa?"
dengan tombol:
- PDF: 🏦 Impor e-Statement BCA, Surat jalan, Nota penjualan, PO, Daftar produk.
- Foto: Surat jalan, Nota penjualan, PO, Bukti transfer, Daftar produk.
- Keduanya juga punya tombol Batal.

Tombol yang ditekan mengirim berkas yang sama ke pembacanya, dengan keterangan
yang cocok (misalnya `impor bca`). Berkas tidak perlu dikirim ulang. Pembaca
tetap memeriksa akses dan menampilkan pratinjau. Kalau keterangan diisi tetapi
tidak dikenali, pesannya tetap meminta keterangan yang benar.

Q1e dipasang 2026-12-19 (PE1: KODE OK, active). PK4 lulus 2026-12-19: foto
surat jalan, nota, PO, dan bukti transfer tanpa keterangan ditebak benar, dan
PDF e-Statement lewat tombol 🏦 Impor e-Statement BCA berjalan. Q1 selesai.

Mematikan lagi: hapus baris itu dari `runtime.env` (atau ubah jadi `=0`),
lalu restart.

## Catatan

- Contoh uji tidak disimpan di repo, karena berisi nama pelanggan dan nominal.
- Dokumen ini dibuat sebelum kode. Pengerjaan Q1a mulai setelah Owner menjawab
  tiga pertanyaan di atas.
