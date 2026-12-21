# Digital Asset Generator (Pembuat Gambar Produk)

Status: **rancangan, menunggu persetujuan Owner** (2026-12-21). Belum ada kode.
Owner 2026-12-21: "susun rancangan Digital Asset Generator".

## Dasar di pondasi

- Blueprint v1, "Short-Term Priorities" nomor 3: **Digital Asset Generator**,
  sesudah Pembuat Konten (selesai 2026-12-21). Blueprint tidak merinci isinya,
  jadi rancangan ini mengikuti kebutuhan sehari-hari: draf konten (KT1) sudah
  ada teksnya, yang belum ada **gambarnya**.
- Official Pipeline: foto masuk lewat Universal Ingestion, **file asli disimpan
  dulu** (`/opt/aios/data/documents/images`), baru diolah. Gambar hasil juga
  disimpan sebagai file; PostgreSQL hanya menyimpan identitas dan lokasinya.
- Core Principle: satu antarmuka. Diminta lewat web (menu atau 💬 Ketik), tidak
  memilih agent.
- Development Rules: "Jangan menambah fondasi baru tanpa kebutuhan nyata". Alat
  pengolah gambar yang dipakai (Pillow) **sudah terpasang** di server.
- Owner 2026-12-20: "fokus kita adalah bisa digunakan setiap hari".

## Yang dibuat lebih dulu (dipakai setiap hari)

### AS1. Foto produk siap posting

Di web, 🏷️ Produk → **🖼️ Gambar** → ➕ Tambah:

1. Unggah foto produk (atau pilih foto produk yang pernah diunggah), pilih
   produk dari daftar.
2. Pilih ukuran (boleh lebih dari satu sekaligus):
   - Instagram/Facebook feed: persegi 1080×1080
   - Story, Reels, TikTok: tegak 1080×1920
   - YouTube thumbnail: lebar 1280×720
3. Pilih gaya: **polos** (foto saja dirapikan), **bingkai** (pinggiran warna
   dengan nama produk), atau **label** (pita tulisan di bawah).
4. Tulisan di gambar dari data AIOS oleh kode: nama produk, ukuran, dan
   "Ready stock" bila stok ada. **Tanpa harga, tanpa telepon, tanpa rekening.**
   Boleh ditambah satu baris tulisan dari Owner (mis. "Promo akhir tahun") atau
   judul dari draf konten.
5. AIOS membuat gambar dalam beberapa detik; Owner mengunduh (📥) lalu memposting
   sendiri, bersama teks dari 📣 Konten.

Gambar dibuat oleh **kode di server** (bukan AI): foto dirapikan (diputar sesuai
kamera, dipotong ke ukuran tanpa gepeng, terang-kontras sedikit dirapikan),
lalu diberi bingkai dan tulisan. **Foto tidak dikirim ke luar server.**

### AS2. Sambungan dengan Pembuat Konten

Di bawah draf konten (KT1) ada tombol **🖼️ Buat gambar**: langsung ke isian AS1
dengan produk, ukuran (sesuai tujuan draf: TikTok/YouTube tegak atau lebar,
Instagram/Facebook persegi) dan judul draf sudah terisi.

### AS3. Simpanan gambar

Halaman 🖼️ Gambar menampilkan gambar yang pernah dibuat (tabel dengan cari, seperti
📣 Konten), bisa diunduh lagi. Gambar hanya ditambah, tidak diubah.

## Usulan tambahan (perlu persetujuan, bukan tahap ini)

- **AS4. Hapus latar belakang** foto produk (latar jadi putih atau warna
  pilihan), memakai alat AI kecil yang berjalan **di server** (sekitar 200 MB,
  beberapa detik per foto, tanpa kartu grafis, foto tidak keluar server). Perlu
  memasang satu paket baru di server.
- **AS5. Katalog produk** satu gambar atau PDF berisi beberapa produk (foto,
  nama, ukuran, ready), **tanpa harga**, untuk dikirim ke pembeli atau
  diposting sebagai carousel.
- Gambar buatan AI (bukan dari foto) dan ide desain kampanye: **Creative
  Agent**, prioritas nomor 4.

## Aturan yang dijaga

- Hanya Owner dan Admin. Gambar tidak mengubah data usaha.
- Tidak ada harga, nomor telepon, rekening, atau alamat di gambar (sama dengan
  Pembuat Konten, Arahan Owner A3).
- Foto asli disimpan dulu sebelum diolah; foto asli tidak pernah ditimpa.
- Tidak ada AI luar: semua diolah di server.

## Pertanyaan untuk Owner

1. Ukuran: tiga ukuran di atas (persegi, tegak, lebar) sudah cukup?
2. Nama usaha atau logo di gambar: mau dipasang? Bila ya, Owner mengunggah file
   logo sekali (atau cukup tulisan nama usaha). Catatan: kop nota (N3) tetap
   menunggu 90%; logo gambar ini terpisah.
3. Warna bingkai dan tulisan: ada warna usaha? Bila tidak, AIOS memakai putih
   dan biru tua.
4. AS4 hapus latar belakang: dimasukkan sekarang (memasang paket baru di
   server), atau nanti?

## Tahap kerja (setelah disetujui)

| Kode | Pekerjaan | Migrasi |
|---|---|---|
| AS1 | Isian 🖼️ Gambar di web: foto, produk, ukuran, gaya, tulisan; unduh | ya: tabel gambar (asal foto, produk, ukuran, lokasi file) |
| AS2 | Tombol 🖼️ Buat gambar di bawah draf konten | tidak |
| AS3 | Tabel gambar yang pernah dibuat, cari, unduh lagi | ikut AS1 |
| AS4 | Hapus latar belakang (usulan) | tidak; paket baru di server |
| AS5 | Katalog produk tanpa harga (usulan) | tidak |
