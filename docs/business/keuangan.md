# Keuangan

Staf ahli Keuangan AIOS: mencatat uang usaha dan pribadi, menyusun laporan,
dan (nanti) menjadi penasihat yang bisa diajak diskusi lewat Telegram.
Semua data keuangan **tersimpan dan dihitung di server sendiri**.

## Keputusan Owner (2026-12-11)

- Tahapan K1–K4 disetujui. K5 (penasihat) disetujui Owner 2026-12-20, lihat "K5" di bawah.
  - K1: dompet dan catatan uang; impor mutasi BCA.
  - K2: laporan laba rugi, arus kas, neraca, dan rekap pagi.
  - K3: dashboard.
  - K4: keuangan pribadi. **Dihapus dari rencana** (Owner 2026-12-11).
  - K5: penasihat. Angka dihitung oleh kode AIOS; AI lokal hanya menjelaskan dan diajak diskusi.
- Fokus **bisnis saja** (Owner 2026-12-11). Dompet pribadi dan kategori
  pribadi dihapus dari kode (K1-a): tidak bisa dibuat, tidak ditampilkan, dan
  catatan dengan kategori pribadi dari sebelum keputusan ini tidak muncul di
  `catatan uang` dan tidak bisa dibatalkan lewat bot.
- Akses untuk sementara hanya Owner dan Admin.
  - Admin hanya melihat dan mencatat dompet **usaha**.
  - Dompet pribadi dan campuran hanya untuk Owner.
- Uang usaha dan pribadi dipisah walaupun ada di satu rekening. Rekening BCA
  yang dipakai keduanya adalah dompet **campuran**. Setiap catatan tetap
  berlabel usaha atau pribadi lewat kategorinya.
- Riwayat Januari–November 2026 diambil dari PDF e-Statement BCA. Owner
  mengunduhnya dan mengirimnya ke bot tanpa kata sandi (K1-b). Mulai tahun
  depan semua dicatat lewat bot.
- Data keuangan tidak dikirim ke AI luar. Kalimat bebas yang membicarakan
  uang (saldo, dompet, gaji, BCA, listrik, ...) hanya dijawab oleh AI lokal
  di server, tidak oleh Claude.

## K1-a: dompet dan catatan uang (migrasi 0028)

| Perintah | Siapa | Isi |
|---|---|---|
| `keuangan` | Owner, Admin | daftar perintah: satu baris per perintah, dikelompokkan (lihat saldo, catat uang, pindah dompet, laporan, kategori, impor); tanpa form kosong. Pertanyaan "bagaimana cara ..." dijawab Otak |
| `dompet` | Owner, Admin | saldo tiap dompet, jumlahnya, ringkasan bulan ini (Admin: dompet usaha saja) |
| `buat dompet Kas Toko usaha 1,5jt` | Owner | dompet baru: usaha / campuran (campuran = rekening yang dipakai campur), saldo awal, boleh `tgl 01-12-2026` |
| `dompet tunai Kas Toko`, `dompet transfer BCA` | Owner | pembayaran pesanan (catat bayar) tunai / transfer otomatis masuk dompet ini |
| `keluar 850rb listrik dari Kas Toko` | Owner, Admin | uang keluar |
| `masuk 2jt modal ke BCA` | Owner, Admin | uang masuk |
| `pindah 5jt dari BCA ke Kas Toko` | Owner, Admin | pindah antar dompet |
| `kategori`, `tambah kategori usaha sablon` | Owner (Admin lihat usaha) | daftar dan tambah kategori |
| `catatan uang` | Owner, Admin | 15 catatan terakhir dengan nomor K-… |
| `batal uang K-12` | Owner, Admin | batalkan catatan, lalu ketik ulang bila perlu |

Cara membaca:

- **Jumlah.** Boleh ditulis `850rb`, `850 ribu`, `15k`, `1,5jt`, `2 juta`,
  `Rp2.000.000` atau `850000`.
- **Tanggal.** Bila tidak ditulis, yang dipakai hari ini. Tanggal lain
  ditulis `tgl 05-12-2026`.
- **Dompet.** Ditulis di akhir: `dari <dompet>` untuk keluar, `ke <dompet>`
  untuk masuk. Nama boleh ditulis sebagian (`kas` untuk Kas Toko). Bila
  hanya ada satu dompet, nama dompet boleh tidak ditulis.
- **Kategori.** Dibaca dari keterangan. Bawaannya (usaha): bahan baku, gaji,
  listrik, air, sewa, ongkir, transport, perawatan, penjualan, modal,
  lain-lain. Bila tidak ada kategori yang dikenali, catatan dicatat sebagai
  lain-lain dengan peringatan.
