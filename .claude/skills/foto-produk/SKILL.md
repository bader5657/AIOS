---
name: foto-produk
description: Use when making, changing or judging AIOS product pictures (katalog, gambar konten, image_render.py) - lighting, product photo correction, layout in blue, size lines, and a self check before showing the Owner.
---

# Foto produk dan pencahayaan (AS5)

Owner 2026-12-22: gambar produk harus "menarik dan profesional", "elegant
terutama pencahayaan", "kombinasikan dengan warna biru", dan dicek sendiri
"layak atau tidak" sebelum dikirim.

## Pencahayaan (kode: `studio_light` di `core/adapters/image_render.py`)

- Rentang nada penuh, diukur pada produk saja; separuh jalan saja agar warna
  kardus tetap asli (jangan sampai oranye atau pucat).
- Terang rata-rata produk diarahkan ke tengah (tidak gelap, tidak silau).
- Cahaya utama dari kiri atas, sisi kanan bawah sedikit lebih gelap: memberi
  bentuk tiga dimensi.
- Tajamkan tepi secukupnya (unsharp mask kecil). Tanpa filter warna.
- Bayangan lembut di bawah produk. Pantulan tipis di lantai hanya untuk foto
  lurus dari depan (pada foto serong pantulan terlihat salah bentuk).

## Tata letak

- Latar biru muda dengan cahaya putih lembut di tengah, bidang biru tua miring
  di kiri bawah. Biru tua `NAVY`, biru `BLUE`, biru gelap `DEEP`.
- Produk di tengah, sekitar 60 persen lebar (persegi) atau 70 persen (tegak).
- Garis ukuran tipis mengikuti tepi kardus; dua garis di sudut depan tidak
  boleh bertemu. Warna angka dipilih menurut kontras latar di bawahnya.
- Keterangan pertama di pita putih kiri atas; sisanya lencana bulat biru di
  kanan bawah (di gambar tegak lebih tinggi, tidak tertutup tombol Story).
- Media sosial: tanpa nama dan tanpa harga. Website: nama, ukuran, harga.
- Contoh dari toko lain hanya ditiru gayanya, tanpa logo atau merek mereka.

## Pemeriksaan sendiri sebelum dikirim ke Owner

1. Buat gambar contoh dan lihat sendiri (Read gambarnya) di ukuran persegi dan
   tegak.
2. Hitung kontras teks penting dengan `contrast()`: minimal 3 untuk teks
   besar, 4,5 untuk teks kecil.
3. Periksa: tidak ada teks terpotong, label tidak menempel garis, garis tidak
   bertumpuk, produk tidak terlalu kecil, warna produk wajar, tidak ada sisa
   latar foto asli di tepi potongan.
4. Pakai skill `design:design-critique` bila tampilan berubah banyak.
5. Di server, `catalog_check` memberi ⚠️ bila foto kecil, potongan kurang
   rapi, terlalu gelap atau terlalu terang.

## Saran foto untuk Owner

- Latar polos, seluruh kardus terlihat, cahaya siang tidak langsung (dekat
  jendela), tanpa bayangan keras.
- Sudut serong (dua sisi terlihat) paling bagus untuk garis ukuran; lurus dari
  depan juga bisa.
- Foto sedekat mungkin tanpa memotong kardus.
