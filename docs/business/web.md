# Web AIOS (rencana W1 dan W2)

Owner 2026-12-18: "Sudah sekarang buat lewat web saja", dibuka di browser
biasa (laptop dan HP). Menggantikan rencana Mini App di dalam Telegram
(`mini_app.md`); isi menu dan aturan Tambah/Ubah/Hapus tetap sama.

## W1a: halaman percakapan (tahap ini)

- Alamat: `https://aios.<domain Owner>` (subdomain di Hostinger, mengarah ke
  server `aios-prod-01`). HTTPS diurus Traefik yang sudah ada untuk n8n.
- Masuk tanpa kata sandi baru: ketik `web` di chat pribadi dengan bot. Bot
  mengirim tautan sekali pakai, berlaku 10 menit, tanpa pratinjau. Buka di
  browser, tekan Masuk. Sesi berlaku 12 jam; tombol Keluar mengakhiri.
- Hanya Owner dan Admin. Setiap permintaan memeriksa peran lagi, jadi Admin
  yang dikeluarkan langsung tidak bisa memakai web.
- Isinya sama dengan chat: 📋 Menu, semua tombol Lihat/Tambah/Ubah/Hapus,
  dan semua perintah ketik (form produksi, pesanan, dan lain-lain). Web
  memakai kode, pemeriksaan, dan database yang sama dengan bot, di proses
  yang sama (`core/adapters/web/`). Pemberitahuan ke orang lain (mis. Owner
  diberi tahu perubahan Admin) tetap lewat Telegram.
- Berkas (Excel, nota PDF) muncul sebagai tautan Unduh.
- Foto dan PDF bisa dikirim dari web sejak W1b (lihat di bawah).
- Keamanan: tidak ada JavaScript dan tidak ada yang dimuat dari situs lain;
  cookie sesi HttpOnly dan Secure; setiap tombol membawa token halaman;
  tautan masuk dan sesi hanya di memori (restart = masuk lagi).
- Web hanya mendengar di alamat jaringan dalam server (`AIOS_WEB_BIND`);
  wadah kecil `deploy/web/docker-compose.yml` meneruskan dari Traefik.

## W1b: aplikasi web penuh

Owner 2026-12-18: "Aplikasi web penuh" (bukan percakapan seperti chat).

- Menu samping dengan 6 bagian dan semua menu dari 📋 Menu bot; di HP
  menjadi menu ☰ di atas. Halaman 🏠 Ringkasan berisi kartu angka (produk,
  bahan, pesanan berjalan, piutang, pelanggan, supplier).
- Setiap menu punya halaman sendiri dengan 📋 Lihat, ➕ Tambah, ✏️ Ubah,
  🗑️ Hapus (sama dengan M1b). Hasilnya muncul di halaman itu; pesan bot yang
  berupa form punya tombol "✏️ Isi ke kotak di bawah" agar tidak perlu salin.
- Tabel dengan kotak cari: Stok bahan, Stok barang jadi, Produk, Pesanan
  berjalan (total, dibayar, sisa, dikirim, jatuh tempo), Pelanggan, Supplier.
  Menu lain menampilkan jawaban Lihat yang sama dengan chat (HPP, laba, dan
  keuangan tetap mengikuti aturan Owner/Admin di bot).
- 🏭 Produksi dan 🛍️ Beli jadi → ➕ Tambah: tabel isian (produk, jumlah,
  satuan, isi per ikat, harga untuk beli jadi), lalu 💾 Simpan. Isinya
  dikirim sebagai form chat yang sama, jadi aturan dan pesannya sama.
- Owner 2026-12-20 ("Inner EF Pelangi" tidak ketemu di form, "kan aneh"):
  form 🏭 Produksi dan 🛍️ Beli jadi memuat **semua produk**. Produk yang
  biasa untuk form itu di atas; sisanya di bawah judul **Produk lain**.
  Produk dianggap beli jadi bila punya harga beli dan belum punya resep.
- Owner 2026-12-20 (isian ✏️ Update stok membingungkan: ada tabel kosong
  "Bahan / Takaran"): di isian dari bot, "Barang jadi:" dan "Bahan:" pada
  Update stok menjadi judul kelompok di atas kotak-kotak jumlahnya, bukan
  tabel. Tabel Bahan hanya ada di form Produk, dengan judul kolom yang
  menjelaskan: "Bahan (nama di stok)" dan "Takaran per pcs: out N untuk
  lembaran, atau mis. 0,2 kg".