- **Peringatan, bukan penolakan.** Bot memberi peringatan, tetapi tetap
  mencatat, bila:
  - saldo menjadi minus;
  - tanggal sebelum dompet dibuka atau di masa depan;
  - uang masuk berkategori penjualan dicatat ke dompet yang sudah menerima
    pembayaran pesanan otomatis (agar tidak tercatat dua kali).
- **Pemberitahuan.** Setiap catatan oleh Admin dikirim juga ke Owner.

**Saldo dihitung saat dibaca.** Rumusnya:

saldo = saldo awal + uang masuk − uang keluar ± pindah + pembayaran pesanan

Pembayaran pesanan yang dihitung adalah dengan cara (tunai/transfer) milik
dompet itu, pada atau setelah hari dompet dibuat, dan pesanannya tidak
dibatalkan. Akibatnya:

- tanggal bayar yang diubah ikut terhitung dengan sendirinya;
- pesanan yang dibatalkan otomatis keluar dari saldo.

Catatan hanya bisa ditambah dan dibatalkan, tidak diubah atau dihapus. Hak
database bot membatasi hal ini, dan bot menolak berjalan bila haknya
berlebih. Satu pengecualian (Owner 2026-12-12, pilihan B): kategori catatan
hasil impor BCA bisa diubah (`ubah kategori K-12 listrik`) tanpa membatalkan
catatan. Jumlah, tanggal, dompet, dan keterangan tidak bisa diubah. Siapa dan
kapan kategorinya diubah dicatat di catatan itu (migrasi 0030, trigger di
database yang menjaga aturan ini).

Lewat menu tombol (rencana M1b-4, `menu_tombol.md`): Hapus dan Ubah catatan
uang memakai aturan yang sama (batal lalu ketik ulang; catatan impor hanya
kategorinya). Dompet bisa diganti namanya dan ditutup bila saldonya 0 dan
tidak menerima pembayaran pesanan (migrasi 0034); dompet yang ditutup tetap
ada bersama catatannya.

Belum termasuk K1 (tahap berikutnya): laporan (K2), dashboard (K3), dan
penasihat (K5). Otak belum mengenal
perintah keuangan, jadi ketik perintahnya langsung.

## K1-b: impor PDF e-Statement BCA (migrasi 0029)

Riwayat rekening BCA Januari–November 2026 diambil dari PDF e-Statement
bulanan, sesuai keputusan Owner di atas. Hanya Owner (rekening ini dompet
campuran).

| Perintah | Isi |
|---|---|
| `impor` | dua pesan: langkah impor (satu pesan), lalu perintah lanjutan (`daftar impor`, `batal impor`), satu baris per perintah |
| `impor bca` | 30 menit berikutnya, PDF yang dikirim Owner dibaca sebagai e-Statement (boleh beberapa sekaligus) |
| PDF dengan keterangan `impor bca` | langsung dibaca; atau balas PDF-nya dengan `impor bca` |
| `impor bca ke <dompet>` | bila ada lebih dari satu dompet campuran |
| `daftar impor` | bulan yang sudah diimpor, saldo akhirnya, dan bulan yang belum |
| `batal impor 01-2026` | batalkan satu bulan (impor dan semua catatannya), lalu kirim ulang PDF-nya; bila bulan itu diimpor ke beberapa dompet: `batal impor 01-2026 <dompet>` |

Cara kerja:

- **Dibaca di server sendiri.** PDF dibaca di memori, tidak disimpan
  sebagai file, tidak masuk arsip file umum, dan tidak dikirim ke AI mana
  pun. Dari nomor rekening hanya 4 angka terakhir yang disimpan.
- **PDF teks dan PDF scan.** PDF teks (unduhan biasa dari BCA) dibaca
  langsung. PDF gambar atau hasil scan dibaca dengan Tesseract OCR di
  server; gambar halamannya dibuat sementara di memori (`/dev/shm`) lalu
  langsung dihapus. Tanpa `/dev/shm` PDF scan ditolak, supaya gambarnya
  tidak pernah tertulis ke disk. Hasil OCR melewati pemeriksaan yang sama.
- **Harus cocok dulu.** Bot memeriksa e-Statement dengan angkanya sendiri:
  saldo di setiap baris, jumlah dan banyaknya mutasi masuk (CR) dan keluar
  (DB), dan saldo awal + masuk − keluar = saldo akhir. Bila ada yang tidak
  cocok, tidak ada yang dicatat; bot menyebut selisihnya dan baris pertama
  yang tidak cocok. PDF berkata sandi ditolak.
- **Pratinjau, lalu Simpan.** Setiap bulan mendapat pratinjau: saldo awal,
  masuk, keluar, saldo akhir, jumlah per kategori, dan peringatan. Tidak ada
  yang dicatat sebelum Simpan. Pratinjau berlaku 1 jam (dan hilang bila bot
  dimulai ulang; kirim lagi PDF-nya).
