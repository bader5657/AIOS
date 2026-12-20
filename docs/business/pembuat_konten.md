# Pembuat Konten (Content Production System)

Status: **usulan, menunggu persetujuan Owner** (2026-12-20). Belum ada kode.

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

1. Isian: pilih produk (dari daftar produk), tujuan (status WhatsApp,
   Instagram/Facebook, atau marketplace), gaya (santai atau resmi), centang
   "sertakan harga" (bawaan: tidak), catatan tambahan (mis. "promo akhir tahun").
2. Boleh melampirkan foto produk; foto disimpan seperti foto lain.
3. AIOS membuat **3 pilihan draf**: teks pendek, teks panjang, dan tagar. Fakta
   diambil dari data AIOS oleh kode: nama produk, ukuran, harga jual (hanya bila
   dicentang), dan "ready stock" bila stok barang jadi ada (angka stok tidak
   ditulis).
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
- Posting otomatis ke media sosial: integrasi luar, hanya bila dibutuhkan.

## Aturan yang dijaga

- Hanya Owner dan Admin. Draf tidak mengubah data usaha.
- Tidak ada nomor rekening, telepon, atau alamat dalam draf (Arahan Owner A3);
  kontak ditambahkan Owner sendiri saat memposting.
- Angka stok, HPP, laba, dan data keuangan **tidak pernah** dikirim ke AI mana
  pun untuk konten.
- Arahan Owner baru bagian "konten" (mis. gaya bahasa usaha) bisa ditambahkan
  Owner di `arahan_owner.md`.
- Ingatan: gaya yang sering dipilih Owner diingat setelah Ya (seperti M2).

## Pertanyaan untuk Owner sebelum dibuat

1. Konten biasanya diposting di mana? (status WhatsApp, Instagram, Facebook,
   Shopee/Tokopedia, lainnya)
2. Siapa pembeli yang dituju? (mis. pabrik/pengrajin sepatu, toko, reseller)
3. AI penulis: **Claude** (tulisan lebih bagus; yang dikirim hanya nama produk,
   ukuran, catatan, dan harga bila dicentang) atau **AI lokal saja** (lebih
   lambat, tulisan lebih sederhana)?
4. Harga jual boleh ditulis di konten, atau selalu tanpa harga?

## Tahap kerja (setelah disetujui)

| Kode | Pekerjaan | Migrasi |
|---|---|---|
| KT1 | Isian 📣 Konten di web, draf dari data, juga lewat 💬 Ketik | ya: tabel draf konten |
| KT2 | Ide konten mingguan di rekap pagi Senin | tidak |
| KT3 | Simpanan draf, cari, tandai "sudah dipakai" | ikut KT1 |