- Owner 2026-12-20 ("belum jelas apa yang dimasukkan", S2): isian ✏️ Ubah
  produk menjelaskan setiap kotak. Di bawah Nama, Ukuran, Harga jual,
  Sambungan, Beli jadi dan Isi ikat ada keterangan singkat (Beli jadi:
  kosongkan bila selalu dibuat sendiri). Di atas tabel Bahan dan Kerja ada
  penjelasan; kotak kosong berisi contoh. Kolom pertama Bahan memberi pilihan
  nama bahan dari stok, kolom pertama Kerja pilihan pekerjaan harian dari
  daftar biaya. Bila daftar gagal dibaca, isian tetap bisa dipakai tanpa
  pilihan. Produk tanpa bahan (beli jadi) tetap punya tabel Bahan untuk diisi.
- 💬 Ketik perintah: kotak ketik bebas, seperti chat.
- 📎 Kirim foto / PDF di setiap halaman (Owner 2026-12-18: "mengirim pesan
  membaca gambar dan mengirim pdf dan membaca pdf"): foto JPG/PNG atau PDF,
  paling besar 20 MB, dengan keterangan seperti di Telegram (catat barang
  masuk, catat po, baca nota, bukti transfer, impor bca, baca produk; terisi
  sendiri sesuai halaman). Dibaca oleh pembaca yang sama di server sendiri;
  e-Statement dan bukti transfer tetap hanya dibaca AI lokal. Jenis berkas
  diperiksa dari isinya, bukan dari namanya.
  Sejak 2026-12-21 (DK1) tombolnya **📎 Kirim berkas** dan juga menerima Word
  `.docx`, Excel `.xlsx`, `.csv`, dan teks; pilihannya **📚 Simpan ke
  Pengetahuan** (`baca_dokumen.md`).
  Sejak DK3 (2026-12-21) Excel/CSV juga bisa menjadi **🏷️ Daftar produk**,
  **📝 PO**, atau **🏦 Mutasi bank**: dibaca kode, pratinjau, lalu ✅ Simpan.
  Sejak I3 (2026-12-22) di bawah setiap kotak ketik ada
  **🎤 Rekam suara**: ucapkan satu perintah, AIOS menulis `🎤 Terdengar: «…»`
  lalu menjawab seperti perintah itu diketik. Berkas suara lewat 📎 juga
  diterima. Didengar di server sendiri (`perintah_suara.md`).
  I3-b (2026-12-23): di isian berkolom ada **🎤** kecil di samping setiap kolom
  tulisan (catatan, keterangan, nama, tulisan tambahan, gaya bahasa); tekan,
  bicara, tekan ⏹️, kata yang terdengar masuk ke kolom itu saja. Tidak ada yang
  terkirim atau tersimpan sampai tombol isian (💾) ditekan. Kolom angka tanpa 🎤.
- Tidak ada migrasi dan tidak ada setelan baru; cukup ambil kode dan restart.

Tahap berikutnya: isian berkolom untuk pesanan, pembayaran, produk, dan
keuangan, menggantikan form ketik.

### Pemasangan W1b (Owner)

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| WC1 | Ambil kode terbaru dan restart | `KODE OK`, `active` |
| WC2 | Buka alamat web (masuk lagi lewat `web` bila diminta) | menu samping dan 🏠 Ringkasan |

## W2: semua di web, Telegram hanya laporan

Owner 2026-12-18: "buat tanpa telegram sama sekali, buat web se profesional
mungkin sekarang, kontrol penuh di website, telegram hanya menerima laporan
saja, jadi semua running di web".

- Masuk dengan **nama pengguna dan kata sandi** (migrasi 0036). Kata sandi
  disimpan hanya sebagai hash scrypt; 5 kali salah, akun dikunci 15 menit.
  Sesi disimpan di database (hash), jadi restart tidak membuat keluar.
- 🔑 **Akun saya**: setiap orang memilih nama pengguna dan kata sandinya
  sendiri. Wajib diisi saat pertama masuk.
- 👥 **Pengguna web** (khusus Owner): memberi Admin dan Karyawan kata sandi
  sementara (tampil sekali). Kata sandi lama dan semua sesinya langsung tidak
  berlaku.
- Karyawan hanya melihat halaman Stok; Ringkasan angka dan Pengguna web tidak
  tampil. Setiap tombol tetap diperiksa lagi oleh aturan yang sama.
- Nama dan peran tampil di menu samping.
- **Telegram hanya laporan** (`AIOS_TELEGRAM_REPORTS_ONLY=1`): rekap pagi,
  pemberitahuan, dan peringatan tetap dikirim bot. Pesan dan tombol di chat
  pribadi dijawab dengan alamat web; di grup tidak dijawab. `web` tetap
  dijawab dengan tautan masuk sekali pakai (jalan masuk pertama Owner dan
  jalan kembali bila lupa kata sandi). Menu bot hanya berisi `web`.
- Dimatikan: hapus baris `AIOS_TELEGRAM_REPORTS_ONLY=1` lalu restart; Telegram
  kembali seperti biasa.

Perbaikan 2026-12-18: menyimpan Akun saya (dan masuk dengan kata sandi) membuka
transaksi database kedua di dalam yang pertama; karena setiap transaksi memegang
kunci yang sama, keduanya saling menunggu selamanya, dan bot ikut tertahan (tidak
membalas di Telegram). Sekarang semuanya dibaca dalam satu transaksi, dan tesnya
menolak transaksi di dalam transaksi.

### Pemasangan W2 (Owner)

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| WD1 | Cadangan database | `BACKUP OK` |
| WD2 | Ambil kode terbaru | `KODE OK` |
| WD3 | Migrasi 0036 (akun web) | `CREATE TABLE`, tanpa `ERROR` |
| WD4 | Izin akun web untuk bot | dua baris `GRANT` |
| WD5 | Cadangan `runtime.env`, lalu tambah `AIOS_TELEGRAM_REPORTS_ONLY=1` | satu baris tampil |
| WD6 | Restart, lalu lihat log | `active` dan `Telegram: REPORTS ONLY` |
| WD7 | Akun Owner: langsung di server (di bawah), atau `web` di bot lalu 🔑 Akun saya | `INSERT 0 1`, lalu bisa masuk web |
| WD8 | Owner: 👥 Pengguna web, beri kata sandi sementara Admin/Karyawan | kata sandi tampil sekali |

Dipasang 2026-12-18: WD1–WD6, perbaikan bot tertahan (PR #483, kode baru
lalu restart), WD7 lewat server; Owner sudah bisa masuk web dan bot membalas
dengan alamat web. WD8 ditunda Owner 2026-12-20 ("tunda WD8 dulu"): belum ada
Admin atau Karyawan; dibuat saat orangnya ada.

Akun Owner langsung di server, juga bila lupa kata sandi (kata sandi diketik
di layar server, tidak tampil, hanya hash yang disimpan):

```bash
python3 /opt/aios-src/scripts/admin/web_owner_account.py | docker exec -i aios-postgres psql -U aios -d aios -v ON_ERROR_STOP=1 --single-transaction
```

## W3: isian berkolom

Pengganti form ketik di web untuk ➕ Tambah:

- 🧾 **Pesanan**: jenis (pesanan tempo atau jual langsung), pelanggan (pilih
  dari daftar atau ketik), tanggal, tempo atau cara bayar, catatan, lalu tabel
  produk: jumlah dan harga (kosong = harga jual).
- 💵 **Pembayaran**: pilih pesanan yang belum lunas (dengan sisanya), jumlah,
  tunai/transfer, tanggal.
- 🧾 **Catatan uang**: uang keluar, uang masuk, atau pindah dompet, dengan
  dompet dipilih dari daftar.

- 👥 **Pelanggan**: nama, alamat, kota, no. telp, keterangan (W3b).
- 🏷️ **Produk**: nama, ukuran, harga jual, sambungan, harga beli (beli jadi),
  isi ikat, dan tabel bahan (pilih bahan, takaran `out 4` atau per pcs) (W3b).

Isian dikirim sebagai form chat yang sama, jadi bot menampilkan ringkasan,
peringatan, dan tombol simpan seperti biasa di bagian Hasil. Tanpa migrasi.

Pemasangan: ambil kode terbaru lalu restart (`KODE OK`, `active`), lalu buka
🧾 Pesanan dan nota → ➕ Tambah. W3 (pesanan, pembayaran, catatan uang)
dan W3b (pelanggan, produk) dipasang 2026-12-18, isian tampil.

## W4: tambah orang dari web, tanpa Telegram

Di 👥 **Pengguna web** (khusus Owner):

- **➕ Tambah orang**: nama, peran (Admin atau Karyawan), nama pengguna. Setelah
  Simpan, kata sandi sementara tampil sekali; orangnya memilih kata sandi
  sendiri saat pertama masuk. Tidak perlu Telegram.
- **Cabut akses** (centang "yakin" dulu): orang itu langsung keluar dari web.
  Riwayat tetap disimpan seperti Cabut di chat.
- Orang yang ditambah di web punya nomor orang di rentang yang tidak dipakai
  Telegram (mulai 9.000.000.000.000.000). Bot tidak pernah mengirim apa pun ke
  Telegram untuk mereka; pertanyaan supplier untuk Admin tetap ke Owner dan
  Admin yang memakai Telegram.

Tanpa migrasi. Pemasangan: ambil kode terbaru lalu restart (`KODE OK`,
`active`). Dipasang 2026-12-18, Tambah orang tampil.

## W5: Ringkasan yang lebih lengkap

🏠 Ringkasan sekarang menampilkan:

- Kartu **Penjualan bulan ini** (total pesanan bulan berjalan) dan **Lewat jatuh
  tempo** (sisa tagihan yang sudah lewat tempo), selain produk, bahan, pesanan
  berjalan, piutang, pelanggan, supplier.
- Tabel **⏰ Tagihan lewat jatuh tempo** (10 terlama: nomor, pelanggan, sisa,
  berapa hari lewat).
- Tabel **🚨 Stok bahan menipis** (bahan yang stoknya sudah di bawah atau sama
  dengan batas).

Karyawan hanya melihat stok bahan menipis, tanpa angka uang. Tanpa migrasi.
Pemasangan: ambil kode terbaru lalu restart. Dipasang 2026-12-18, kartu tampil.

## W6: Ubah berkolom

Owner 2026-12-18: "Ubah dan Hapus berkolom di web".

- Setiap form yang dikirim bot untuk diisi atau diubah (✏️ Ubah pesanan,
  produk, pelanggan, ubah tanggal, form produksi/beli jadi, dan lainnya) punya
  tombol **✏️ Isi / ubah di isian**. Tombol ini membuka isian berkolom yang sudah
  terisi data lama: kotak untuk setiap baris `Nama: isi`, dan tabel untuk daftar
  seperti Barang, Bahan, Kerja (dengan 3 baris kosong untuk tambahan).
- Kirim menyusun form yang sama persis lalu mengirimnya ke bot, jadi aturan,
  peringatan, dan tombol simpan tetap dari bot. Baris yang jumlahnya
  dikosongkan tidak dikirim.
- Judul kotak diambil dari pesan bot, bukan dari browser.
- 🗑️ Hapus tetap seperti sekarang: pilih dari daftar tombol, lalu konfirmasi.

Tanpa migrasi. Pemasangan: ambil kode terbaru lalu restart. Dipasang 2026-12-18
(WE1: KODE OK dan active).

## W7: Grafik

Owner 2026-12-18: "Laporan bergrafik di web".

Menu samping **📊 Grafik** (juga tautan di Ringkasan) berisi:

- **📈 Penjualan dan uang masuk per bulan**, 12 bulan terakhir. Penjualan
  adalah nilai pesanan menurut tanggal pesanan. Uang masuk adalah pembayaran
  pelanggan menurut tanggal bayar.
- **🏆 Produk terlaris**: pcs dipesan sejak awal bulan, 2 bulan lalu
  (10 teratas).
- **💳 Piutang per pelanggan**: merah untuk bagian yang lewat jatuh tempo, biru
  untuk yang belum (10 terbesar).
- **📦 Stok bahan dibanding batas**: garis tegak menandai batas minimum. Merah
  berarti di bawah batas, kuning kurang dari 1,5 kali batas, hijau aman
  (15 bahan paling sedikit).

Setiap grafik punya **Lihat angka** (tabel angkanya). Karyawan hanya melihat
grafik stok. Grafik digambar di server (SVG), tanpa skrip. Angka keuangan
pribadi, HPP dan laba tidak ada di sini.

Tanpa migrasi. Pemasangan: ambil kode terbaru lalu restart. Dipasang 2026-12-18
(WF1: KODE OK, active, grafik tampil).

## W8: Unduh Excel

Owner 2026-12-18: "Ekspor Excel dari web".

- Setiap tabel di web (Stok bahan, Stok barang jadi, Produk, Pesanan,
  Pelanggan, Supplier) punya tombol **📥 Unduh Excel** di samping Cari. Bila
  sedang mencari, yang diunduh hanya baris hasil carian.
- Angka, harga dan tanggal masuk sebagai angka dan tanggal asli di Excel, bukan
  teks seperti "Rp100.000", jadi bisa langsung dijumlah. Pesanan juga punya
  kolom Kota, Dipesan, Dikirim, dan Lewat jatuh tempo (hari).
- Halaman **📊 Grafik** punya **📥 Unduh Excel** berisi satu lembar per
  grafik: Penjualan per bulan, Produk terlaris, Piutang (semua pelanggan), dan
  Stok dan batas (semua bahan yang punya batas).
- Karyawan hanya bisa mengunduh tabel stok dan grafik stok.
- Ekspor lengkap pembelian (Rekap, PO, Barang masuk, dan lainnya) tetap lewat
  menu ⚙️ Lainnya → 📥 Ekspor Excel. Berkasnya muncul di halaman itu untuk
  diunduh.

Tanpa migrasi. Pemasangan: ambil kode terbaru lalu restart. Dipasang 2026-12-18
(WG1: KODE OK, active, Excel bisa diunduh).

## Muat ulang sendiri dan pengenal jenis foto (Q1d)

Owner 2026-12-18: "Lakukan semua bertahap". Kalau bot sedang membaca foto atau
PDF di latar belakang, halaman dimuat ulang sendiri tiap 5 detik sampai
hasilnya muncul (tanpa skrip, memakai `meta refresh`). Foto tanpa keterangan di
💬 Ketik perintah dibaca pengenal jenis foto bila sudah dinyalakan
(`pengenal_jenis_foto.md`, PK1–PK4).

Berkas tanpa keterangan yang tidak terbaca (misalnya PDF e-Statement) tidak
perlu dikirim ulang. Bot bertanya "Berkas ini apa?" dengan tombol, misalnya
🏦 Impor e-Statement BCA (Q1e).

## W9: Tampilan di HP

Owner 2026-12-18: "Lakukan semua bertahap" (tampilan web di HP dirapikan).

- **Menu bawah** di HP: 🏠 Ringkasan, 📊 Grafik, 💬 Ketik, ☰ Menu. Halaman
  **☰ Menu** (`/menu`) berisi semua halaman yang boleh dibuka orang itu,
  per bagian, ditambah Akun dan Keluar.
- Kartu Ringkasan dua kolom. Kotak Cari selebar layar, dengan tombol Cari dan
  Unduh Excel di bawahnya.
- Tabel lebar bisa digeser ke samping, dengan petunjuk "↔ Geser tabel". Kolom
  pertama tetap terlihat saat digeser.
- Isian satu kolom. Huruf isian 16 px supaya HP tidak memperbesar layar
  sendiri. Tombol lebih tinggi supaya mudah ditekan.
- Di komputer tampilannya tetap seperti sebelumnya.

Tanpa migrasi. Pemasangan: ambil kode terbaru lalu restart.

## Perbaikan uji M2/R1 (2026-12-19)

Dari uji Owner di halaman 💬 Ketik:

- **"Pesan lama tidak berlaku" saat `catat pelanggan`.** Bot menolak pesan yang
  nomornya lebih kecil dari pesan terakhir yang pernah dilihatnya. Pesan web
  dulu bernomor 1, 2, 3 per halaman, lebih kecil dari nomor pesan Telegram
  lama. Sekarang setiap pesan web memakai nomor yang selalu naik (dari jam
  server) dan selalu lebih besar dari nomor Telegram. Nomor tombol di halaman
  tidak berubah.
- **Tombol "✏️ Isi / ubah di isian" di pesan yang bukan form** (daftar
  Ingatan, 📝 Caranya). Sekarang tombol itu hanya muncul bila judul pesan
  berupa kata biasa (mis. `Pesanan:`, `Produk:`, `Masukkan data pelanggan:`)
  dan tidak ada baris bernomor. Judul berawalan emoji, `Cara`, `Periksa`,
  `Perintah`, atau `Saya ingat` bukan form.

## Pemasangan di server (Owner)

Dijalankan di `aios-prod-01` sebagai `aiosadmin`, satu langkah sekali.
Nilai `<domain>` dan alamat gateway diberikan di chat saat pemasangan.

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| WB1 | Backup | `BACKUP OK` |
| WB2 | Ambil kode terbaru (tanpa restart) | `KODE OK` |
| WB3 | Cek firewall | `Status: inactive`, atau aturan untuk pintu 8090 ditambahkan |
| WB4 | Tambah 3 baris ke `runtime.env` (backup dulu, `sudo tee -a`): `AIOS_WEB_ENABLED=1`, `AIOS_WEB_URL`, `AIOS_WEB_BIND` | tidak ada error |
| WB5 | Restart `aios`, lihat journal | `Web: enabled on ...` |
| WB6 | Buat `web.env` (alamat web dan tujuan terusan, bukan rahasia) | dua baris |
| WB7 | Jalankan wadah penerus | `Started` |
| WB8 | Cek alamat dari server | `HTTP/2 200` |
| WB9 | Telegram: ketik `web`, buka tautan di Chrome, tekan Masuk, lalu 📋 Menu | menu AIOS di browser |

Kembali ke semula: `docker compose -p aios-web ... down`, hapus tiga baris
`AIOS_WEB_*` dari `runtime.env`, restart `aios`. Bot Telegram tidak
terpengaruh.

## W10: 🕘 Riwayat

Owner 2026-12-19: "Lakukan semua bertahap" (usulan baru: riwayat perubahan di web).

- Menu samping **🕘 Riwayat** (juga di ☰ Menu, bagian Laporan) berisi catatan
  30 hari terakhir dalam satu tabel, yang terbaru di atas: 🚚 barang masuk,
  📝 PO, 🛒 pesanan, 💰 pembayaran, dan 💵 catatan uang.
- Kolom: Tanggal, Jenis, Keterangan, Nilai. Tanggal adalah tanggal di
  dokumennya (tanggal surat jalan, PO, pesanan, bayar, atau catatan uang).
- Ada **Cari** dan **📥 Unduh Excel** (yang dicari saja bila Cari diisi).
- Catatan yang dibatalkan tidak ditampilkan.
- Catatan uang hanya terlihat oleh Owner. Admin melihat yang lain. Karyawan
  tidak melihat halaman ini.
- Pengingat tagihan tidak dibuat baru: rekap pagi pukul 08.00 di Telegram
  sudah memuat 💳 Tagihan jatuh tempo.

Tanpa migrasi. Pemasangan: ambil kode terbaru lalu restart. Dipasang
2026-12-19 (RW2): riwayat tampil.

## R1e-1: "biasanya" (Ingatan M3)

- Ringkasan, tabel 🚨 Stok bahan menipis: kolom **Biasanya dari** (supplier
  yang paling sering mengirim bahan itu).
- ➕ Tambah pembayaran: pilihan pesanan menyebut **biasanya tunai/transfer**
  untuk pelanggan itu.
- Dihitung dari catatan, tidak disimpan (`memori_pilihan.md`, "M3"). Tanpa
  migrasi. Pemasangan: ambil kode terbaru lalu restart.

## R1e-3: 📋 Kerja hari ini (Pengarah)

Ringkasan dibuka dengan daftar kerja hari ini: tagihan lewat jatuh tempo,
pesanan yang belum dikirim semua, bahan yang perlu dibeli, dan (Owner)
catatan uang impor yang belum berkategori. Rincian di `orkestrator.md`,
"R1e-3". Tanpa migrasi. Pemasangan: ambil kode terbaru lalu restart.

## M4: 🧭 Arahan Owner

Owner 2026-12-20: "Setuju m2-m4. Lalu semua kerjakan bertahap".

- Menu samping **🧭 Arahan Owner** (bagian Akun, juga di ☰ Menu), khusus
  Owner. Admin dan Karyawan tidak melihatnya.
- Isinya tabel aturan Owner (A1 sampai A8) yang dibaca agent setiap kali AI
  menjawab: Penasihat usaha dan jawaban "bagaimana cara". Hanya dilihat;
  perubahan lewat PR seperti biasa (`arahan_owner.md`).
- Tanpa migrasi. Pemasangan: ambil kode terbaru lalu restart.
  Dipasang 2026-12-20 (AR1).
- CR5 (dibuat 2026-12-23): bagian **🗣️ Gaya bahasa usaha** di halaman yang
  sama, satu-satunya yang bisa diisi Owner di sini: sapaan, slogan, ciri
  tulisan, tagar tetap, kata yang tidak dipakai. Dipakai 📣 Konten dan
  🎨 Kampanye. Rincian: `creative_agent.md`, "CR5".

## K2: ⚖️ Neraca

- Menu samping **⚖️ Neraca** (juga ☰ Menu, bagian Laporan), khusus Owner:
  harta, utang, dan modal hari ini (perkiraan dari catatan), dengan
  📥 Unduh Excel. Admin dan Karyawan tidak melihatnya (404). Rincian di
  `keuangan.md`, "K2: neraca". Tanpa migrasi. Dipasang 2026-12-20 (NR1).
- K3: 🏠 Ringkasan (khusus Owner) menampilkan kartu **Saldo dompet** dan
  **Modal (neraca)** (`keuangan.md`, "K3: dashboard").

## 🗺️ Peta AIOS (Chief of Staff CS1, 2026-12-20)

- Menu Akun → **🗺️ Peta AIOS** (hanya Owner): persen selesai, garis kemajuan,
  lalu daftar bagian per status (sedang dikerjakan, berikutnya, menunggu
  Owner, ditunda sampai 90%, belum, selesai). Isinya dibaca dari
  `peta_aios.md`.
- 🏠 Ringkasan (Owner): satu baris "AIOS xx% selesai (target 90%)", bisa
  diklik ke Peta AIOS.

## 🗂️ Katalog (AS5, 2026-12-22)

- Menu samping dan ☰ Menu → **🗂️ Katalog** (Owner dan Admin), dua tab:
  - **🌐 Website**: kartu per produk (foto, nama, ukuran P x L x T, harga),
    📥 Unduh gambar per kartu, dan 📥 Unduh PDF semua kartu.
  - **📱 Media sosial**: tombol per produk mengisi `katalog <produk>` ke
    💬 Ketik; AI mengusulkan keterangan, ✅ membuat gambar persegi dan tegak
    (tanpa nama dan harga), tersimpan di 🖼️ Gambar.
- Semua produk jadi masuk otomatis (sheet tidak, untuk sementara); 📷 Foto
  umum katalog dipakai untuk produk tanpa foto sendiri; gambar langsung gaya
  biru dengan garis ukuran.
- Butuh migrasi 0044. Rincian: `aset_digital.md`.

## 🛠️ Teknis (CTO CT1, 2026-12-21)

- Menu Akun → **🛠️ Teknis** (hanya Owner, hanya untuk dilihat): lampu
  🟢🟡🔴 per bagian (pemeriksaan otomatis, bot, database, AI baca foto, hapus
  latar, backup malam, uji pemulihan, disk, memori, server, versi kode,
  migrasi, hak akses, kesalahan bot 24 jam, fitur) dan daftar **Saran**.
- Isinya dibaca dari ringkasan yang ditulis pemeriksaan otomatis setiap 10
  menit (`docs/operations/monitoring.md`); tidak ada tombol yang mengubah
  server.
- 🏠 Ringkasan (Owner): baris "⚠️ Teknis: n hal perlu dicek" hanya muncul bila
  ada lampu merah.

## 📚 Pengetahuan (DK2, 2026-12-21)

- Bagian Lainnya → **📚 Pengetahuan** (hanya Owner): daftar dokumen yang
  disimpan (No P-n, Judul, Jenis, Bagian, Disimpan).
- Kirim berkas lewat 📎 di halaman ini langsung tersimpan sebagai pengetahuan.
- 💬 Ketik `tanya: <pertanyaan>`: AI lokal menjawab dari pengetahuan, dengan
  sumber. `sembunyikan pengetahuan P-n` menyembunyikan, tidak menghapus.
- Butuh migrasi 0042 dan hak `knowledge_runtime_role.sql`.
- 📝 Ringkasan (DK4, migrasi 0043): berkas Word/PDF/teks yang disimpan diringkas AI lokal di latar belakang
  (halaman menunggu sendiri, tidak perlu kirim ulang); `ringkas P-n` menjawab seketika sesudahnya.
- 🔗 Link web atau YouTube (I5, `baca_link.md`): ketik `baca <link>` di 💬 Ketik; ringkasan tampil dengan
  tombol ✅ Simpan ke Pengetahuan dan 🗑️ Buang. Link pribadi ditolak.

## Isian 👛 Dompet (2026-12-20)

- Mengikuti permintaan Owner untuk Utang ("lebih enak dibuat tabel jadi
  tinggal mengisi"): ➕ Tambah di 👛 Dompet membuka isian: nama, jenis
  (usaha atau campuran), saldo awal (boleh kosong = 0), dan tanggal saldo
  awal (kalender). Dikirim sebagai `buat dompet …` yang sama. Hanya Owner;
  Admin melihat "Hanya Owner yang membuat dompet." Tanpa migrasi.

## 🔎 Analisa usaha (L1, 2026-12-22)

- Owner: menu samping dan ☰ Menu → **🔎 Analisa usaha** (`/analisa`) dan 📥 Unduh Excel. Pola PO, pelanggan,
  perkiraan bulan depan, harga bahan dan uang usaha; dihitung kode, bagian tanpa data kosong (`analisa_usaha.md`).
  Admin dan Karyawan tidak melihatnya. Tombol Pola · Pelanggan dan pabrik · Perkiraan bulan depan · Harga dan uang di atas (satu bagian sekali klik; kode L1-a–d tidak ditampilkan); kartu menyamping; tabel per bulan mendatar; bagian kosong
  dikumpulkan di ⏳ Belum terisi. Di Perkiraan bulan depan: 📝 Draf PO per pabrik dan tombol ✏️ yang hanya mengisi
  form PO di 💬 Ketik (L1-f; tersimpan bila Owner menekan Simpan).

## 🎬 Video lewat 📎 (I6, 2026-12-22)

- Owner: 📎 kirim berkas video (sampai 150 MB, 30 menit): ringkasan pengetahuannya muncul nanti dengan ✅ / 🗑️;
  halaman dimuat ulang sendiri sampai 45 menit (`baca_video.md`).

## 📜 Aturan AIOS (O10, 2026-12-22)

- Owner: menu Akun → 📜 Aturan AIOS (`/aturan`): tiga tingkat aturan usulan AI dan hitungan hari ini; hanya
  dibaca (`aturan_aios.md`).

## 💬 Advisor lewat 💬 Ketik (O12, 2026-12-22)

- Owner: kalimat umum (produktivitas, diskusi, topik lain) dijawab "💬 Advisor"; keputusan yang ditimbang
  dijawab berurutan; bila cocok dengan 📚 Pengetahuan, sumbernya disebut di bawah jawaban (`advisor.md`).

## K5a: Penasihat keuangan lewat 💬 Ketik

- Owner bertanya tentang uang usaha di 💬 Ketik (mis. "aman tidak bayar
  angsuran bulan depan?"): jawaban "💡 Penasihat keuangan (hanya saran …)"
  dengan 📊 Angka dari catatan. Tidak ada halaman atau tombol baru. Rincian
  di `keuangan.md`, "K5".

## K5b: 📈 Saran bulanan

- 💰 Keuangan → **📈 Saran bulanan** (khusus Owner; Admin dan Karyawan 404):
  📋 Lihat menampilkan saran bulan terakhir dan bulan lain yang tersimpan;
  ➕ Tambah membuat saran bulan lalu sekarang bila belum ada. Dibuat otomatis
  tiap tanggal 1 pukul 08.30 dan dikirim ke Telegram Owner. Hanya saran;
  tidak ada data yang diubah. Rincian di `keuangan.md`, "K5". Migrasi 0038.

## K6: 🏦 Utang

- 💰 Keuangan → **🏦 Utang** (khusus Owner; Admin dan Karyawan 404): tabel
  utang supplier dan pinjaman bank (sisa, angsuran, sisa kali, jatuh tempo,
  sudah dibayar, bunga perkiraan) dengan 📥 Unduh Excel; catat dan bayar
  lewat kotak ketik di halaman itu.
- 📋 Kerja hari ini (Owner) menampilkan "💳 Bayar angsuran ..." dan
  "💳 Bayar utang ..." paling atas, mulai 3 hari sebelum jatuh tempo.
- ⚖️ Neraca: bagian Utang berisi sisa setiap utang.
- Unggah PDF: pilihan "🏦 Impor e-Statement bank" (kata BCA diganti bank,
  Owner 2026-12-20). Rincian di `keuangan.md`, "K6". Migrasi 0037.
  Dipasang 2026-12-20 (UT1–UT3); menu 🏦 Utang tampil.
- K6b (Owner 2026-12-20: "lebih enak dibuat tabel jadi tinggal mengisi"):
  ➕ Tambah di 🏦 Utang membuka tiga isian berkolom, masing-masing dengan
  keterangan: 🏦 Catat pinjaman bank (nama, sisa pokok, angsuran, sisa kali,
  tanggal bayar), 🧾 Catat utang supplier (supplier dipilih dari daftar,
  jumlah, jatuh tempo dengan kalender), dan 💳 Bayar utang atau angsuran
  (pilih utang dan dompet; jumlah kosong = angsuran bulan ini). Isian
  dikirim sebagai kalimat chat yang sama, jadi aturannya sama. Tanpa migrasi.

## KT1: 📣 Konten

- 🏷️ Produk → **📣 Konten** (Owner dan Admin; Karyawan mendapat "Hanya Owner
  dan Admin yang membuat konten."): 📋 Lihat = draf terbaru; ➕ Tambah = isian
  produk, untuk (Instagram, Facebook, TikTok, YouTube), gaya, catatan. Dikirim
  sebagai `buat konten … untuk …` yang sama dengan ketik. AI (Claude terbaik,
  cadangan AI lokal) menulis teks pendek, teks panjang, tagar; TikTok dan
  YouTube juga judul dan naskah video. Tanpa harga; AIOS tidak memposting.
  Migrasi 0039. Rincian di `pembuat_konten.md`.
- KT3 (2026-12-21): 📋 Lihat di 📣 Konten berupa tabel 200 draf terbaru dengan
  kolom cari dan 📥 Unduh Excel; ketik `konten D-3` di kotak bawah untuk isi
  lengkap dan tombol ✅ Tandai sudah dipakai (KT4: juga 📤 Kirim ke Buffer bila
  kunci Buffer terpasang; `pembuat_konten.md`).
  2026-12-23: tabel itu juga punya kolom Gambar (ada G-n / belum) dan kolom
  Tombol di kanan Dipakai: 📄 Buka dan 📤 Kirim ke Buffer per baris.

## AS1–AS3: 🖼️ Gambar

- 🏷️ Produk → **🖼️ Gambar** (Owner dan Admin): ➕ Tambah = isian unggah foto,
  produk, gaya (label, bingkai, polos), satu baris tulisan. Dikirim sebagai foto
  dengan keterangan `gambar <produk> <gaya> tulisan: …`, sama dengan Telegram.
  Hasilnya dua gambar JPG (persegi 1080×1080 dan tegak 1080×1920) tampil di
  halaman sebagai pratinjau dengan tautan unduh. Tanpa harga dan tanpa nama
  produk; dibuat kode di server, foto tidak keluar server.
- AS4: isian punya pilihan **Latar belakang**: Putih (latar foto dihapus oleh AI
  kecil di server) atau Asli; dikirim sebagai `… latar putih …`.
- 📋 Lihat = tabel gambar (No G-n, tanggal, produk, gaya, tulisan, dari draf);
  ketik `gambar G-3` di kotak bawah untuk mengunduh lagi.
- Di 📣 Konten, tombol 🖼️ Buat gambar di bawah draf membuat gambar dari foto
  terakhir produk itu dengan judul draf. Migrasi 0040. Rincian di
  `aset_digital.md`.

## CR1: 🎨 Kampanye

- 🏷️ Produk → **🎨 Kampanye** (Owner dan Admin): ➕ Tambah = isian Untuk (bulan
  ini, bulan depan, minggu ini, minggu depan) dan catatan; dikirim sebagai
  `buat kampanye …` yang sama dengan ketik. Rencana tampil dengan tombol 📣 Konten
  n dan 🖼️ Gambar n per butir; draf dan gambar muncul di halaman yang sama.
- 📋 Lihat = tabel butir rencana (kampanye, minggu mulai, produk, saluran, momen,
  tema, pembuka, ✅ dibuat); ketik `kampanye K-3` untuk tombolnya. Migrasi 0041.
  Rincian di `creative_agent.md`.