- **Dompet.** Bila belum ada dompet campuran, Simpan pertama membuat dompet
  **BCA** (campuran) dengan saldo awal dari e-Statement, per tanggal 1 bulan
  itu. Karena itu dompet hanya dibuat dari e-Statement **Januari**; bulan
  lain sebelum ada dompet ditolak. Bulan sebelum dompet dibuka juga ditolak
  (sudah termasuk saldo awal, jadi akan tercatat dua kali). Bila sudah ada
  satu dompet campuran, itu yang dipakai. Dompet bernama BCA yang bukan
  campuran tidak pernah dipakai.
- **Satu bulan satu kali.** Bulan yang sudah diimpor ke dompet yang sama
  ditolak. Untuk mengulang: `batal impor 01-2026`, lalu kirim lagi.
- **Kategori** dibaca dari keterangan bank:
  - biaya administrasi, pajak bunga, materai: biaya bank (kategori baru);
  - PLN / listrik: listrik; PDAM: air;
  - transfer keluar ke nama supplier di daftar supplier: bahan baku;
  - transfer masuk dari nama pelanggan di daftar pelanggan: penjualan;
  - kata kategori lain di keterangan (mis. gaji, sewa);
  - selebihnya lain-lain, dengan peringatan jumlahnya.
- **Semua mutasi dicatat apa adanya**, termasuk yang pribadi (data latih;
  pemisahan usaha dan pribadi dikerjakan nanti). Tidak ada yang dilewati.
- **Rupiah utuh.** Bank mencetak sen; catatan dibulatkan ke rupiah terdekat.
  Mutasi di bawah Rp1 dicatat Rp1 (disebut di pratinjau).
- **Tidak tercatat dua kali.**
  - Uang masuk yang sama tanggal dan jumlahnya dengan pembayaran pesanan
    yang sudah masuk dompet ini (dompet transfer) tetap dicatat, tetapi
    disebut di pratinjau; bila memang sama, batalkan salah satu.
  - Bila di bulan itu sudah ada catatan ketikan di dompet ini, pratinjau
    memberi peringatan.
  - Bila saldo dompet menurut bot sebelum bulan itu berbeda dengan saldo
    awal e-Statement, pratinjau memberi peringatan (mis. bulan sebelumnya
    belum diimpor).
- Catatan hasil impor bernomor K-… seperti catatan ketikan, tampil di
  `catatan uang`, dan bisa dibatalkan satu per satu dengan `batal uang K-12`.

Belum termasuk (usulan berikutnya, menunggu keputusan Owner): mengenali tarik tunai
ATM sebagai pindah ke dompet tunai, dan memisahkan usaha dan pribadi.

## Bukti transfer dari foto (tanpa migrasi)

Owner mengirim foto bukti transfer masuk atau keluar ke bot. Bot membaca
fotonya dan mengusulkan: dicatat sebagai **pemasukan** atau **pengeluaran**.
Owner tinggal menekan **Ya** atau **Ubah**. Owner dan Admin (Admin hanya
dompet usaha).

| Perintah | Isi |
|---|---|
| foto dengan keterangan `bukti transfer` (atau `bukti tf`, `catat transfer`) | foto dibaca, lalu usulan dengan tombol Ya / Ubah / Batal |
| foto dengan keterangan `pemasukan` atau `pengeluaran` (Owner 2026-12-14) | sama, tetapi arahnya mengikuti kata itu; bot tidak menebak arah |
| balas foto yang sudah terkirim dengan `bukti transfer`, `pemasukan`, atau `pengeluaran` | sama |
| `bukti transfer` tanpa foto | cara pakai |

Cara kerja:

- **Hanya AI lokal di server (Ollama).** Foto tidak pernah dikirim ke Claude,
  AI Router, atau layanan luar lain, walaupun kunci Claude atau AI Router
  ada di `runtime.env`. Bila AI lokal tidak aktif, bot menolak membaca dan
  meminta Owner mengetik sendiri. Foto diunduh ke memori setelah pemeriksaan
  akses, tidak masuk arsip file umum, dan tidak ditulis ke journal. AI tidak
  diminta menyalin nomor rekening, nomor referensi, atau saldo.
- **Usulan** (keputusan Owner):
  - transfer **masuk** dari pengirim yang cocok dengan pelanggan terdaftar:
    pembayaran pesanan pelanggan itu yang masih punya sisa bayar
    (`bayar P-… <jumlah> transfer <tanggal>`). Bila ada beberapa pesanan,
    bot menampilkan pilihannya (paling banyak 20 tombol; sisanya disebut
    agar diketik sendiri); bila tidak ada, bot bertanya. Bila ada beberapa
    pelanggan dengan nama itu (kota berbeda), bot selalu bertanya dan
    menyebut kotanya;
  - transfer **keluar** ke penerima yang cocok dengan supplier terdaftar:
    keluar, kategori bahan baku;
  - transfer keluar lainnya: bot bertanya dengan pilihan kategori biaya dan
    lain-lain (pilihan pengeluaran ditampilkan lebih dulu);
  - tidak cocok dengan siapa pun, atau arah (masuk / keluar) tidak jelas:
    bot bertanya dan memberi pilihan. Bot tidak menebak.
