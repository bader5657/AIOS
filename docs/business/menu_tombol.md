# Menu tombol (rencana M1)

Owner 2026-12-15: "buatkan menunya biar saya tinggal klik". Perintah Admin
usaha yang sudah ada sekarang bisa dipilih lewat tombol. Tanpa migrasi, tanpa
pengaturan baru di `runtime.env`.

> Sejak W2 (`web.md`) semua menu ini dipakai di web AIOS. Bila
> `AIOS_TELEGRAM_REPORTS_ONLY=1` dipasang, menu di Telegram tidak muncul lagi:
> bot hanya mengirim laporan dan tautan `web`.
> Di web juga ada menu **📊 Grafik** (W7): penjualan per bulan, produk terlaris,
> piutang per pelanggan, dan stok bahan dibanding batas.
> Setiap tabel web dan halaman Grafik punya tombol **📥 Unduh Excel** (W8).
> Di HP ada menu bawah (Ringkasan, Grafik, Ketik, Menu); ☰ Menu berisi semua halaman (W9).
> Menu **🕘 Riwayat** (W10) berisi catatan 30 hari terakhir: barang masuk, PO, pesanan,
> pembayaran, dan catatan uang (catatan uang hanya untuk Owner).
> "Biasanya" (R1e-1): supplier biasa di tabel Stok bahan menipis, cara bayar biasa di isian pembayaran.
> Ringkasan dibuka dengan **📋 Kerja hari ini** (R1e-3): tagih, kirim, beli, beri kategori.
> Menu **⚖️ Neraca** (K2, khusus Owner, bagian Laporan): harta, utang, modal hari ini.
> Menu **🔎 Analisa usaha** (L1, khusus Owner, bagian Laporan): pola PO, pelanggan, perkiraan bulan depan, harga bahan dan uang usaha (`analisa_usaha.md`).
> Menu **🧭 Arahan Owner** (M4, khusus Owner, bagian Akun): aturan Owner yang dibaca agent (`arahan_owner.md`); bagian 🗣️ Gaya bahasa usaha dengan 💾 Simpan gaya bahasa (CR5, `creative_agent.md`).
> Menu **🗺️ Peta AIOS** (Chief of Staff CS1, khusus Owner, bagian Akun): persen selesai AIOS menuju 90% (`peta_aios.md`).
> Menu **📜 Aturan AIOS** (Decision Engine O10, khusus Owner, bagian Akun): aturan usulan AI dan hitungan hari ini (`aturan_aios.md`).
> Menu **🛠️ Teknis** (CTO CT1, khusus Owner, bagian Akun, web saja): kesehatan server, hanya dilihat (`cto.md`). Tanya teknis lewat 💬 Ketik, mis. "backup semalam aman?" (CT5).

## Cara membuka

- Ketik `/start` atau `/menu`, atau ketik `menu`.
- Setelah `/start`, di chat pribadi muncul tombol **📋 Menu** di bawah kotak
  ketik. Tombol itu tetap ada; tekan kapan saja untuk membuka menu.
- Tombol **Menu** bawaan Telegram (di kiri kotak ketik) juga berisi `/menu`.

## Isi menu

| Bagian | Tombol → perintah yang dijalankan |
|---|---|
| 📦 Stok | Stok bahan `stok`, Stok barang jadi `stok barang`, Catat stok masuk `catat stok`, Update stok `update stok`, Catat produksi `produksi`, Catat beli jadi `beli jadi`, Pemakaian bahan `pemakaian` |
| 🧾 Penjualan | Pesanan `pesanan`, Piutang `piutang`, Daftar pelanggan `pelanggan`, Tambah pelanggan `catat pelanggan`, 🗺️ Rencana pesanan `rencana` (O9, `perencana.md`), Laporan penjualan `laporan penjualan` |
| 🏷️ Produk | Daftar dan tambah produk `produk`, Baca produk dari foto atau Excel/CSV (penjelasan saja; DK3), HPP `hpp` |
| 🛒 Pembelian | Catat barang masuk `catat barang masuk`, Catat PO `catat po`, Sisa PO `sisa po`, Laporan pembelian `laporan pembelian`, Harga bahan `harga`, Daftar supplier `supplier` |
| 💰 Keuangan | Saldo dompet `dompet`, Cara pakai keuangan `keuangan` |
| ⚙️ Lainnya | 📚 Pengetahuan `pengetahuan` (Owner; tanya `tanya: …`, simpan berkas `simpan pengetahuan`, DK2; link web/YouTube `baca <link>` lalu ✅, I5; berkas video lewat 📎 lalu ✅, I6; ringkasan seluruh isi `ringkas P-n`, otomatis untuk Word/PDF/teks, DK4), Ekspor Excel `ekspor`, Status bot `status`, Ingatan ejaan dan nama `ingatan` (memori pilihan, M2) |

