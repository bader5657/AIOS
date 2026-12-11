# Keuangan

Staf ahli Keuangan AIOS: mencatat uang usaha dan pribadi, menyusun laporan,
dan (nanti) menjadi penasihat yang bisa diajak diskusi lewat Telegram.
Semua data keuangan **tersimpan dan dihitung di server sendiri**.

## Keputusan Owner (2026-12-11)

- Tahapan K1–K4 disetujui. K5 (penasihat) diputuskan kemudian.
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
| `keuangan` | Owner, Admin | cara pakai |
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
berlebih.

Belum termasuk K1-a (tahap berikutnya): impor PDF e-Statement BCA (K1-b),
laporan (K2), dashboard (K3), anggaran dan tujuan pribadi (K4), dan
penasihat (K5). Otak belum mengenal perintah keuangan, jadi ketik
perintahnya langsung.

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

## K1-b: impor rekening koran BCA (migrasi 0029)

Owner 2026-12-11: semua mutasi dicatat apa adanya (rekening campuran; pemisahan usaha dan pribadi nanti).

Cara pakai (Owner saja):
1. Kirim PDF e-Statement BCA ke bot, dengan keterangan (caption): `impor bca <nama dompet> <tahun>`, mis. `impor bca Rekening BCA 2026`.
2. Bot membaca PDF di server. PDF berupa teks dibaca langsung; PDF hasil scan dibaca dengan Tesseract. Tidak ada yang dikirim ke layanan luar.
3. Bot memeriksa, lalu menampilkan pratinjau I-<n>: periode, jumlah mutasi, saldo awal, masuk, keluar, saldo akhir.
4. Ketik `simpan impor I-<n>` untuk menyimpan, atau `batal impor I-<n>` untuk membatalkan. Pratinjau yang sudah disimpan atau dibatalkan tidak bisa dipakai lagi.

Pengecekan sebelum simpan (tidak ada yang disimpan jika gagal):
- saldo awal + masuk - keluar = saldo akhir;
- setiap saldo yang dicetak di baris cocok dengan saldo berjalan;
- tanggal, jumlah, dan masuk atau keluar (penanda DB) terbaca untuk setiap mutasi.
Jika gagal, bot menunjukkan baris pertama yang tidak cocok. Baris itu harus diperiksa di PDF, lalu PDF dikirim ulang.

Aturan data:
- Nomor rekening, nomor pelanggan, dan nomor referensi (6 digit atau lebih) disamarkan sebelum disimpan atau ditampilkan.
- Setiap mutasi masuk sebagai catatan dompet dengan sumber `import` dan kategori `lain-lain` (usaha). Kategori bisa dirapikan kemudian.
- Satu periode hanya bisa diimpor sekali per dompet; impor yang sama tidak dicatat dua kali.
- Jika saldo awal dompet berbeda dari saldo awal rekening, bot memberi peringatan. Dompet sebaiknya dibuat dengan saldo awal rekening.

Belum termasuk (perlu dicek dengan PDF asli): rekening lintas tahun, PDF yang lebih dari 60 halaman, dan PDF dengan kata sandi (ditolak).

Pemasangan di server (Owner):
- Tesseract dan pustaka Python: lihat `docs/operations/isi_server.md`.
- Migrasi 0029 dan grant peran bot (`scripts/admin/finance_import_runtime_role.sql`), setelah migrasi 0028.