- **Arah transfer** dibaca dari tulisan di foto (mis. "Dana Masuk", "DB"),
  dari nama pemilik rekening Owner (opsional, `AIOS_FINANCE_OWN_NAMES` di
  `runtime.env`, dipisah koma), dan dari pelanggan / supplier yang cocok.
  Bila ketiganya tidak sama, bot bertanya.
- **Kata Owner menang.** Dengan `pemasukan` hanya pelanggan yang dicocokkan,
  dengan `pengeluaran` hanya supplier. Kata `pemasukan` / `pengeluaran` yang
  diketik tanpa foto tidak diubah (tetap seperti sebelumnya).
- **Cek dobel** (Owner 2026-12-14). Sebelum tombol muncul, bot mencari
  catatan dengan arah, jumlah, dan tanggal yang sama: catatan uang (ketikan
  atau impor PDF), pembayaran pesanan (untuk uang masuk), dan foto lain yang
  masih menunggu jawaban. Bila ada, bot menulis "Mungkin dobel: …" dengan
  nomor K-nya, dan tidak memberi tombol Ya sekali tekan: Owner memilih
  sendiri dari daftar, atau Batal.
- **Nama cocok** bila hurufnya sama tanpa PT / CV / UD / Toko / Bpk / Ibu,
  atau nama terdaftar muncul utuh di nama yang terbaca, atau nama yang
  terbaca terpotong bank (minimal dua kata dan awal nama terdaftar).
- **Tidak ada yang tersimpan sebelum tombol ditekan.** Ya atau pilihan di
  Ubah menjalankan perintah yang sudah ada (`masuk`, `keluar`, atau
  `bayar P-…`), jadi aturan, peringatan, pemberitahuan Admin ke Owner, dan
  `batal uang K-…` sama dengan perintah ketikan. Perintah yang dijalankan
  ditampilkan. Catatannya berketerangan "bukti transfer". Bila perintahnya
  ditolak (mis. pesanan sudah dibatalkan), bot menulis "Belum tercatat" dan
  pilihannya masih bisa dipakai.
- **Dompet**: dompet penerima pembayaran transfer, bila tidak ada dompet
  campuran, bila tidak ada dompet pertama. Tombol **Dompet lain** di Ubah
  menggantinya.
- Tanggal yang tidak terbaca memakai hari ini (disebut di usulan). Status
  gagal / tertunda dan tulisan yang kurang jelas diberi peringatan.
- Usulan berlaku 1 jam, sekali pakai, hanya untuk pengirim foto, dan hilang
  bila bot dimulai ulang.
- PDF mutasi bank (K1-b) tetap untuk koreksi akhir bulan dan tidak diubah.
  Catatan dari bukti transfer adalah catatan ketikan; pratinjau impor PDF
  sudah memberi peringatan bila bulan itu punya catatan ketikan.
- Belum termasuk: foto tanpa keterangan dikenali sebagai bukti transfer
  (pengenal jenis foto Q1, `pengenal_jenis_foto.md`).

### Ingat nama pengirim dan penerima (memori pilihan, Owner 2026-12-16)

Memakai tabel ingatan yang sama dengan Admin usaha (`choice_memories`,
migrasi 0031, `memori_pilihan.md`). Tidak ada tabel atau perintah kedua:
`ingatan` dan `lupa <kata>` berlaku juga untuk nama transfer.

- **Jenis**: pengirim uang masuk diingat sebagai **pelanggan**, penerima
  uang keluar sebagai **supplier**.
- **Bertanya dulu.** Bila nama di foto sudah diingat, sebelum usulan bot
  menulis "Saya ingat: "NAMA" adalah pelanggan. Pakai ini?" dengan
  [✅ Ya] [✏️ Ubah]. Ya: usulan memakai ingatan itu (pelanggan terdaftar:
  pembayaran pesanannya; pelanggan belum terdaftar: penjualan; supplier:
  bahan baku), dan jumlah pemakaian bertambah. Ubah: nama tetap seperti
  terbaca, bot mengusulkan seperti biasa.
