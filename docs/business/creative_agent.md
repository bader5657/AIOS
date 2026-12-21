# Creative Agent (Pengarah Kreatif)

Status: **rancangan, menunggu persetujuan Owner** (2026-12-21). Belum ada kode.
Dasar: Digital Asset Generator AS1–AS4 selesai 2026-12-21; urutan berikutnya
menurut Blueprint.

## Dasar di pondasi

- Blueprint v1, "Short-Term Priorities" nomor 4: **Creative Agent**; juga salah
  satu "Initial Specialists" (Creative). Blueprint tidak merinci isinya, jadi
  rancangan ini mengisi celah yang belum dikerjakan Pembuat Konten dan Pembuat
  Gambar: **ide dan rencana**, bukan teks atau gambar satuan.
- Yang sudah ada dan dipakai ulang, tidak dibuat dua kali:
  - KT2 memilih produk untuk minggu ini (laris, stok banyak, belum pernah dibuat).
  - KT1 menulis teks; AS1–AS4 membuat gambar. Creative Agent **menyambungkan
    keduanya** lewat tombol, bukan menulis ulang.
- Core Principle: satu antarmuka. Diminta lewat web atau 💬 Ketik; Specialist
  Router memilih Creative tanpa Owner memilih agent.
- Aturan yang sudah berlaku tetap: tanpa harga, tanpa nama produk (cukup kardus
  + ukuran), YouTube = Shorts, warna putih dan biru tua.
- Owner 2026-12-20: "fokus kita adalah bisa digunakan setiap hari".

## Yang diusulkan dibuat lebih dulu

### CR1. Rencana kampanye (sebulan)

Di web, 🏷️ Produk → **🎨 Kampanye** → ➕ Tambah: pilih bulan (dan boleh satu
catatan Owner, mis. "fokus pembeli toko online").

1. **Kode** memilih bahan dari data AIOS: produk laris 30 hari, stok banyak,
   produk yang belum pernah dibuatkan konten, dan **momen** bulan itu dari
   daftar tetap (mis. 12.12, akhir tahun, Ramadan, Lebaran, tahun ajaran baru,
   musim belanja online). Angka penjualan dan harga **tidak** dikirim ke AI.
2. **AI terbaik** (Claude, cadangan AI lokal, sama seperti KT1) menyusun
   rencana 4 minggu: tema mingguan, sudut cerita (hook), ide visual untuk foto
   atau video, dan saluran (Instagram, Facebook, TikTok, YouTube Shorts).
3. Setiap baris rencana punya tombol **📣 Buat konten** (KT1, terisi produk,
   saluran dan catatan tema) dan **🖼️ Buat gambar** (AS1, latar putih).
4. Rencana disimpan (perlu migrasi kecil), bisa dilihat lagi, dan baris yang
   sudah dikerjakan ditandai ✅.

### CR2. Ide video pendek (storyboard)

Dari satu produk: naskah video 15–30 detik **berupa adegan** (adegan 1: apa
yang difoto, teks di layar, durasi), siap direkam dengan HP untuk Reels,
TikTok, dan YouTube Shorts. Lewat 💬 Ketik: `ide video <produk>`, atau tombol di
rencana CR1. Tanpa migrasi bila cukup disimpan sebagai draf konten.

### CR3. Pengingat kampanye

Senin pagi, ide konten KT2 diganti oleh baris rencana CR1 minggu itu bila ada
(tidak dua pesan). Tidak ada AI saat pengiriman; hanya membaca rencana tersimpan.

## Usulan tambahan (perlu persetujuan, bukan tahap ini)

- **CR4. Gambar suasana buatan AI** (mis. kardus di meja pengemasan toko
  online) dari foto produk. Pilihan: layanan gambar luar (foto keluar server,
  berbayar per gambar) atau AI gambar di server (berat, lambat tanpa kartu
  grafis). Keputusan Owner.
- **CR5. Gaya bahasa usaha** yang tetap (sapaan, slogan) disimpan di 🧭 Arahan
  Owner dan dipakai KT1 dan CR1.

## Aturan yang dijaga

- Hanya Owner dan Admin. Rencana tidak mengubah data usaha.
- Tanpa harga, nomor telepon, rekening, alamat, atau nama produk.
- AI hanya menerima: kardus + ukuran, "ready", tema/momen, catatan Owner.
- AIOS tidak memposting apa pun (KT4 posting otomatis tetap usulan).

## Pertanyaan untuk Owner

1. CR1–CR3 disetujui untuk dibuat?
2. Momen penting usaha: daftar di atas sudah cocok, atau ada musim ramai lain
   (mis. musim panen, pesanan pabrik tertentu)?
3. Rencana dibuat per **bulan** (4 minggu sekaligus) atau per **minggu**?
4. CR4 gambar suasana buatan AI: tidak usah, layanan luar, atau di server?

## Tahap kerja (setelah disetujui)

| Kode | Pekerjaan | Migrasi |
|---|---|---|
| CR1 | 🎨 Kampanye: rencana 4 minggu, tombol 📣 dan 🖼️ per baris, disimpan | ya: tabel rencana kampanye |
| CR2 | Ide video pendek (storyboard adegan) | tidak (disimpan sebagai draf konten) |
| CR3 | Senin pagi memakai baris rencana minggu itu | tidak |
| CR4 | Gambar suasana buatan AI (usulan) | belum ditentukan |
| CR5 | Gaya bahasa usaha di Arahan Owner (usulan) | tidak |
