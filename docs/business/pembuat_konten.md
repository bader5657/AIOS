# Pembuat Konten (Content Production System)

Status: **disetujui Owner 2026-12-20** ("Kt 1 -3 setuju"). Dikerjakan bertahap:
KT1, lalu KT2, lalu KT3.

## Jawaban Owner (2026-12-20)

1. Diposting di **Instagram, Facebook, TikTok, YouTube**; lainnya menyusul.
2. Pembeli yang dituju: **semua** (pabrik/pengrajin, toko, reseller, pembeli
   eceran).
3. AI penulis: **"yang terbaik saja"**: Claude model terbaik (`claude-opus-5-5`,
   bisa diganti lewat `AIOS_CONTENT_MODEL`), cadangan AI lokal bila Claude tidak
   menjawab. Yang dikirim ke Claude hanya nama produk, ukuran, tujuan, gaya, dan
   catatan Owner.
4. Harga: **"Jangan ditulis, selalu tanpa harga"**. Harga tidak pernah dikirim ke
   AI dan draf yang menyebut "Rp" ditolak kode.

## Dasar di pondasi

- Blueprint v1, "Short-Term Priorities" nomor 2: **Content Production System**
  (setelah Shoegabox Admin, yang sudah selesai). "Initial Specialists":
  **Content**. "Long-Term Direction": menghasilkan konten otomatis.
- Core Principle: satu antarmuka, pengguna tidak memilih agent. Konten diminta
  lewat web (menu atau 💬 Ketik); Specialist Router yang mengarahkan ke staf ahli
  Konten.
- Universal Ingestion: foto produk yang dikirim disimpan aslinya dulu, baru
  dipakai (sudah berjalan untuk semua foto).
- Roadmap: Business Capability. API dan integrasi luar (mis. kirim langsung ke
  Instagram) **tidak** dibuat sekarang (Owner 2026-12-20: API bila benar-benar
  dibutuhkan).
- Owner 2026-12-20: "fokus kita adalah bisa digunakan setiap hari", jadi yang
  dipakai sehari-hari dibuat lebih dulu.

## Yang dibuat lebih dulu (dipakai setiap hari)

### KT1. Draf konten produk

Di web, menu baru **📣 Konten** (bagian baru "Pemasaran"):

1. Isian: pilih produk (dari daftar produk), tujuan (Instagram, Facebook,
   TikTok, YouTube), gaya (santai atau resmi), catatan tambahan (mis. "promo
   akhir tahun"). Untuk TikTok dan YouTube draf berisi judul, deskripsi, tagar,
   dan **naskah video singkat** (adegan per adegan), karena keduanya platform
   video.
2. Boleh melampirkan foto produk; foto disimpan seperti foto lain.
3. AIOS membuat **3 pilihan draf**: teks pendek, teks panjang, dan tagar. Fakta
   diambil dari data AIOS oleh kode: nama produk, ukuran, dan "ready stock" bila
   stok barang jadi ada (angka stok tidak ditulis). Tanpa harga.
4. Owner menyalin draf dan memposting sendiri. **AIOS tidak memposting apa pun.**
5. Juga bisa lewat 💬 Ketik, mis. "buatkan caption untuk Inner EF Pelangi buat
   status WA".

### KT2. Ide konten mingguan

Setiap Senin, ikut rekap pagi (seperti Peta AIOS): 5 ide posting minggu ini
dari data, mis. produk yang stoknya banyak (perlu didorong), produk terlaris
bulan lalu, produk baru. Hanya ide; draf dibuat lewat KT1.

### KT3. Simpanan draf

Halaman 📣 Konten menampilkan draf yang pernah dibuat (30 terbaru), bisa dicari,
dan ditandai "sudah dipakai". Draf yang ditandai tidak diusulkan lagi minggu
depan supaya konten tidak berulang.

## Sesudahnya (bukan tahap ini)

- Mengolah foto produk (hapus latar, bingkai, teks di gambar): **Digital Asset
  Generator**, prioritas Blueprint nomor 3.
- Ide desain dan kampanye: **Creative Agent**, prioritas nomor 4.
- **KT4 (usulan, belum disetujui): posting otomatis.** Upload otomatis ke
  Instagram, Facebook, TikTok, dan YouTube **hanya bisa lewat API resmi
  masing-masing** (Meta Graph API untuk Instagram dan Facebook, TikTok Content
  Posting API, YouTube Data API). Syaratnya: akun bisnis/kreator, aplikasi
  terdaftar dan disetujui tiap platform, serta izin login Owner. Cara tanpa API
  (robot yang mengklik di browser) melanggar aturan platform dan bisa membuat
  akun diblokir, jadi tidak dipakai. Dibahas setelah KT1–KT3 dipakai sehari-hari.

## Aturan yang dijaga

- Hanya Owner dan Admin. Draf tidak mengubah data usaha.
- Tidak ada nomor rekening, telepon, atau alamat dalam draf (Arahan Owner A3);
  kontak ditambahkan Owner sendiri saat memposting.
- Angka stok, HPP, laba, dan data keuangan **tidak pernah** dikirim ke AI mana
  pun untuk konten.
- Arahan Owner baru bagian "konten" (mis. gaya bahasa usaha) bisa ditambahkan
  Owner di `arahan_owner.md`.
- Ingatan: gaya yang sering dipilih Owner diingat setelah Ya (seperti M2).

## Tahap kerja (setelah disetujui)

| Kode | Pekerjaan | Migrasi |
|---|---|---|
| KT1 | Isian 📣 Konten di web, draf dari data, juga lewat 💬 Ketik | ya: tabel draf konten |
| KT2 | Ide konten mingguan di rekap pagi Senin | tidak |
| KT3 | Simpanan draf, cari, tandai "sudah dipakai" | ikut KT1 |