- **Ditawarkan setelah dicatat.** Setelah Owner mencatat transfer sebagai
  pembayaran pesanan atau penjualan (pelanggan), atau bahan baku (supplier),
  bot bertanya sekali: "Ingat nama ini? "NAMA" adalah pelanggan." dengan
  [✅ Ya, ingat] [❌ Tidak]. Ingatan dibuat **hanya setelah Owner menekan Ya**.
  Tidak ditawarkan bila nama itu sudah cocok sendiri dengan pelanggan atau
  supplier terdaftar, bila ingatan yang sama baru dipakai, untuk kategori
  lain (modal, biaya, lain-lain), untuk nama pemilik rekening Owner, dan
  kepada Admin.
- **Nama yang dipotong bank** dihubungkan ke pelanggan terdaftar dengan
  perintah yang sudah ada: `ingat pelanggan <nama di bukti> = <nama terdaftar>`
  (atau `ingat supplier ...`). Lain kali bot bertanya "Saya ingat: ...
  adalah pelanggan "Nama Terdaftar". Pakai ini?".
- Kata pengirim foto menang: dengan `pemasukan` hanya ingatan pelanggan
  yang dicari, dengan `pengeluaran` hanya ingatan supplier.
- **Hanya nama yang disimpan.** Nominal, tanggal, nomor rekening, alamat,
  dan nomor telepon tidak pernah masuk tabel ingatan, journal, atau pesan
  ingatan (bot dan database menolak nama yang berisi angka panjang, alamat,
  atau rekening). Pembacaan foto tetap AI lokal di server.
- Sebelum migrasi 0031 dijalankan, bukti transfer berjalan seperti sebelumnya.

## Pemasangan K1-a

1. Backup.
2. Tarik kode.
3. Jalankan migrasi `0028_finance.up.sql`.
4. Jalankan hak akses `scripts/admin/finance_runtime_role.sql`.
5. Restart `aios`.

Tidak ada perubahan `runtime.env`: keuangan ikut aktif bersama barang masuk,
dan menjawab "belum dipasang" sampai migrasi 0028 dijalankan.

## Keputusan Owner 2026-12-11 (lanjutan)

- **Business only.** Dompet bertipe usaha atau campuran. Kategori hanya
  kategori usaha. Dompet dan kategori pribadi dihapus dari kode (lihat
  `CHANGELOG`). Data pribadi yang sudah ada di database (bila ada) tidak
  disentuh.
- **Rekening BCA campuran.** Saat ini belum dipisah. Transaksi pribadi di
  mutasi BCA dicatat apa adanya, sebagai data latih. Pemisahan usaha dan
  pribadi dikerjakan nanti.
- **Impor PDF e-Statement BCA (K1-b).**
  - Semua mutasi dicatat apa adanya; tidak ada yang dilewati.
  - PDF gambar atau hasil scan **diterima**, tidak ditolak. Dibaca dengan
    Tesseract OCR di server, PDF teks dibaca langsung.
  - Pemeriksaan wajib: saldo awal + total masuk − total keluar = saldo akhir,
    total masuk dan keluar cocok dengan ringkasan, dan saldo tiap baris
    berurutan. Bila tidak cocok, tidak ada yang disimpan; bot menampilkan
    selisihnya dan baris pertama yang tidak cocok.
  - Pratinjau dengan tombol Simpan dan Batal. Owner memeriksa sebelum
    disimpan.
  - Pemasangan Tesseract: `sudo apt-get install -y tesseract-ocr tesseract-ocr-eng poppler-utils`, lalu
    pip di venv aplikasi (lihat langkah pemasangan K1-b).

## Pemasangan K1-b

Sesudah K1-a terpasang:

1. Backup.
2. Tarik kode.
3. Pasang pustaka baru `pypdf` dari `requirements.txt` ke venv
   `/opt/aios/runtime/venv`.
