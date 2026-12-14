# Baca daftar produk dari foto (`baca produk`)

Permintaan Owner 2026-12-14: daftar produk tulisan tangan (nama barang,
ukuran box, dan lembar bahan di bawah judul "out 1" atau "out 2") dikirim ke
bot sebagai foto. Bot memisahkan sendiri per barang dan mencocokkan lembarnya
dengan stok. Seperti foto surat jalan, PO dan nota, **tidak ada yang tersimpan
sebelum tombol Simpan ditekan**.

## Cara pakai

| Kirim di Telegram | Hasil | Siapa |
|---|---|---|
| Foto daftar produk dengan keterangan `baca produk` | Pratinjau semua barang, tombol Simpan / Batal | Owner, Admin |
| Balas foto yang sudah terkirim dengan `baca produk` | Sama | Owner, Admin |

Langkah bot:

1. Membaca foto: Claude atau AI Router dulu, AI lokal sebagai cadangan.
2. Untuk setiap baris: nama, ukuran box, lembar dan out.
3. Setiap lembar dicocokkan ke **lembar yang sudah ada di stok**: ukuran boleh
   terbalik (`510x920` = `920x510`); kategori (EF/SF) dan gramatur dipakai bila
   tertulis di kertas.
4. Pratinjau, misalnya:
   ```
   Periksa produk dari foto (10 barang):
   ✅ Pelangi · 27x13x10 · SH EF 920x510 K150/M125/M125 out 2
   ⚠️ Banci Batik · 29x15,5x9,5 · SH EF 540x480 ? out 1
      - lembar 540x480 belum ada di stok
   ⚠️ Jumbo 31
      - lembarnya tidak tertulis di baris ini
   ⚠️ Lembar ini tidak jelas milik barang mana: 630x550 (out 1). Tambahkan ke form barangnya sendiri.
   ✅ Simpan menyimpan 1 produk bertanda ✅ ...
   ```
5. **✅ Simpan** menyimpan hanya barang bertanda ✅. Harga jual dikosongkan,
   bisa diisi nanti lewat form `Produk:`. Berlaku 15 menit, sekali tekan.
6. Barang bertanda ⚠️ dikirim sebagai form `Produk:` masing-masing. Salin,
   lengkapi (ganti `?`), lalu kirim satu per satu seperti biasa
   (`produk_resep.md`).

## Kapan sebuah barang bertanda ⚠️

- Lembar dengan ukuran itu belum ada di stok.
- Ada beberapa lembar dengan ukuran itu di stok (gramatur berbeda, atau EF dan
  SF); bot menyebut semuanya, pilih satu di form.
- Ukuran lembar ada komanya (mis. `117,5x525`). Bila di stok ada ukuran tanpa
  koma (`1175x525`), bot menyebutnya, tetapi tidak menebak.
- Tidak ada lembar di baris itu, atau angka out tidak terbaca.
- Nama produk **sudah ada**: produk yang sudah ada tidak pernah diubah dari foto
  (harga, sambungan dan kerja tidak tertimpa). Ubah lewat form bila perlu.
- Nama yang sama ditulis dua kali di foto.

Lembar yang ditulis di antara baris dan tidak jelas milik barang mana tidak
dipasangkan ke barang mana pun; bot menyebutnya di pratinjau.

## Teknis

- `core/app/product_photo.py`: instruksi dan skema baca, pencocokan lembar
  dengan stok, form per barang. AI hanya menyalin tulisan; pencocokan ke stok
  dilakukan AIOS.
- `Products.prepare_photo` / `Products.press`: pratinjau dan tombol
  (`pf:` / `pfx:`). Draft di memori bot saja, satu per orang, 15 menit; bot
  di-restart = draft hilang, kirim fotonya lagi. Saat Simpan, setiap form
  diperiksa ulang dengan stok saat itu.
- Paling banyak 30 barang per foto, 20 lembar per barang (lebih dari itu: barang ⚠️, tidak dipotong).
- Pratinjau selalu muat dalam satu pesan Telegram; bila daftarnya sangat panjang, sebagian baris diringkas, tombol Simpan tetap ada.
- Simpan gagal (mis. database sedang bermasalah): tidak ada yang tersimpan, tombol yang sama bisa ditekan lagi.
- Pembaca foto sama dengan surat jalan (`AIOS_GOODS_RECEIPT_PHOTO_ENABLED`),
  dengan batas harian dan pemberitahuan Owner yang sama.
- Tidak ada migrasi dan hak akses baru. Membutuhkan produk (0022,
  `AIOS_PRODUCTS_ENABLED=1`).
- Admin menyimpan: Owner mendapat pemberitahuan berisi nama produknya.

## Pemasangan di server

Setelah PR ini di-merge:

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| B1 | Ambil kode terbaru dan restart | `KODE OK`, `active` |
| B2 | Telegram: kirim foto daftar produk dengan keterangan `baca produk` | Form untuk barang ⚠️, lalu pratinjau semua barang |
| B3 | Tekan ❌ Batal | "Dibatalkan, tidak ada yang disimpan." |
| B4 | Kirim fotonya lagi, tekan ✅ Simpan, lalu ketik `produk` | Barang ✅ muncul di daftar |

## Kembali ke kondisi semula

Kembalikan kode ke versi sebelumnya dan restart. Produk yang sudah tersimpan
tetap ada dan bisa dihapus dengan `hapus produk <nama>`.
