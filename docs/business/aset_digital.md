# Digital Asset Generator (Pembuat Gambar Produk)

Status: **AS1–AS3 terpasang** 2026-12-21 (PR #545; KODE OK, active); uji AS1-d
lulus (dua gambar muncul, tanpa nama produk dan harga). **AS4 terpasang**
2026-12-21 (PR #546; paket dan file AI terpasang, `Background removal:
enabled`); uji AS4-e lulus (latar jadi putih, produk utuh). **AS1–AS4 selesai.**
AS5 katalog selesai 2026-12-22 (dua jenis: website dan media sosial; otomatis untuk semua produk jadi, sheet tidak; PR #589 dan #590, uji AS5-d lulus). Berikutnya menurut Blueprint: Creative Agent
(`creative_agent.md`).
Owner 2026-12-21: "susun rancangan Digital Asset Generator", lalu jawaban di
bawah (Keputusan Owner).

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

## Keputusan Owner (2026-12-21)

- "untuk nama jangan di pakai di konten manapun karena tidak umum": **nama
  produk tidak ditulis** di gambar maupun di draf konten. Cukup **kardus +
  ukuran** (mis. "Kardus ukuran 20x20x10").
- "untuk YouTube buat YouTube short saja biar bisa dibuat semua sekaligus":
  tidak ada ukuran lebar. Setiap gambar dibuat **dua ukuran sekaligus**.
- Warna: **putih dan biru tua**.
- AS4 hapus latar belakang: **"Sekarang sekalian"** (dikerjakan sesudah AS1–AS3).

## Cara kerja (AS1–AS3)

### AS1. Foto produk siap posting

Di web, 🏷️ Produk → **🖼️ Gambar** → ➕ Tambah: unggah foto, pilih produk, pilih
gaya, boleh isi satu baris tulisan (mis. "promo akhir tahun"), Kirim. Di
Telegram atau 💬 Ketik: kirim foto dengan keterangan
`gambar <nama produk> [polos|bingkai|label] [tulisan: ...]`. Tanpa foto,
`gambar <nama produk>` memakai foto terakhir produk itu.

Hasilnya dua file JPG untuk diunduh, lalu diposting sendiri:

- **persegi** 1080×1080: Instagram/Facebook feed
- **tegak** 1080×1920: Story, Reels, TikTok, YouTube Shorts

Gaya:

- **label** (bawaan): foto penuh, pita biru tua di bawah dengan tulisan putih
- **bingkai**: kartu putih berbingkai biru tua, tulisan biru tua di bawah foto
- **polos**: foto saja

Tulisan di gambar diisi kode dari data AIOS: "Kardus ukuran …", "Ready stock"
bila stok ada, dan satu baris dari Owner. **Tanpa harga, tanpa nama produk,
tanpa telepon, tanpa rekening**; baris yang memuat nama produk dibuang.

Gambar dibuat oleh **kode di server** (Pillow, bukan AI): foto diputar sesuai
kamera, warnanya **tidak diubah** (tetap seperti difoto). Bila bentuk foto jauh
berbeda dari ukuran gambar (mis. foto lebar untuk ukuran tegak), foto ditampilkan
utuh di atas latar putih, tidak dipotong. **Foto tidak dikirim ke luar server.**
Foto asli disimpan dulu di `/opt/aios/data/documents/images`, hasilnya di
`.../images/aset`; PostgreSQL hanya menyimpan catatan dan lokasinya (migrasi
0040, tabel `product_images`).

### AS2. Sambungan dengan Pembuat Konten

Di bawah setiap draf konten (📣 Konten) ada tombol **🖼️ Buat gambar**: gambar
langsung dibuat dari foto terakhir produk draf itu, dengan judul draf sebagai
tulisan. Draf konten juga mengikuti keputusan Owner: nama produk tidak ditulis
(cukup kardus + ukuran), dan YouTube berarti YouTube Shorts.

### AS3. Simpanan gambar

🖼️ Gambar → 📋 Lihat: tabel gambar yang pernah dibuat (No G-n, tanggal, produk,
gaya, tulisan, dari draf). Unduh lagi: ketik `gambar G-3`. Gambar hanya
ditambah, tidak diubah atau dihapus.

### Pemasangan AS1–AS3

Jalankan satu per satu sebagai `aiosadmin` di `aios-prod-01`, setelah PR digabung.

AS1-a (titik kembali):

```bash
sudo systemctl start aios-backup.service && sleep 2 && sudo journalctl -u aios-backup.service -n 5 --no-pager | grep "BACKUP OK"; cd /opt/aios-src && echo "TITIK KEMBALI $(git rev-parse --short HEAD)"
```

Hasil: `BACKUP OK` dan `TITIK KEMBALI …`.

AS1-b (kode, migrasi 0040 dan izin):

```bash
cd /opt/aios-src && git fetch origin main && git merge --ff-only origin/main && [ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] && echo "KODE OK" && docker exec -i aios-postgres psql -U aios -d aios -v ON_ERROR_STOP=1 --single-transaction < migrations/postgres/0040_product_images.up.sql && docker exec -i aios-postgres psql -U aios -d aios -v ON_ERROR_STOP=1 < scripts/admin/product_images_runtime_role.sql
```

Hasil: `KODE OK`, lalu `CREATE TABLE`, `CREATE INDEX`, `REVOKE`, `GRANT`.

AS1-c (jalankan ulang):

```bash
sudo systemctl restart aios && sleep 8 && systemctl is-active aios && sudo journalctl -u aios -n 80 --no-pager | grep "Product images"
```

Hasil: `active` dan `Product images: enabled`.

AS1-d (uji): web → 🏷️ Produk → 🖼️ Gambar → ➕ Tambah, unggah satu foto produk,
pilih produk, gaya label, Kirim. Cukup jawab: dua gambar muncul, ya atau tidak,
dan apakah ada nama produk atau harga di gambar.

## AS4. Hapus latar belakang (dibuat 2026-12-21)

Owner 2026-12-21: AS4 "Sekarang sekalian".

- Di web, isian 🖼️ Gambar mendapat pilihan **Latar belakang**: **Putih** (latar
  foto dihapus; pilihan pertama) atau **Asli**. Di Telegram/Ketik: tambahkan
  `latar putih`, mis. `gambar Produk Uji A label latar putih tulisan: promo`.
- Caranya: AI kecil **ISNet** (`isnet-general-use`, sekitar 170 MB) berjalan di
  **prosesor server**, tanpa kartu grafis, sekitar 2 detik per foto (diuji di 4
  inti). Foto tidak keluar server. Produk dipotong dari latarnya, ditaruh di
  latar putih, dirapikan ke tepi produk, lalu dibuat dua ukuran seperti AS1.
- **Foto asli tetap disimpan apa adanya** sebelum diolah.
- File model diperiksa sidik SHA-256 sebelum dipakai
  (`60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a`); bila
  tidak cocok, paket belum terpasang, atau file tidak ada, gambar tetap dibuat
  dengan latar asli dan balasan menyebut "Hapus latar belum dipasang di
  server". Memakai 2 inti prosesor supaya AIOS dan AI lokal tetap lancar.
- Tanpa migrasi. Paket baru di venv aplikasi: `numpy`, `onnxruntime`
  (`requirements.txt`).
- Tombol 🖼️ Buat gambar di bawah draf konten (AS2) tetap memakai latar asli;
  untuk latar putih pakai isian atau perintah.

### Pemasangan AS4

Jalankan satu per satu sebagai `aiosadmin` di `aios-prod-01`, setelah PR digabung.

AS4-a (titik kembali):

```bash
sudo systemctl start aios-backup.service && sleep 2 && sudo journalctl -u aios-backup.service -n 5 --no-pager | grep "BACKUP OK"; cd /opt/aios-src && echo "TITIK KEMBALI $(git rev-parse --short HEAD)"
```

Hasil: `BACKUP OK` dan `TITIK KEMBALI …`.

AS4-b (kode dan paket):

```bash
cd /opt/aios-src && git fetch origin main && git merge --ff-only origin/main && [ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] && echo "KODE OK" && V=/opt/aios/runtime/venv && if [ -w "$V/lib" ]; then "$V/bin/pip" install -q numpy==2.5.3 onnxruntime==1.29.0; else sudo "$V/bin/pip" install -q numpy==2.5.3 onnxruntime==1.29.0; fi && "$V/bin/python" -c "import onnxruntime, numpy; print('PAKET OK', onnxruntime.__version__)"
```

Hasil: `KODE OK` dan `PAKET OK 1.29.0`.

AS4-c (file model, sekitar 170 MB, diperiksa sidiknya):

```bash
sudo install -d -o aiosadmin -g aiosadmin -m 750 /opt/aios/data/models && curl -fsSL -o /opt/aios/data/models/isnet-general-use.onnx https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx && echo "60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a  /opt/aios/data/models/isnet-general-use.onnx" | sha256sum -c
```

Hasil: `/opt/aios/data/models/isnet-general-use.onnx: OK`.

AS4-d (jalankan ulang):

```bash
sudo systemctl restart aios && sleep 15 && systemctl is-active aios && sudo journalctl -u aios -n 80 --no-pager | grep -E "Background removal|Product images"
```

Hasil: `active`, `Background removal: enabled`, `Product images: enabled`.

AS4-e (uji): web → 🏷️ Produk → 🖼️ Gambar → ➕ Tambah, unggah foto produk, Latar
belakang **Putih**, Kirim. Cukup jawab: latarnya jadi putih dan produknya utuh,
ya atau tidak.

## AS5 Katalog produk (selesai 2026-12-22)

Owner 2026-12-22 (disetujui bersama CT4 sampai I3-b): katalog dibedakan dua.
"Untuk yang di web itu boleh dikasih nama, ukuran, dan harga. Nah, untuk yang
di sosmed menginformasikan ukurannya saja, lalu keterangan-keterangan yang
mendukung foto tersebut." Ukuran ditulis panjang, lebar, tinggi sesuai produk
(mis. 29 x 15,5 x 9,5 cm). Owner memilih: media sosial satu produk per gambar
(carousel); keterangan diusulkan AI lalu diubah atau disetujui Owner; website
berupa gambar per produk dengan pilihan unduh PDF "seperti download Excel".

Ini pengecualian yang diputuskan Owner untuk **website saja**: nama dan harga
boleh tampil. Konten dan media sosial tetap tanpa nama dan tanpa harga.

- **Otomatis untuk semua produk jadi** (Owner 2026-12-22, setelah uji AS5-d:
  "setiap saya upload nama dan ukuran baru, beserta fotonya, nanti otomatis
  masuk ke katalog ... langsung terintegrasi sama produk yang saya jual";
  "sementara untuk foto tadi semua produk hampir sama"; "Untuk sheet tidak
  perlu dibuatkan katalog untuk sementara"):
  - Semua produk aktif di 🏷️ Produk masuk katalog dengan nama, ukuran, dan
    harganya; produk baru langsung ikut. Produk yang namanya memuat kata
    "sheet" atau "lembaran" tidak dibuatkan katalog (daftar produk belum punya
    kolom jenis).
  - **Foto umum katalog**: dikirim sekali di halaman 🗂️ Katalog, dipakai untuk
    semua produk tanpa foto sendiri (disimpan di
    `/opt/aios/data/documents/images/katalog-umum`, yang terbaru dipakai).
    Foto sendiri tetap lewat 🏷️ Produk → 🖼️ Gambar → ➕ Tambah.
  - Kartu website dan gambar media sosial langsung dibuat dalam gaya biru
    dengan garis ukuran (produk dipotong dari latarnya bila penghapus latar
    AS4 terpasang; bila tidak, foto dipakai utuh).
- **Halaman web 🗂️ Katalog** (Owner dan Admin; menu samping dan ☰ Menu):
  - **🌐 Website**: kartu biru per produk (gambar dengan garis ukuran, lalu
    nama, ukuran P x L x T, harga jual dari 🏷️ Produk), 📥 Unduh gambar per
    kartu, dan **📥 Unduh PDF** (semua kartu, empat per halaman A4).
  - **📱 Media sosial**: gambar biru per produk tanpa nama dan harga, 📥 Persegi
    dan 📥 Tegak; tombol "✍️ Tambah keterangan" memasukkan perintah ke 💬 Ketik
    agar AI menambah keterangan.
- **Perintah** `katalog <produk>`: AI (Claude terbaik, bila tidak menjawab AI
  lokal; yang dibaca hanya "kardus", ukurannya, dan ready, sama dengan KT1)
  mengusulkan 3 keterangan singkat. Tombol ✅ Buat gambar dengan keterangan
  ini, atau salin baris `katalog <produk> keterangan: a; b; c`, ubah, kirim.
- **Gambar media sosial** (Owner 2026-12-22: "buat lebih menarik dan elegant
  terutama pencahayaan, dan kombinasikan dengan warna biru", lalu dari contoh
  gambar toko online: "mirip ini tapi ganti kombinasi biru"; yang ditiru hanya
  gayanya, tanpa logo atau merek orang lain): produk dipotong dari latarnya
  (penghapus latar AS4), diletakkan di latar biru muda dengan cahaya putih
  lembut di tengah dan bidang biru tua miring di sudut kiri bawah, sedikit
  diterangkan, diberi bayangan lembut. Garis ukuran putih tipis ditarik di
  sepanjang tepi kardus (panjang, lebar, tinggi) dengan angkanya. Keterangan
  pertama di pita putih di kiri atas, keterangan lain di lencana bulat biru di
  kanan bawah (di gambar tegak sedikit lebih tinggi agar tidak tertutup tombol
  Story/Reels). Tanpa nama dan harga. Dua ukuran (persegi dan tegak),
  tersimpan sebagai G-n di 🖼️ Gambar (migrasi 0044). Bila produk tidak bisa
  dipotong dari latarnya, gambar polos (foto, garis, ukuran, keterangan) yang
  dipakai.
- **Koreksi foto otomatis** (Owner 2026-12-22: "skill desain pencahayaan dan
  foto produk"): terang dan kontras diratakan tanpa mengubah warna kardus,
  cahaya utama dari kiri atas, tepi ditajamkan, pantulan tipis di lantai untuk
  foto lurus dari depan. Aturannya tertulis di skill
  `.claude/skills/foto-produk/SKILL.md` dan dipakai setiap kali gambar produk
  dibuat atau dinilai.
- **Pemeriksaan sendiri** (Owner 2026-12-22: "mengoreksi gambar sendiri layak
  atau tidak"): warna angka ukuran dipilih otomatis (biru tua di latar terang,
  putih di latar gelap) agar kontrasnya cukup. Setiap foto produk diperiksa:
  terlalu kecil, potongan kurang rapi, terlalu gelap, atau terlalu terang.
  Bila ada, balasan memuat ⚠️ dan saran foto ulang; gambar tetap dibuat.
- Foto serong: garis panjang dan lebar mengikuti dua tepi bawah, terpisah
  di sudut depan. Foto lurus dari depan: garis panjang di bawah badan kardus
  (tutup yang menonjol tidak dihitung), tinggi di samping kanan, lebar
  sebagai garis miring pendek di sampingnya.
- Agar garis ukuran pas: latar polos dan seluruh kardus terlihat.
- Ukuran dibaca dari kolom ukuran produk: "29x15,5x9,5" menjadi
  "P 29 x L 15,5 x T 9,5 cm"; ukuran yang bukan angka ditulis apa adanya.
- Foto produk dikirim lewat 🏷️ Produk → 🖼️ Gambar → ➕ Tambah (pilih
  produknya). Produk tanpa foto disebut di halaman Katalog.
- Gambar dan PDF dibuat kode di server ini; foto tidak dikirim ke AI.

### Pemasangan AS5 (sebagai `aiosadmin` di `aios-prod-01`)

**AS5-a** (cadangan dulu):

```bash
sudo systemctl start aios-backup.service && sleep 2 && sudo journalctl -u aios-backup.service -n 5 --no-pager | grep "BACKUP OK"; cd /opt/aios-src && echo "TITIK KEMBALI $(git rev-parse --short HEAD)"
```

Hasil: `BACKUP OK` dan `TITIK KEMBALI …`.

**AS5-b** (kode dan migrasi 0044):

```bash
cd /opt/aios-src && git fetch origin main && git merge --ff-only origin/main && [ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] && echo "KODE OK" && docker exec -i aios-postgres psql -U aios -d aios -v ON_ERROR_STOP=1 --single-transaction < migrations/postgres/0044_catalog_style.up.sql
```

Hasil: `KODE OK`, lalu `ALTER TABLE` dua kali.

**AS5-c** (jalankan ulang):

```bash
sudo systemctl restart aios && sleep 15 && systemctl is-active aios && sudo journalctl -u aios -n 80 --no-pager | grep "Product images"
```

Hasil: `active` dan `Product images: enabled`.

**AS5-d** (uji): web → 🗂️ Katalog. Tab 🌐 Website menampilkan kartu produk
yang sudah punya foto dan tombol 📥 Unduh PDF. Tab 📱 Media sosial → tombol
salah satu produk → di 💬 Ketik tekan Kirim → usulan keterangan → ✅. Jawab
ya/tidak.

## Usulan berikutnya
- Gambar buatan AI (bukan dari foto) dan ide desain kampanye: **Creative
  Agent**, prioritas nomor 4.

## Aturan yang dijaga

- Hanya Owner dan Admin. Gambar tidak mengubah data usaha.
- Tidak ada harga, nomor telepon, rekening, atau alamat di gambar (sama dengan
  Pembuat Konten, Arahan Owner A3).
- Foto asli disimpan dulu sebelum diolah; foto asli tidak pernah ditimpa.
- Tidak ada AI luar: semua diolah di server.

## Pertanyaan untuk Owner (sudah dijawab 2026-12-21)

1. Ukuran: dua saja (persegi dan tegak); YouTube cukup Shorts.
2. Nama: nama produk tidak dipakai; cukup kardus + ukuran. Logo atau nama usaha
   tidak dipasang (kop nota N3 tetap menunggu 90%).
3. Warna: putih dan biru tua.
4. AS4: sekarang sekalian.

## Tahap kerja (setelah disetujui)

| Kode | Pekerjaan | Migrasi |
|---|---|---|
| AS1 | Isian 🖼️ Gambar di web dan perintah `gambar`: foto, produk, gaya, tulisan; dua ukuran; unduh (**dibuat**) | 0040 `product_images` |
| AS2 | Tombol 🖼️ Buat gambar di bawah draf konten (**dibuat**) | tidak |
| AS3 | Tabel gambar, `gambar G-n` unduh lagi (**dibuat**) | ikut AS1 |
| AS4 | Hapus latar belakang: pilihan Latar putih, AI kecil di server (**dibuat**) | tidak; paket baru dan file model di server |
| AS5 | Katalog: 🌐 website (nama, ukuran, harga; gambar dan PDF) dan 📱 media sosial (ukuran dan keterangan usulan AI); otomatis untuk semua produk jadi (**selesai**) | 0044 (gaya katalog) |