4. Untuk PDF scan: `sudo apt-get install -y tesseract-ocr tesseract-ocr-eng poppler-utils`
   (tanpa ini PDF teks tetap bisa; PDF scan dijawab "Tesseract OCR belum
   dipasang").
5. Jalankan migrasi `0029_finance_import.up.sql`.
6. Jalankan hak akses `scripts/admin/finance_import_runtime_role.sql`.
7. Restart `aios`.

Tidak ada perubahan `runtime.env`. Uji: `impor bca`, kirim e-Statement
Januari, periksa pratinjau, Simpan; lalu `daftar impor` dan `dompet`.

## K2: neraca (Owner 2026-12-20)

K2 (laba rugi, arus kas, neraca, rekap pagi) disetujui 2026-12-11. Laba
rugi, arus kas, dan rekap pagi sudah ada; neraca dibuat 2026-12-20.

Keputusan Owner 2026-12-20: **"BCA saya buat bisnis"**. Saldo BCA dihitung
sebagai harta usaha di neraca. Jenis dompet di database tidak diubah
(tetap `campuran`), jadi Admin tetap tidak melihat BCA; laporan lain tidak
berubah.

- `neraca` (hanya Owner; di web: ⚖️ Neraca, menu samping dan ☰ Menu bagian
  Laporan, dengan 📥 Unduh Excel). Dihitung kode dari catatan, tanpa AI.
- Harta: saldo setiap dompet (termasuk BCA), piutang pelanggan (dengan yang
  lewat jatuh tempo), stok bahan × harga terakhir (surat jalan atau PO, sama
  dengan HPP), stok barang jadi × HPP perkiraan (No 9).
- Bahan tanpa harga dan produk tanpa HPP lengkap **tidak ditebak**: tidak
  dihitung, disebut jumlah dan namanya di catatan.
- Utang: sejak K6 (migrasi 0037) berisi sisa utang supplier dan pinjaman
  bank; sebelum itu ditulis "belum dicatat" (Rp0). Modal = harta − utang.
- Kalimat bebas yang menyebut neraca, harta, atau aset hanya dijawab AI lokal.
- Tanpa migrasi. Kode: `core/app/balance_sheet.py`.

Uji (setelah dipasang): `neraca` di 💬 Ketik menampilkan HARTA, UTANG, dan
MODAL; ⚖️ Neraca di web menampilkan tabel yang sama; Admin mendapat "hanya
Owner". Dipasang 2026-12-20 (NR1, PR #516): Harta, Utang, Modal tampil.

## K3: dashboard (2026-12-20)

K3 (dashboard) disetujui bersama K1–K4 (2026-12-11). Dashboard Keuangan
memakai web yang sudah ada, tidak dibuat halaman baru:

- 🏠 Ringkasan (khusus Owner) mendapat dua kartu: **Saldo dompet** (jumlah
  semua dompet, termasuk BCA; membuka 👛 Dompet) dan **Modal (neraca)**
  (membuka ⚖️ Neraca). Admin tidak melihat kartu ini.
- Yang sudah ada sebelumnya tetap: 📊 Grafik (uang masuk per bulan,
  penjualan, piutang), ⚖️ Neraca, 🕘 Riwayat (catatan uang hanya Owner),
  📋 Kerja hari ini ("beri kategori").
- Bila angka uang tidak bisa dihitung, kartu lain tetap tampil (log server:
  `Web: money cards unavailable`). Tanpa migrasi.
- Dipasang 2026-12-20 (DB1, PR #518): kedua kartu tampil.

## K6: utang supplier dan pinjaman bank (Owner 2026-12-20)

Owner 2026-12-20: "Saya hutang ada 2 ke suplier sama ke bank". Angsuran bank
sudah termasuk bunga, jadi cara catatnya diusulkan dan disetujui ("Setuju,
buat dengan cara ini"). Kata "BCA" di teks aplikasi diganti "bank" (Owner
2026-12-20: "Bahasanya jangan BCA bank gitu saja"); `impor bank` sama dengan
`impor bca`.

Semua perintah utang hanya untuk Owner (web: 💰 Keuangan → 🏦 Utang, Admin
dan Karyawan tidak melihatnya). Angka dihitung kode, tanpa AI.

**Pinjaman bank** (dicatat sekali, dengan keadaan sekarang):

- `catat pinjaman <nama> sisa pokok <jumlah> angsuran <jumlah> sisa <n> kali
  tanggal <tgl bayar>`, mis. `catat pinjaman Bank Uji sisa pokok 100jt
  angsuran 3,2jt sisa 36 kali tanggal 5`.
- Tiap bulan: `bayar angsuran <nama> dari <dompet>`. Jumlahnya otomatis
  (angsuran) dan dibagi dua (perkiraan):
  - pokok = sisa pokok ÷ sisa kali: mengurangi utang, bukan biaya
    (kategori `angsuran pokok`);
  - bunga = angsuran − pokok: biaya usaha (kategori `bunga pinjaman`).
  - Angsuran terakhir mengambil sisa pokok; bila sisa pokok masih lebih
    besar dari angsuran, bot meminta mencocokkan dengan bank.
- Jumlah lain (bayar lebih, pelunasan): `bayar angsuran <nama> 10jt dari
  <dompet>` atau `... lunas dari <dompet>`: semuanya pokok, tidak dihitung
  sebagai angsuran bulanan.
- Pengingat: 📋 Kerja hari ini menampilkan "💳 Bayar angsuran ..." mulai 3
  hari sebelum tanggal bayar sampai angsuran bulan itu dicatat. Pinjaman
  yang dicatat setelah tanggal bayar bulan ini mulai diingatkan bulan depan.

**Utang supplier**:

- `catat utang <supplier> <jumlah> jatuh tempo <tanggal>`, mis. `catat utang
  Supplier Uji 25jt jatuh tempo 15-01-2027`. Ketik lagi untuk supplier yang
  sama: utangnya bertambah (jatuh tempo ikut yang terbaru). Nama yang belum
  ada di daftar supplier tetap dicatat, dengan peringatan.
- `bayar utang <supplier> <jumlah|lunas> dari <dompet>`. Tanpa bunga. Dicatat
  sebagai `bahan baku` seperti biasa, jadi tidak masuk laba dua kali (barang
  sudah dihitung dari barang masuk).
- Pengingat: mulai 3 hari sebelum jatuh tempo.

**Lainnya**:

- `utang`: daftar utang, sisanya, jatuh tempo, dan bunga terbayar.
- Setiap bayar mencatat catatan uang (K-n) di dompet dan catatan utang
  (U-n). Salah catat: `batal utang U-n` (catatan uangnya ikut batal); `batal
  uang K-n` untuk pembayaran utang ditolak dan diarahkan ke `batal utang`.
  `batal utang <nama>`: hapus utang yang belum punya catatan.
- ⚖️ Neraca: bagian UTANG berisi sisa tiap utang; Modal = harta − utang.
- Arus kas menampilkan "Keluar untuk pokok pinjaman" terpisah; laba rugi
  hanya menghitung bunganya sebagai biaya.
- Migrasi 0037 (tabel `debts`, `debt_entries`, dua kategori baru), izin
  `scripts/admin/debts_runtime_role.sql`. Kode: `core/app/debts.py`.

Uji setelah dipasang (U1–U5):

- U1: `utang` → "Belum ada utang yang dicatat".
- U2: `catat pinjaman ...` dengan angka pinjaman Owner → sisa pokok,
  angsuran, dan perkiraan pokok/bunga tampil.
- U3: `catat utang <supplier> <jumlah> jatuh tempo <tanggal>` → tercatat.
- U4: 🏦 Utang di web menampilkan keduanya; ⚖️ Neraca bagian UTANG terisi.
- U5: Admin membuka `utang` → "hanya Owner".

Di web, ➕ Tambah di 🏦 Utang membuka tiga isian berkolom (pinjaman bank,
utang supplier, bayar), yang dikirim sebagai kalimat di atas (K6b, `web.md`).

Dipasang 2026-12-20 (PR #520): UT1 BACKUP OK dan titik kembali, UT2 migrasi
0037 dan izin, UT3 `active`. U1 lulus dan menu 🏦 Utang tampil. U2–U4 lulus
2026-12-20 lewat isian web (dicoba Owner dengan angka asli; angkanya tidak
dikirim ke chat). U5 menunggu akun Admin (WD8); sudah dicakup tes otomatis.

## K5: penasihat keuangan (Owner 2026-12-20)

Owner 2026-12-20: "Untuk k5 yang di atas setuju, sekalian buat juga
melaporkan saran setiap bulan, ingat hanya saran". Dibuat dalam dua bagian:
K5a (bertanya lewat 💬 Ketik) dan K5b (saran bulanan).

**K5a: bertanya lewat 💬 Ketik** (tanpa migrasi):

- Bila Owner meminta saran tentang uang usaha (kata seperti laba, rugi,
  biaya, saldo, kas, angsuran, cicilan, bunga, pinjaman, utang, modal, arus
  kas, hemat), Penasihat menyiapkan **angka keuangan** yang dihitung kode
  (`core/app/finance_advice.py`):
  - laba rugi 3 bulan (bulan ini dan 2 bulan sebelumnya), dengan rumus yang
    sama dengan `laba rugi` (fungsi `profit_numbers` dipakai keduanya);
  - 5 biaya usaha terbesar bulan ini dibanding bulan sebelumnya;
  - saldo semua dompet usaha, rata-rata uang keluar per bulan, dan saldo
    setara berapa bulan pengeluaran;
  - utang: sisa tiap utang, angsuran berikutnya, sisa kali, bunga yang sudah
    dibayar, dan angsuran per bulan dibanding rata-rata penjualan masuk;
  - piutang dan yang lewat jatuh tempo;
  - uang keluar yang belum dikategorikan (tanda angka biaya bisa kurang).
- Bila pertanyaannya juga tentang pelanggan, produk atau stok, angka
  Penasihat usaha (R1e-2) ikut disertakan.
- Angka ini hanya dibaca **AI lokal di server**; Claude tidak menerima
  apa pun. Jawaban diawali "💡 Penasihat keuangan (hanya saran, …)", lalu
  **📊 Angka dari catatan** langsung dari kode.
- Hanya Owner. Admin yang bertanya hal yang sama mendapat Penasihat usaha
  biasa, tanpa saldo, laba, dan utang.
- Tidak mengubah data dan tidak menyimpan apa pun.

**K5b: saran bulanan** (migrasi 0038):

- Sejak L1-e (2026-12-22) saran bulanan juga membaca pola dari 🔎 Analisa usaha (PO, bahan, perkiraan, harga; `analisa_usaha.md`), tetap hanya oleh AI lokal.
- Mulai tanggal 1 pukul 08.30 WIB, bot membuat **📈 Saran bulanan** untuk
  bulan yang baru selesai, sekali saja (`core/app/monthly_advice.py`):
  - angka dari `finance_advice.facts` untuk bulan itu (sama dengan K5a);
  - AI lokal di server menulis 3–5 saran singkat untuk bulan depan;
  - di atasnya tertulis "Hanya saran … keputusan tetap di tangan Owner";
  - di bawahnya 📊 Angka dari catatan, langsung dari kode.
- Disimpan di tabel `advice_reports` (satu per bulan, tidak pernah diubah;
  hanya waktu kirimnya diisi), lalu dikirim ke Owner di Telegram (juga saat
  Telegram hanya laporan). Bila AI lokal gagal, dicoba lagi tiap 30 menit;
  setelah 3 kali, laporan berisi angka saja.
- Perintah, hanya Owner: `saran bulanan` (laporan terbaru dan bulan lain
  yang tersimpan) dan `buat saran bulanan` (buat sekarang untuk bulan lalu
  bila belum ada; ditampilkan langsung, tidak dikirim lagi ke Telegram).
- Web: 💰 Keuangan → **📈 Saran bulanan** (khusus Owner): 📋 Lihat dan
  ➕ Tambah (= buat saran bulanan). Tidak ada Ubah atau Hapus.
- Migrasi 0038, izin `scripts/admin/advice_reports_runtime_role.sql`.
  Turun: `0038_advice_reports.down.sql` (hanya dengan persetujuan Owner).
- Setelah dipasang (pertengahan bulan), laporan bulan lalu langsung dibuat
  dan dikirim pada putaran pertama, sekitar 2 menit setelah bot menyala.

Uji setelah dipasang (SB1–SB4):

- SB1: cadangan (BACKUP OK) dan titik kembali.
- SB2: kode baru, migrasi 0038 dan izinnya → `KODE OK`, `CREATE TABLE`,
  `REVOKE`, `GRANT` dua kali.
- SB3: restart → `active`; log berisi "Monthly advice: enabled".
- SB4: dalam beberapa menit, Saran bulanan bulan lalu masuk ke Telegram
  Owner, dan tampil di web 📈 Saran bulanan. Isinya tidak dikirim ke chat
  ini; cukup jawab ya atau tidak.

Dipasang 2026-12-20 (PR #528, #529): SB1 BACKUP OK dan titik kembali, SB2
migrasi 0038 dan izin, SB3 `active` dan "Monthly advice: enabled". SB4: dalam
10 menit pertama belum ada laporan otomatis ("Belum ada saran bulanan"); lewat
➕ Tambah (`buat saran bulanan`) saran November tampil bernomor dengan angka,
jadi AI lokal berjalan. Pengiriman otomatis ke Telegram dicek lagi pada
1 Januari 2027.

## Tempat kerja kode keuangan (Owner 2026-12-15)

Diganti 2026-12-17: Owner, "Kita kerjakan disini semua saja". Semua kode,
termasuk keuangan, kembali dikerjakan di sesi Claude Code. Syarat di bawah
tetap berlaku.

Owner setuju kode keuangan (bukti transfer masuk atau keluar, dan mutasi bank)
dikerjakan di proyek **AIOS – Keuangan** di Duet, bukan lagi di sesi Claude
Code. Syaratnya:

- Tidak ada data asli (nominal, nama orang, nomor rekening, alamat) yang
  masuk ke Duet, baik di chat, kode, maupun tes. Tes memakai data uji.
- Pembacaan foto bukti transfer dan PDF mutasi tetap hanya dengan AI lokal di
  server. Claude tidak boleh membaca isi foto atau PDF keuangan.
- Perubahan kode lewat branch, commit, push, dan PR. PR tidak digabung oleh
  proyek; Owner yang menggabungkan.

### Kategori biasa (Ingatan M3c, Owner 2026-12-20)

`belum dikategorikan` (Owner) memberi saran untuk tiap catatan impor yang
masih lain-lain: `↳ biasanya listrik: ubah kategori K-12 listrik`.

- Sarannya dari catatan usaha yang sudah berkategori dengan keterangan yang
  sama (kata bank seperti TRSF, E-BANKING, DB, dan semua angka tidak
  dihitung) dan arah yang sama (masuk atau keluar).
- Hanya bila kategori itu dipakai paling sedikit 2 kali dan lebih sering dari
  kategori lain.
- Tidak ada yang diubah atau disimpan sendiri: Owner tetap mengetik
  `ubah kategori`. Semua dihitung di server; tidak ke AI. Tanpa migrasi.