Perintah suara (I3, `perintah_suara.md`): di web, tombol **🎤 Rekam suara** ada di bawah kotak ketik setiap
halaman, bukan di menu. Kalimat yang terdengar berjalan persis seperti diketik.
I3-b: di isian berkolom (➕ Tambah, ✏️ Ubah, 🗣️ Gaya bahasa usaha, 🖼️ Gambar) ada tombol kecil **🎤** di
samping setiap kolom tulisan (bukan kolom angka). Kata yang terdengar hanya mengisi kolom itu; simpan tetap
dengan tombol isian.

## Aturan

- Tombol menjalankan perintah **persis seperti bila diketik** oleh orang yang
  menekan tombol. Hak akses (Owner / Admin / Karyawan) dan langkah
  Simpan / Batal tidak berubah. Menu sendiri tidak menyimpan apa pun.
- Perintah yang perlu diisi (form produk, pesanan, barang masuk, update stok)
  tetap mengirim form atau cara pengisiannya; isinya tetap diketik lalu dikirim.
- Bila fiturnya belum aktif di server, bot menjawab "Fitur ini belum aktif di
  server."
- Data tombol hanya berisi kunci tetap dari kode (`mn:` bagian, `mr:` perintah),
  bukan teks bebas.

## Uji di server (M1–M5)

1. M1: ketik `/start`. Hasil: `Version : 0.2.0`, lalu tombol 📋 Menu di bawah
   kotak ketik dan pesan "Menu AIOS" dengan 6 tombol bagian.
2. M2: tekan 📦 Stok. Hasil: pesan yang sama berganti menjadi 5 tombol stok dan
   ⬅️ Kembali. Tekan ⬅️ Kembali: kembali ke 6 bagian.
3. M3: tekan 📦 Stok → Stok bahan. Hasil: sama dengan mengetik `stok`.
4. M4: tekan 🏷️ Produk → Baca produk dari foto. Hasil: penjelasan cara kirim
   foto dengan keterangan `baca produk`; tidak ada yang disimpan.
5. M5: tekan tombol 📋 Menu di bawah kotak ketik. Hasil: menu terbuka lagi.

## M1b: Tambah, Ubah, Hapus di setiap menu (Owner 2026-12-17)

Owner 2026-12-17: "Sementara pakai telegram seperti awal saja. Semua menu
beri input update delete", "tinggal nanti menghilang yang tidak perlu".
Status: usulan, belum ada kode. Mini App (W1, `mini_app.md`) ditunda.

### Bentuk

1. Menu utama tetap 6 bagian.
2. Di dalam bagian, setiap menu membuka sub menu berisi empat tombol:
   📋 Lihat, ➕ Tambah, ✏️ Ubah, 🗑️ Hapus, lalu ⬅️ Kembali.
