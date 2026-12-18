# Mini App Telegram (rencana W1)

Status: diganti web di browser biasa (Owner 2026-12-18: "Sudah sekarang buat lewat web saja"),
lihat `web.md`. Sebelumnya ditunda (Owner 2026-12-17: "Sementara pakai telegram seperti awal saja").
Tambah, Ubah, Hapus di semua menu dikerjakan dulu di chat Telegram: M1b di
`menu_tombol.md`. Belum ada kode.

## Apa itu

Halaman form yang terbuka di dalam Telegram, dari bot AIOS yang sama. Owner
menekan tombol, lalu muncul tabel dan isian (pilihan produk dari daftar,
satuan terisi sendiri, tombol Simpan). Chat tetap dipakai untuk foto,
perintah cepat, pengingat, dan rekap pagi.

Di `docs/AIOS_ARCHITECTURE_v1.md` Telegram adalah antarmuka utama dan Web
tercatat sebagai antarmuka berikutnya. Mini App adalah halaman web yang
dibuka dari dalam Telegram, jadi mengisi rencana Web tanpa aplikasi baru.

## Kenapa

Input banyak baris lewat chat terasa ribet (uji Owner 2026-12-17: form
produksi, satuan ikat, nama produk dengan ukuran, satu baris salah membuat
semua ditolak). Di Mini App isian berupa kolom, jadi salah ketik nama dan
satuan tidak terjadi, dan baris yang salah ditandai di tempatnya.

## Keputusan Owner (2026-12-17)

1. Buat Mini App.
2. Semua menu dan sub menu diberi Tambah, Ubah, dan Hapus.
3. Yang tidak perlu nanti dihilangkan setelah dicoba.

## Menu dan isinya

Mengikuti 6 bagian menu tombol (`core/adapters/telegram/menu.py`). "Ada"
berarti perintahnya sudah ada di bot dan Mini App tinggal memakainya;
"baru" berarti perlu dibuat.

| Bagian | Menu | Lihat | Tambah | Ubah | Hapus |
|---|---|---|---|---|---|
| Stok | Stok bahan | ada | lewat barang masuk | update stok (ada) | baru |
| Stok | Stok barang jadi | ada | produksi / beli jadi (ada) | update stok (ada) | baru |
| Stok | Produksi, beli jadi | baru (riwayat) | ada | baru | baru (batal catatan) |
| Stok | Batas stok bahan | ada | ada | ada | baru |
| Stok | Pemakaian bahan | ada | - | - | - |
| Penjualan | Pesanan dan nota | ada | ada | baru | ada (batal pesanan) |
| Penjualan | Pembayaran | ada | ada | ubah tanggal (ada) | baru |
| Penjualan | Pelanggan | ada | ada | ada | ada |
| Penjualan | Piutang, laporan penjualan | ada | - | - | - |
| Produk | Produk dan resep | ada | ada | ada (nama sama) | ada |
| Produk | Jenis produk (produksi/beli jadi) | ada | - | baru (tombol) | - |
| Produk | Biaya per hari (HPP) | ada | ada | ada | baru |
| Pembelian | Barang masuk (surat jalan) | ada | ada | koreksi (ada) | ada (batal) |
| Pembelian | PO | ada | ada | koreksi (ada) | ada (batal po) |
| Pembelian | Supplier | ada | baru | ganti nama (ada) | baru |
| Pembelian | Harga bahan, laporan pembelian | ada | - | - | - |
| Keuangan | Dompet | ada | ada | baru | baru |
| Keuangan | Catatan uang | ada | ada | ubah kategori (ada, impor BCA) | ada (batal uang) |
| Lainnya | Ingatan ejaan dan nama | ada | lewat Ya | baru | ada (lupa) |

Laporan (piutang, penjualan, pembelian, pemakaian, laba) hanya dilihat;
angkanya dihitung dari catatan, jadi tidak diberi Tambah/Ubah/Hapus.

## Aturan

- Login memakai akun Telegram. Server memeriksa tanda tangan data Mini App
  dari Telegram, jadi tidak ada kata sandi baru. Hanya Owner dan Admin yang
  terdaftar di bot yang bisa membuka.
- Hak sama dengan bot: yang hanya Owner di bot (HPP, laba, impor BCA, dan
  lain-lain) juga hanya Owner di Mini App.
- Mini App memakai aturan dan kode yang sama dengan perintah chat, jadi
  hasilnya sama persis dengan mengetik di chat.
- Hapus selalu minta konfirmasi dan dicatat sebagai pembatalan (ada jejak:
  siapa dan kapan), stok dan saldo ikut dikoreksi. Data tidak dihapus
  permanen, agar laporan tetap benar.
- Tidak ada yang disimpan sebelum Simpan ditekan, sama seperti pratinjau
  di chat.
- Data tetap di server sendiri. Halaman tidak memanggil layanan luar. Data
  keuangan tidak pernah dikirim ke Claude.
- Satu baris salah tidak membatalkan baris lain: baris yang benar disimpan,
  yang salah ditandai dengan alasannya.

## Yang perlu disiapkan Owner

- Satu alamat web (subdomain) dengan HTTPS yang mengarah ke server
  `aios-prod-01`. Telegram hanya mau membuka Mini App lewat HTTPS.
- Pengaturan tombol Mini App di BotFather (langkahnya ditulis saat
  pemasangan).

## Tahapan

- W1a: dasar. Login Telegram, menu 6 bagian, dan satu layar penuh: stok
  barang jadi (lihat, catat produksi dan beli jadi dalam satu tabel, update
  stok, batal catatan).
- W1b: Produk (termasuk jenis dan isi ikat), Pelanggan, Supplier.
- W1c: Pesanan, nota, pembayaran; Barang masuk dan PO.
- W1d: Keuangan (dompet, catatan uang, kategori). Tetap bisnis saja.
- W1e: Owner mencoba semua layar, lalu tombol yang tidak perlu dihilangkan.

Setiap tahap satu PR, diuji tanpa data nyata, dan Owner yang merge serta
memasang di server.

## Pertanyaan untuk Owner

1. Alamat web: subdomain apa yang dipakai, dan domainnya sudah ada atau
   perlu dibeli?
2. Siapa yang boleh membuka Mini App: Owner dan Admin (seperti bot), atau
   Owner saja dulu?
3. Hapus sebagai pembatalan dengan jejak (disarankan), atau hapus permanen?
4. Keuangan masuk Mini App di W1d, atau ditunda sampai yang lain stabil?
5. Kode dikerjakan di proyek Duet mana: Admin usaha untuk W1a–W1c dan
   Keuangan untuk W1d?

Sementara Mini App belum jadi, perbaikan form chat (satu form, satuan
otomatis, baris salah tidak membatalkan semua) tetap dikerjakan di Admin
usaha.