3. Semua menu mendapat empat tombol itu dulu. Bila sebuah tombol tidak
   berarti untuk menu itu (mis. Tambah di Laporan penjualan), bot menjawab
   satu kalimat ke mana harus pergi (mis. "Laporan dihitung dari pesanan;
   ubah lewat 🧾 Pesanan"). Setelah Owner mencoba, tombol yang tidak perlu
   dihilangkan.

### Cara kerja tiap tombol

- **📋 Lihat**: sama dengan perintah daftar yang sudah ada.
- **➕ Tambah**: dua pesan terpisah, cara singkat lalu form kosong yang
  dibuat dari daftar terdaftar (nama tanpa ukuran). Disalin, diisi, dikirim,
  pratinjau, Simpan.
- **✏️ Ubah**: bot menampilkan daftar isi sebagai tombol (paling banyak 8
  per halaman, ▶️ Berikutnya; atau ketik nama untuk mencari). Setelah dipilih,
  bot mengirim form yang sudah terisi. Owner mengganti yang perlu, kirim,
  pratinjau, Simpan. Judul form memakai nomor atau kunci tetap, jadi nama
  boleh diganti tanpa membuat "belum terdaftar".
- **🗑️ Hapus**: pilih dari daftar tombol yang sama, lalu "Hapus …? Ya /
  Batal". Hapus dicatat sebagai pembatalan dengan jejak (siapa, kapan); stok
  dan saldo ikut dikoreksi. Bila yang dihapus masih dipakai (mis. produk di
  pesanan yang belum selesai), bot menyebutnya dulu sebelum Ya.
- Tidak ada yang tersimpan sebelum Simpan atau Ya. Satu baris salah tidak
  membatalkan baris lain.
- Hak akses tetap seperti perintah yang ada sekarang.

### Menu dan yang perlu dibuat

| Bagian | Menu | Tambah | Ubah | Hapus |
|---|---|---|---|---|
| 📦 Stok | Stok bahan | arahkan ke barang masuk | update stok (ada) | baru |
| 📦 Stok | Stok barang jadi | `catat stok` satu form (ada) | update stok (ada) | baru |
| 📦 Stok | Catatan produksi dan beli jadi | ada | baru | baru (batal catatan) |
| 📦 Stok | Batas stok bahan | ada | ada | baru |
| 📦 Stok | Pemakaian bahan | arahkan | arahkan | arahkan |
| 🧾 Penjualan | Pesanan dan nota | ada | ada (M1b-2) | ada (M1b-2, tombol) |
| 🧾 Penjualan | Pembayaran | ada | ubah tanggal (ada) | ada (tahap hapus pembayaran, tombol, migrasi 0035) |
| 🧾 Penjualan | Pelanggan | ada | ada, judul dengan kunci tetap | ada |
| 🧾 Penjualan | Piutang, laporan penjualan | arahkan | arahkan | arahkan |
| 🏷️ Produk | Produk dan resep | ada | ada (M1b-2: pilih, form terisi) | ada (M1b-2, tombol) |
| 🏷️ Produk | Biaya per hari (HPP) | ada | ada | ada (M1b-2, tombol) |
| 🏷️ Produk | 📣 Konten (KT1, Owner dan Admin) | cara buat konten (di web: isian) | tidak ditampilkan | tidak ditampilkan |
| 🏷️ Produk | 🖼️ Gambar (AS1, Owner dan Admin) | cara buat gambar (di web: isian dengan foto) | tidak ditampilkan | tidak ditampilkan |
| 🗂️ Katalog (web, AS5, Owner dan Admin) | 🌐 Website / 📱 Media sosial | semua produk jadi otomatis (sheet tidak), 📷 Foto umum katalog, 📥 Unduh gambar, 📥 Unduh PDF, 📥 Persegi / 📥 Tegak, ✍️ Tambah keterangan; `katalog <produk>` di 💬 Ketik lalu ✅ | tidak ditampilkan | tidak ditampilkan |
| 🏷️ Produk | 🎨 Kampanye (CR1, Owner dan Admin) | cara buat rencana (di web: isian) | tidak ditampilkan | tidak ditampilkan |
| 🛒 Pembelian | Barang masuk | ada | koreksi (ada) | ada (batal) |
| 🛒 Pembelian | PO | ada | koreksi (ada) | ada (batal po) |
| 🛒 Pembelian | Supplier | dari surat jalan (ada) | ganti nama (M1b-3, tombol) | gabung ke supplier lain (M1b-3, tombol) |
| 🛒 Pembelian | Harga bahan, laporan pembelian | arahkan | arahkan | arahkan |
| 💰 Keuangan | Dompet | ada | ganti nama (M1b-4, tombol) | tutup bila saldo 0 (M1b-4, tombol, migrasi 0034) |
| 💰 Keuangan | Catatan uang | ada | ketik ulang / kategori impor (M1b-4, tombol) | ada (M1b-4, tombol) |
| 💰 Keuangan | 📈 Saran bulanan (K5b, hanya Owner) | buat saran bulanan sekarang | tidak ditampilkan | tidak ditampilkan |
| 💰 Keuangan | 🏦 Utang (K6, hanya Owner) | cara catat utang dan pinjaman | arahkan (`batal utang U-n`, ketik ulang) | arahkan (`batal utang U-n`) |
| ⚙️ Lainnya | Ingatan ejaan dan nama | lewat Ya | ada (M1b-3, tombol) | ada (M1b-3, tombol) |
| ⚙️ Lainnya | Ekspor, status | arahkan | arahkan | arahkan |

"arahkan" = tombol menjawab ke menu mana harus pergi.

### Tahapan

- M1b-1: bentuk sub menu empat tombol untuk semua menu, dan Stok.
- M1b-2: Penjualan dan Produk.
- M1b-3: Pembelian dan Lainnya.
- M1b-4: Keuangan (tanpa data nyata).
- M1b-5: Owner mencoba, tombol yang tidak perlu dihilangkan. Dibuat
  2026-12-20: Tambah, Ubah, dan Hapus di lima menu yang hanya untuk dilihat
  (📉 Pemakaian bahan, 📊 Laporan penjualan, 💲 Harga bahan, 📥 Ekspor Excel,
  🩺 Status bot; 15 tombol) tidak ditampilkan; di menu itu tinggal 📋 Lihat.
  Tombol ini dulu hanya menunjuk ke menu lain. Perintah yang diketik tetap
  sama, dan tombol lama di pesan Telegram tetap menjawab. 📷 Baca produk dari
  foto tetap empat tombol (pilihan Owner). Bisa dimunculkan lagi
  (`HIDDEN` di `core/adapters/telegram/menu.py`). Dipasang 2026-12-20 (MT1,
  PR #514): 💲 Harga bahan hanya menampilkan 📋 Lihat.

Owner 2026-12-17: "Kita kerjakan disini semua saja": semua kode dikerjakan
di sesi Claude Code ini, bukan di Duet. Satu PR per tahap, Owner yang merge
dan memasang.

### M1b-1: sub menu empat tombol dan bagian Stok

- Semua 22 menu di 6 bagian sudah memakai sub menu 📋 Lihat, ➕ Tambah,
  ✏️ Ubah, 🗑️ Hapus (`core/adapters/telegram/menu.py`). Tombol yang belum
  punya perintah menjawab cara sementara atau "sedang dibuat"; diisi di
  M1b-2 sampai M1b-4. Tombol menu lama (`mr:`) di pesan sebelumnya tetap jalan.
- 🏭 Produksi dan 🛍️ Beli jadi (`core/app/stock_records.py`, migrasi 0033):
  - `riwayat produksi` / `riwayat beli jadi`: 15 catatan terbaru yang masih
    berlaku. Semua anggota boleh melihat.
  - `hapus produksi` / `hapus beli jadi`: pilih catatan (10 terbaru), bot
    menampilkan stok sebelum dan sesudah, lalu 🗑️ Ya, hapus / ❌ Batal.
  - `ubah produksi` / `ubah beli jadi`: sama, lalu bot langsung mengirim
    cara dan form produksi / beli jadi untuk mencatat yang benar.
  - Hanya Owner dan Admin; Owner diberi tahu bila Admin yang melakukan.
  - Catatan lama tidak dihapus dari database: pembatalan dicatat sebagai
    gerakan stok `CANCEL` yang menunjuk catatannya, sekali saja. Beli jadi
    yang dibatalkan tidak dihitung lagi sebagai pembelian di laporan laba.
  - Bila stok produk sekarang lebih kecil dari jumlah catatan (sudah
    terjual atau sudah dihitung ulang), bot menolak dan meminta update stok.
  - Sebelum migrasi 0033 dipasang: riwayat tetap jalan, hapus / ubah
    menjawab "belum dipasang di server (migrasi 0033)".
- Bagian Stok lain: Stok bahan (Lihat `stok`, Ubah `sisa bahan`), Stok barang
  jadi (Lihat `stok barang`, Tambah `catat stok` satu form, Ubah `update stok`), Batas stok (Lihat `batas`,
  Tambah/Ubah `atur batas`, Hapus = tulis 0), Pemakaian (Lihat `pemakaian`).

Pemasangan di server (Owner):

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| MB1 | Backup | `BACKUP OK` |
| MB2 | Ambil kode terbaru | `KODE OK` |
| MB3 | Migrasi `0033_product_stock_cancel.up.sql` (tidak ada hak akses baru: bot sudah boleh menambah gerakan stok) | `ALTER TABLE` |
| MB4 | Restart `aios` | `active` |
| MB5 | Telegram: 📋 Menu → 📦 Stok → 🏭 Produksi | 4 tombol: Lihat, Tambah, Ubah, Hapus, lalu Kembali |
| MB6 | 🏭 Produksi → 📋 Lihat | riwayat produksi (atau "Belum ada catatan produksi") |
| MB7 | 🏭 Produksi → 🗑️ Hapus, pilih catatan uji, tekan ❌ Batal | "Tidak ada yang dihapus."; stok tidak berubah |

Kembali ke semula: `migrations/postgres/0033_product_stock_cancel.down.sql`
(ditolak bila sudah ada catatan yang dihapus; betulkan stok dengan update stok
dulu bila 0033 memang harus dilepas).

### M1b-2: Penjualan dan Produk

Kode: `core/app/record_edits.py` (tanpa migrasi baru). Setiap tombol
menampilkan pilihan sebagai tombol, jadi tidak perlu mengetik nama atau nomor.

- 💰 Keuangan → 👛 Dompet → ➕ Tambah: di Telegram tetap petunjuk ketik; di web
  isian berkolom (K6c, `web.md`).
- 🏷️ Produk → ✏️ Ubah (`ubah produk`): pilih produk, bot mengirim formnya
  yang sudah terisi (nama, ukuran, harga jual, sambungan, beli jadi, isi
  ikat, bahan, kerja). Salin, ganti yang perlu, kirim. Nama jangan diganti:
  nama lain menjadi produk baru. `ubah produk <nama>` langsung mengirim form.
  Jenis produk (dibuat sendiri / beli jadi) dibetulkan di sini: isi atau
  kosongkan `Beli jadi:` dan `Bahan:`.
  Di web, ✏️ Isi / ubah di isian menjelaskan setiap kotak dan memberi pilihan
  nama bahan dan pekerjaan (S2, `web.md`).
- 🏷️ Produk → 🗑️ Hapus (`hapus produk`): pilih produk, lalu 🗑️ Ya, hapus /
  ❌ Batal. Produk tidak tampil lagi; catatan lamanya tetap.
- 🧾 Pesanan → 🗑️ Hapus (`hapus pesanan`): pilih pesanan (15 terbaru yang
  belum punya nota dan pembayaran), bot menampilkan rinciannya, lalu Ya /
  Batal. Pesanan dibatalkan dengan jejak, sama dengan `batal pesanan P-7`.
- 🧾 Pesanan → ✏️ Ubah (`ubah pesanan`): sama, lalu bot mengirim form
  `Pesanan:` dengan isi lama (pelanggan, tanggal, tempo, catatan, barang
  dengan harganya). Ganti yang perlu dan kirim: tercatat sebagai pesanan
  baru dengan nomor baru.
- 🧮 HPP → 🗑️ Hapus (`hapus biaya`, hanya Owner): pilih biaya, lalu Ya.
  Biaya yang masih dipakai di bagian Kerja produk ditolak dengan nama
  produknya.
- Owner dan Admin mengubah produk dan pesanan; Owner diberi tahu bila Admin
  yang melakukan. Karyawan ditolak. Setiap tekan diperiksa lagi ke database.
- 🗑️ Hapus pembayaran dibuat sebagai tahap tersendiri (lihat "M1b: hapus
  pembayaran" di bawah).

Pemasangan di server (Owner), setelah MB1–MB7:

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| MC1 | Backup | `BACKUP OK` |
| MC2 | Ambil kode terbaru | `KODE OK` |
| MC3 | Restart `aios` (tidak ada migrasi) | `active` |
| MC4 | Telegram: 📋 Menu → 🏷️ Produk → ✏️ Ubah | daftar produk sebagai tombol |
| MC5 | Tekan satu produk | dua pesan: petunjuk, lalu form produk yang sudah terisi |
| MC6 | 📋 Menu → 🧾 Penjualan → 🧾 Pesanan → 🗑️ Hapus | daftar pesanan sebagai tombol, atau "Tidak ada pesanan yang bisa dihapus" |
| MC7 | Tekan satu pesanan, lalu ❌ Batal | "Tidak ada yang diubah."; pesanan tetap ada |

Kembali ke semula: ambil kode sebelumnya lalu restart; tidak ada data yang
perlu dikembalikan.

### M1b-3: Pembelian dan Lainnya

Tanpa migrasi baru. Barang masuk dan PO sudah punya Ubah / Hapus lewat
koreksi (ada sebelumnya); Harga bahan mengikuti PO dan barang masuk.

- 🏢 Supplier → ✏️ Ubah (`ubah supplier`): daftar supplier sebagai tombol;
  tekan satu, bot bertanya nama barunya (balas pesan itu).
- 🏢 Supplier → 🗑️ Hapus (`hapus supplier` atau `gabung supplier`): pilih
  supplier, lalu pilih supplier yang benar. Surat jalan tidak hilang: semuanya
  dihitung untuk supplier yang dipilih, nama lama tidak tampil lagi. Hanya
  Owner dan Admin; Owner diberi tahu bila Admin yang melakukan.
- 🧠 Ingatan → 🗑️ Hapus (`hapus ingatan` atau `lupa`): pilih ingatan, lalu
  🗑️ Ya, hapus / ❌ Batal. Hanya Owner.
- 🧠 Ingatan → ✏️ Ubah (`ubah ingatan`): pilih ingatan, bot mengirim
  perintah `ingat <jenis> <kata> = <arti>`. Salin, ganti arti di belakang
  `=`, kirim, lalu tekan Ya. Ingatan lama diganti. Hanya Owner.
- Ekspor dan Status hanya untuk dilihat; tombol lainnya menjelaskan itu.

Pemasangan di server (Owner):

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| MD1 | Backup | `BACKUP OK` |
| MD2 | Ambil kode terbaru | `KODE OK` |
| MD3 | Restart `aios` (tidak ada migrasi) | `active` |
| MD4 | Telegram: 📋 Menu → 🛒 Pembelian → 🏢 Supplier → ✏️ Ubah | daftar supplier sebagai tombol |
| MD5 | 📋 Menu → ⚙️ Lainnya → 🧠 Ingatan → 🗑️ Hapus, pilih satu, tekan ❌ Batal | "Tidak ada yang dihapus."; ingatan tetap ada |

Kembali ke semula: ambil kode sebelumnya lalu restart.

### M1b-4: Keuangan

Kode: `core/app/finance.py` (tombol menu) dan migrasi 0034 (hanya untuk ubah
nama dan hapus dompet). Tidak ada data uang nyata di kode, tes, atau PR.

- 🧾 Catatan uang → 🗑️ Hapus (`hapus uang` atau `batal uang`): 15 catatan
  terakhir sebagai tombol; pilih, lalu 🗑️ Ya, batalkan / ❌ Batal. Sama
  dengan `batal uang K-12`: catatan tetap ada, ditandai batal, saldo
  dihitung ulang. Owner dan Admin (Admin hanya dompet usaha); Owner diberi
  tahu.
- 🧾 Catatan uang → ✏️ Ubah (`ubah uang`): pilih catatan.
  - Catatan ketikan: setelah Ya, catatan dibatalkan dan bot mengirim
    kalimatnya (mis. `keluar 10.000 listrik dari Kas tgl 05-12-2026`).
    Salin, ganti yang salah, kirim: tercatat dengan nomor K baru.
  - Catatan impor BCA (hanya Owner): bot menampilkan kategori sebagai tombol;
    tekan yang benar. Jumlah, tanggal, dan nomornya tetap.
- 👛 Dompet → ✏️ Ubah (`ubah dompet`, hanya Owner): pilih dompet, bot
  mengirim `ganti nama dompet <lama> menjadi <lama>`. Ganti nama di
  belakang "menjadi", kirim. Catatan lama ikut nama baru.
- 👛 Dompet → 🗑️ Hapus (`hapus dompet`, hanya Owner): hanya dompet yang
  saldonya 0 dan tidak menerima pembayaran pesanan. Bila saldo masih ada,
  bot menyarankan `pindah` dulu. Dompet ditutup: catatannya tetap ada dan
  ikut laporan, tetapi tidak ditawarkan lagi.
- Setiap ganti nama dan tutup dompet dicatat di `finance_wallet_changes`.
  Sebelum migrasi 0034: ubah dan hapus dompet menjawab "belum dipasang".

Pemasangan di server (Owner). Urutannya penting: kode dulu, lalu migrasi
dan hak akses, lalu restart segera.

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| ME1 | Backup | `BACKUP OK` |
| ME2 | Ambil kode terbaru | `KODE OK` |
| ME3 | Migrasi `0034_finance_wallet_changes.up.sql` | `ALTER TABLE`, `CREATE TABLE` |
| ME4 | Hak akses `scripts/admin/finance_wallet_changes_runtime_role.sql` | `GRANT` dua kali |
| ME5 | Restart `aios` | `active` |
| ME6 | Telegram: 📋 Menu → 💰 Keuangan → 🧾 Catatan uang → 🗑️ Hapus | catatan uang sebagai tombol, atau "Belum ada catatan uang" |
| ME7 | Pilih satu, tekan ❌ Batal | "Tidak ada yang diubah."; saldo tetap |
| ME8 | 👛 Dompet → ✏️ Ubah | dompet sebagai tombol |

Kembali ke semula: `migrations/postgres/0034_finance_wallet_changes.down.sql`
(dompet yang sudah ditutup terbuka lagi; hak ganti nama dicabut), lalu kode
sebelumnya dan restart.

### M1b: hapus pembayaran

Kode: `core/app/record_edits.py` dan migrasi 0035. Butuh M1b-4 (PR #475)
sudah di-merge lebih dulu.

- 💵 Pembayaran → 🗑️ Hapus (`hapus pembayaran` atau `hapus bayar`): 15
  pembayaran terakhir yang masih berlaku sebagai tombol (nomor pesanan,
  pelanggan, jumlah, cara bayar, tanggal). Pilih, bot menampilkan rinciannya,
  lalu 🗑️ Ya, hapus / ❌ Batal.
- Setelah Ya: pembayaran tidak dihapus dari database, tetapi ditandai batal
  (siapa dan kapan). Pembayaran itu tidak lagi dihitung di sisa pesanan,
  laporan penjualan, dan saldo dompet. Bot menampilkan sisa pesanan yang
  baru. Pembayaran yang sudah batal tidak bisa diubah lagi.
- Hanya Owner dan Admin; Owner diberi tahu bila Admin yang menghapus.
- Bila salah hapus: catat lagi dengan `bayar <nomor> <jumlah> <cara>`.
- Sebelum migrasi 0035: tombol menjawab "belum dipasang di server".

Pemasangan di server (Owner), setelah ME1–ME8. Urutannya: kode dulu, lalu
migrasi dan hak akses, lalu restart segera.

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| MF1 | Backup | `BACKUP OK` |
| MF2 | Ambil kode terbaru | `KODE OK` |
| MF3 | Migrasi `0035_sales_payment_cancel.up.sql` | `ALTER TABLE`, `CREATE FUNCTION`, `CREATE TRIGGER` |
| MF4 | Hak akses `scripts/admin/sales_payment_cancel_runtime_role.sql` | `GRANT` |
| MF5 | Restart `aios` | `active` |
| MF6 | Telegram: 📋 Menu → 🧾 Penjualan → 💵 Pembayaran → 🗑️ Hapus | pembayaran sebagai tombol, atau "Belum ada pembayaran yang bisa dihapus." |
| MF7 | Pilih satu, tekan ❌ Batal | "Tidak ada yang diubah."; sisa pesanan tetap |

Kembali ke semula: `migrations/postgres/0035_sales_payment_cancel.down.sql`
(ditolak bila sudah ada pembayaran yang dibatalkan), lalu kode sebelumnya dan
restart.

### M1b: pasang sekaligus (M1b-1 sampai hapus pembayaran)

Semua tahap M1b sudah di-merge (PR #473–#476). Bila belum ada yang
dipasang, cukup langkah ini (menggantikan MB, MC, MD, ME, MF). Dijalankan
Owner di `aios-prod-01` sebagai `aiosadmin`, satu langkah sekali.

Urutan penting: kode baru diambil tanpa restart, lalu migrasi dan hak akses,
lalu restart segera. Bot lama yang masih jalan menolak hak akses baru,
jadi jarak MP4 ke MP7 sebaiknya singkat.

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| MP1 | Cek migrasi mana yang sudah ada (hanya membaca) | tiga baris `0033`, `0034`, `0035` dengan `t` (sudah) atau `f` (belum) |
| MP2 | Backup | `BACKUP OK` |
| MP3 | Ambil kode terbaru, tanpa restart | `KODE OK` |
| MP4 | Migrasi 0033 (lewati bila MP1 `t`) | `ALTER TABLE` |
| MP5 | Migrasi 0034 dan hak aksesnya (lewati bila MP1 `t`) | `ALTER TABLE`, `CREATE TABLE`, `GRANT` dua kali |
| MP6 | Migrasi 0035 dan hak aksesnya (lewati bila MP1 `t`) | `ALTER TABLE`, `CREATE FUNCTION`, `CREATE TRIGGER`, `GRANT` |
| MP7 | Restart `aios` | `active` |
| MP8 | Telegram: 📋 Menu | enam bagian; setiap menu punya Lihat, Tambah, Ubah, Hapus |

Setelah MP8: M1b-5, Owner mencoba semua tombol dan menyebut yang tidak perlu.

### K5b: 📈 Saran bulanan (2026-12-20)

Menu 💰 Keuangan mendapat **📈 Saran bulanan** (hanya Owner): 📋 Lihat
menjalankan `saran bulanan`; ➕ Tambah menjalankan `buat saran bulanan`.
Ubah dan Hapus tidak ditampilkan: saran disimpan sebagai riwayat. Rincian di
`keuangan.md`, "K5".

### KT1: 📣 Konten (2026-12-20)

Menu 🏷️ Produk mendapat **📣 Konten** (Owner dan Admin): 📋 Lihat menjalankan
`konten` (draf terbaru); ➕ Tambah menjelaskan `buat konten …` (di web: isian).
Ubah dan Hapus tidak ditampilkan: draf disimpan sebagai riwayat. Ditaruh di
🏷️ Produk supaya menu utama tetap enam tombol. Rincian di `pembuat_konten.md`.
KT3 (2026-12-21): di bawah setiap draf ada tombol **✅ Tandai sudah dipakai**
(data tombol `kt:p:<nomor>`); ketik `pakai konten D-3` atau `cari konten <kata>`.
KT4 (2026-12-23): bila kunci Buffer terpasang, draf Instagram, Facebook, dan
TikTok yang belum dipakai juga punya tombol **📤 Kirim ke Buffer** (data tombol
`kt:b:<nomor>`; rincian di `pembuat_konten.md`).
KT4-d: produk draf belum punya foto → kirim fotonya dengan keterangan
`gambar D-3`; gambarnya dibuat untuk draf itu dan ikut terkirim lewat 📤.
Tabel 📣 Konten di web: kolom Gambar, lalu Dipakai, lalu tombol 📄 Buka dan
📤 Kirim ke Buffer per baris (mengetik `kirim konten D-3 ke buffer`).

### AS1–AS3: 🖼️ Gambar (2026-12-21)

Menu 🏷️ Produk mendapat **🖼️ Gambar** (Owner dan Admin): 📋 Lihat menjalankan
`gambar` (gambar terbaru); ➕ Tambah menjelaskan cara mengirim foto dengan
keterangan `gambar <produk> [polos|bingkai|label] [tulisan: ...]` (di web:
isian dengan unggah foto). Ubah dan Hapus tidak ditampilkan: gambar disimpan
sebagai riwayat. Di bawah setiap draf 📣 Konten ada tombol **🖼️ Buat gambar**
(data tombol `gb:d:<nomor draf>`). AS4 (2026-12-21): ➕ Tambah juga menyebut
pilihan `latar putih`. Rincian di `aset_digital.md`.

### CR1: 🎨 Kampanye (2026-12-21)

Menu 🏷️ Produk mendapat **🎨 Kampanye** (Owner dan Admin): 📋 Lihat menjalankan
`kampanye` (rencana terbaru); ➕ Tambah menjelaskan `buat kampanye …` (di web:
isian). Ubah dan Hapus tidak ditampilkan: rencana disimpan sebagai riwayat. Di
bawah rencana, tiap butir punya tombol **📣 Konten n** (data `cr:k:<rencana>:<butir>`)
dan **🖼️ Gambar n** (data `cr:g:<rencana>:<butir>`). Rincian di
`creative_agent.md`.

### K6: 🏦 Utang (2026-12-20)

Menu 💰 Keuangan mendapat **🏦 Utang**: 📋 Lihat menjalankan `utang`;
➕ Tambah, ✏️ Ubah, dan 🗑️ Hapus menjelaskan cara mengetik (`catat utang`,
`catat pinjaman`, `bayar angsuran`, `bayar utang`, `batal utang U-n`). Hanya
Owner: di web halaman ini tidak ada untuk Admin dan Karyawan (404); di
Telegram tombolnya tampil, tetapi perintahnya menjawab "hanya Owner" untuk
yang lain. Rincian di `keuangan.md`, "K6". Dipasang 2026-12-20.
Di web, ➕ Tambah membuka isian berkolom (K6b, `web.md`).
