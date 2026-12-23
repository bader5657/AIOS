# Rencana pengembangan bisnis AIOS

Status: **aktif**. Disetujui Owner 2026-12-05. Ini adalah daftar kerja yang
dipakai bersama. Setiap kali satu nomor selesai, daftar ini diperbarui, lalu
nomor berikutnya diperiksa dan dilaporkan ke Owner sebelum dikerjakan.
Satu nomor = satu PR (boleh lebih bila perlu).

## Urutan pengerjaan

| No | Pekerjaan | Status |
|---|---|---|
| 1 | Perbarui dokumen (README, roadmap, catatan teknis); rapikan baca foto (pesan tunggu 10 menit, gambar yang dikirim sebagai file); tutup PR #1 dengan branch tetap disimpan | selesai (PR #339) |
| 2 | Monitoring sederhana: pesan Telegram ke Owner bila bot mati, backup malam gagal, atau disk hampir penuh (`docs/operations/monitoring.md`) | selesai (PR #340), aktif di server |
| 2b | Perbaikan: file umum (mis. JPG yang dikirim sebagai File) tersimpan tanpa error arsip | selesai (PR #341), aktif di server |
| 3 | Sistem peran Owner / Admin / Karyawan (sementara hanya Owner), `sistem_peran.md`. 3a: pendaftaran dan pengaturan pengguna; 3b: fitur terbuka untuk Admin/Karyawan | selesai: 3a (PR #343), 3b-1 barang masuk (PR #344), 3b-2 pelanggan (PR #345); semua aktif di server |
| 4 | Daftar supplier, `daftar_supplier.md`. 4a: daftar, pencocokan nama saat Simpan, tombol pilih; 4b: ganti nama dan gabung (perintah teks dan tombol ✏️ / 🔗) | selesai: 4a (PR #347), 4b (PR #349), tombol (PR #351); aktif di server |
| 5 | Update stok (sisa bahan), `sisa_bahan.md`: form sisa hasil hitung, selisih menjadi pemakaian atau selisih lebih | selesai (PR #352), aktif di server |
| 6 | Koreksi stok, `koreksi_stok.md`. 6a: peringatan di pratinjau (surat jalan ganda, harga beda >20%, jumlah tidak biasa); 6b: pembatalan surat jalan (`koreksi barang masuk`) lalu dicatat ulang | selesai: 6a (PR #354), 6b (PR #355); aktif di server 2026-12-06 |
| D | Rekap harian ke Owner pukul 08.00 WIB, `rekap_harian.md` | selesai (PR #357), aktif di server 2026-12-06 |
| 6c | Perbaikan kecil dari uji di server (lihat "No 6c" di bawah) | selesai (PR #367), aktif di server 2026-12-09 |
| 8 | Laporan pembelian (`laporan_pembelian.md`). Tahap 1: dari surat jalan, per supplier dan per bahan; tahap 2: PO, sisa pesanan, DP 50% | tahap 1 selesai (PR #371), terpasang di server 2026-12-09 (uji P2 di Telegram belum dilaporkan); tahap 2 (8b–8f) disetujui 2026-12-09, dikerjakan satu PR per langkah (lihat `laporan_pembelian.md`); 8b (PO dari foto) selesai (PR #373), aktif di server 2026-12-09 (O1–O6 lulus); koreksi PO dan tampilan lebih rapi selesai (PR #374), aktif di server 2026-12-09 (K1–K5 lulus; PO salah baca Rp38.868.000 dibatalkan); 8e (DP dicatat dan diperingatkan) sudah tercakup di 8b; 8c (impor 88 foto PO dari Excel lama) selesai (PR #376), aktif di server 2026-12-09 (I1–I5 lulus: 87 PO, 137 baris; FOTO-080 dilewati karena sudah ada; 4 angka Excel dibetulkan dari foto atas persetujuan Owner); PO lama ditandai sudah diterima semua (Owner 2026-12-09, migrasi 0020, PR #378), aktif di server 2026-12-09 (L1–L5 lulus: 88 PO ditandai, 87 dari Excel dan 1 dari bot; ulangan menambah 0); 8d (surat jalan dicocokkan ke PO, `sisa po`, migrasi 0021) selesai (PR #380), aktif di server 2026-12-10 (D1–D6 lulus: `sisa po` menjawab semua PO lengkap; pratinjau surat jalan tanpa PO memberi peringatan); perbaikan nama "Sheet E Flute" dan tanpa batas baris PO dari temuan Codex (PR #382) aktif 2026-12-10 (uji pratinjau lulus); nama lembaran seragam di stok (Owner 2026-12-10, PR #384) aktif 2026-12-10 (uji pratinjau lulus); 8d lanjutan (tombol Ganti PO, nilai dari harga PO; disetujui Owner 2026-12-10) selesai (PR #386), terpasang di server 2026-12-10 (uji tombol menunggu PO baru berikutnya, karena semua PO lama sudah ditutup); 8f (`ekspor` satu file terpadu dengan rumus, ekspor sebagian `ekspor po/stok/harga/barang masuk`, `ekspor_excel.md`, tanpa migrasi) selesai (PR #388), aktif di server 2026-12-10 (E1–E2 lulus; E3–E4 dilewati Owner); perbaikan temuan Codex #384/#386 (PR #389) aktif 2026-12-10. perbaikan temuan Codex #389 (PR #391) aktif 2026-12-10. **No 8 selesai** |
| 7 | Produk dan resep bahan (`produk_resep.md`, migrasi 0022) | dijawab Owner 2026-12-10 (Owner dan Admin; lebih dari satu bahan; ukuran dan harga jual); selesai (PR #392), aktif di server 2026-12-10 (R1–R7 lulus: produk uji disimpan, tampil di daftar, lalu dihapus) |
| 9 | HPP perkiraan (`hpp.md`, migrasi 0023) | dijawab Owner 2026-12-10 (harga terakhir; upah tukang plong per hari masuk dan listrik Rp1jt/bulan dibagi 20 hari; hanya Owner melihat HPP dan laba; sambungan lem/stitching/langsung; produk beli jadi dibandingkan dengan bikin sendiri); selesai (PR #394), aktif di server 2026-12-10 (H1–H7 lulus: biaya Pond Rp135.000/hari dan Listrik Rp1.000.000/bulan tersimpan; produk uji menunjukkan Pond Rp68 + Listrik Rp25 per pcs, HPP sementara karena harga lembaran SH EF 700x545 belum ada di PO; produk uji dihapus) |
| 10 | Stok barang jadi, pesanan, penjualan, laporan penjualan (lihat catatan No 10 di bawah) | dijawab Owner 2026-12-10; 10a stok barang jadi (`stok_barang.md`, migrasi 0024) selesai (PR #397), aktif di server 2026-12-10 (S1–S6 lulus: produk uji 0 → produksi 10 → beli jadi 5 harga Rp1.200 → 15 pcs; pratinjau update stok 15 → 0 benar; produk uji dihapus sebelum Simpan, jadi Simpan diuji lewat tes otomatis); 10b pesanan, nota penjualan (ambil/kirim) dan pembayaran (`penjualan.md`, migrasi 0025) selesai (PR #399), dipasang di server 2026-12-10 (J1–J3 lulus; J4–J6 lulus 2026-12-10 lewat uji P-0001, lihat "Uji ujung ke ujung P-0001" di bawah); 10b-2 satuan kodi (20 lembar) dan ikat/coli (isi per produk atau per baris), harga mengikuti satuan (`satuan_barang.md`, migrasi 0026) selesai (PR #400, #402: Banyaknya jadi acuan, satuan lembar/box/kodi, ikat/coli), aktif di server 2026-12-10 (K1–K5 lulus: migrasi 0026, produk uji Rp30.000 per kodi = Rp1.500 per pcs, produksi 40 kodi = 800 pcs (40 kodi · 16 ikat); K6 update stok dalam kodi diuji lewat tes otomatis); 10b-3 baca foto nota penjualan tulisan tangan → pratinjau → Simpan (`baca_nota_penjualan.md`, tanpa migrasi) selesai (PR #401, #402: kolom Isi coli hanya keterangan), aktif di server 2026-12-10 (F2–F3 lulus 2026-12-10: foto nota Irfan terbaca benar, Total Rp3.550.000); 10b-5 ubah pelanggan dan tanggal nota/bayar (`ubah_pelanggan_tanggal.md`, migrasi 0027; temuan uji P-0001, disetujui Owner 2026-12-10) selesai (PR #404), aktif di server 2026-12-10 (U1–U6 lulus, lihat "Pemasangan 10b-5, 10c, 10b-4" di bawah); 10b-4 nota PDF (`nota_pdf.md`, tanpa migrasi; tempo tidak dicetak, hanya Owner dan Admin) selesai (PR #406), aktif di server 2026-12-10 (N2 lulus; N3 kop usaha selesai 2026-12-22: nama dan alamat diketik Owner di server, kop tercetak); 10c laporan penjualan, piutang, tagihan jatuh tempo di rekap pagi dan laba dari HPP perkiraan (`laporan_penjualan.md`, tanpa migrasi) selesai (PR #405), aktif di server 2026-12-10 (L2–L4 lulus). **No 10 selesai** |
| V1 | Penutup AIOS v1 – Admin usaha: tiga perbaikan kecil dari uji P-0001, lalu versi 0.2.0 (lihat "AIOS v1 – Admin usaha selesai" di bawah) | perbaikan selesai (PR #411), aktif di server 2026-12-11; versi 0.2.0 dan catatan roadmap (PR #412), aktif di server 2026-12-11 (`/start` menjawab Version : 0.2.0). **AIOS v1 – Admin usaha selesai** |
| O1 | Otak Admin usaha: kalimat biasa menjadi perintah Admin usaha yang sudah ada (`otak_admin.md`, tanpa migrasi). Owner 2026-12-11: fokus Admin usaha dulu, setelah itu Keuangan; AI lokal gratis Qwen3.5 4B; perintah yang mengubah data selalu lewat tombol Jalankan; Owner dan Admin saja | selesai (PR #414; model siap di memori 60 menit, PR berikut); model `qwen3.5:4b` terpasang di server 2026-12-11 (3,3 GB, bisa membaca gambar; dimuat ± 1,5 menit, menjawab < 2 detik); aktif di server 2026-12-11 (T1 lulus pada percobaan kedua: "siapa saja yang masih punya utang?" → `piutang`; percobaan pertama habis waktu 3 menit saat model dimuat, batas dinaikkan ke 10 menit, PR #416, aktif 2026-12-11); T2 lulus ("tanggal pesanan P-1 harusnya 3 Desember" → `ubah tanggal P-1 03-12-2026` dengan tombol, Batal tidak mengubah apa pun); T3 awalnya gagal ("belum paham"), diperbaiki dengan contoh kalimat dan `pesanan <nama>` (PR #417), lulus 2026-12-11 dengan Claude: "tanggal pesanan Irfan salah, harusnya 4 Desember" → `pesanan Irfan` (P-0001), dijawab 2 detik. **O1 selesai** |
| O1c | Claude untuk Otak dan baca foto (`otak_admin.md` "Claude (kunci Anthropic)", `goods_receipt_telegram_v1.md` "Claude langsung", tanpa migrasi). Owner 2026-12-11: sudah membeli kunci API Anthropic; dipakai untuk Otak + baca foto; model Claude Haiku 5.5 (± Rp 3–5 per kalimat); Qwen lokal tetap cadangan otomatis; kalimat dan foto keluar ke Anthropic, isi database tidak | selesai (PR #418; temuan Codex: pemberitahuan Owner juga untuk foto PO dan nota, diperbaiki; Qwen tidak ditanya ulang bila Claude menjawab "belum paham", disengaja); aktif di server 2026-12-11: pustaka `anthropic` 2.20.0 terpasang di venv, kunci disimpan Owner sendiri di `runtime.env` (kunci pertama tidak sempat disalin, dibuat kunci baru). C1 lulus (journal: `Goods photo reading: enabled (Claude first, local fallback)`, `Admin brain: enabled`), C2 lulus (`Admin brain: answered in 2 s`, sebelumnya 1–3 menit dengan Qwen), C3 lulus (foto surat jalan lama SJ-26093454 terbaca Claude < 1 menit, `read with Claude`, dibatalkan karena surat lama). Catatan kecil: kalimat "kurang jelas" dari AI kadang terpotong ("tanggal diambil ."), belum mendesak. **O1c selesai** |
| K1 | Keuangan tahap 1 (`keuangan.md`). Owner 2026-12-11: K1–K3 disetujui; K4 (keuangan pribadi) dihapus dari rencana; fokus bisnis saja; K5 penasihat hanya membahas usaha; Owner dan Admin saja (Admin hanya dompet usaha); data keuangan di server sendiri, tidak dikirim ke AI luar; riwayat Jan–Nov 2026 dari PDF e-Statement BCA (satu rekening campuran, dikirim ke bot tanpa kata sandi) | K1-a dompet dan catatan uang (masuk, keluar, pindah, kategori, batal; pembayaran pesanan otomatis masuk dompet; migrasi 0028) selesai (PR berikut), menunggu dipasang di server; K1-b impor PDF e-Statement BCA (PDF teks langsung, PDF scan dengan Tesseract OCR; cek angka e-Statement; pratinjau Simpan / Batal; semua mutasi dicatat apa adanya; dompet BCA campuran dibuat dari saldo awal Januari; `daftar impor`, `batal impor`; PDF tidak disimpan dan tidak ke AI; migrasi 0029, pustaka `pypdf`) selesai (PR berikut), menunggu dipasang di server; K2: laba rugi, arus kas, rekap pagi sudah ada, neraca (`neraca`, web ⚖️ Neraca; Owner 2026-12-20 "BCA saya buat bisnis"; PR #516) dipasang 2026-12-20 (NR1: Harta, Utang, Modal tampil). K2 selesai; K3 (dashboard: kartu Saldo dompet dan Modal di Ringkasan web, khusus Owner; PR #518) dipasang 2026-12-20 (DB1: kedua kartu tampil). K3 selesai; K5 (penasihat keuangan) disetujui Owner 2026-12-20, lihat baris K5 |
| P1 | Baca daftar produk dari foto (`baca_produk.md`, tanpa migrasi). Owner 2026-12-14: daftar produk tulisan tangan (nama, ukuran, lembar out 1 / out 2) dikirim sebagai foto, bot memisahkan per barang dan memandu cara memasukkannya; lembar dicocokkan ke stok oleh AIOS; hanya barang lengkap yang disimpan, produk yang sudah ada tidak diubah; Owner dan Admin | selesai (PR berikut), menunggu dipasang di server |
| M1 | Menu tombol (`menu_tombol.md`, tanpa migrasi). Owner 2026-12-15: "buatkan menunya biar saya tinggal klik"; `/start`, `/menu`, `menu` dan tombol 📋 Menu membuka menu 6 bagian; tombol menjalankan perintah yang sudah ada seperti diketik | selesai (PR berikut), menunggu dipasang di server (uji M1–M5) |
| E | Catatan pemasangan di `docs/operations`: barang masuk dan baca foto (`2026-12-05-goods-receipt-production-activation.md`), dan daftar isi server (`isi_server.md`) | selesai (PR #359) |
| F | Usulan baru (lihat "Usulan berikutnya" di bawah) | F1–F6 selesai; usulan baru menunggu keputusan Owner |
| G | Baca foto cepat lewat Hostinger AI Router (Claude Haiku 5.5), cadangan otomatis AI lokal bila kredit habis atau gagal, maks 30 foto/hari (`goods_receipt_telegram_v1.md`) | selesai (PR #361), aktif di server 2026-12-09; uji SJ-26070256 terbaca kurang dari 1 menit |
| G1 | Peringatan tulisan kurang jelas di foto, ukuran terbalik dan gramatur lain di pratinjau (`koreksi_stok.md` D/E, `goods_receipt_telegram_v1.md`) | selesai (PR #364), aktif di server 2026-12-09 |
| Q1 | Pengenal jenis foto: foto tanpa keterangan dikenali (surat jalan, nota, PO, bukti transfer, mutasi bank), tebakan ditampilkan dengan tombol Ya / Ubah; bukti keuangan hanya AI lokal (`pengenal_jenis_foto.md`) | disetujui Owner 2026-12-15 (tebakan dengan tombol Ya / Ubah; bukti keuangan hanya AI lokal di server; bot bertanya dan memberi usulan bila tidak paham); Q1a–Q1c dibuat dalam satu PR di atas PR bukti transfer (menunggu Owner), mati sampai `AIOS_PHOTO_CLASSIFIER_ENABLED=1`; Q1d (pasang dan uji di server, lewat web): Owner 2026-12-18 "Lakukan semua bertahap"; web dimuat ulang sendiri selama bot membaca foto; PK1–PK3 dipasang 2026-12-18 (enabled, AI lokal saja), surat jalan ditebak benar; Q1e (berkas tanpa keterangan yang tidak terbaca ditanya jenisnya dengan tombol, mis. Impor e-Statement BCA) dipasang 2026-12-19 (PE1); PK4 lulus 2026-12-19: surat jalan, nota, PO, bukti transfer ditebak benar, PDF e-Statement lewat tombol. Q1 selesai |
| Q2 | Rekomendasi tindakan untuk surat jalan, nota, dan PO tanpa keterangan, setelah jenisnya dipastikan lewat Q1 (Ya): nama dicocokkan dengan daftar di database, tindakan ditampilkan dengan tombol Jalankan / Batal, bertanya dulu bila nama tidak cocok atau ada di dua daftar (`rekomendasi_tindakan.md`, tanpa migrasi). Owner 2026-12-14; memakai pengenal Q1 (PR #447), Owner pilih "Pakai 448" | selesai (PR #448); menyala di server 2026-12-20 (Tahap B, disetujui Owner; uji R1–R2 lulus di web) |
| M2 | Memori pilihan Owner untuk Admin usaha dan Keuangan: ejaan dan nama yang sudah dipilih Owner diingat setelah Ya, tanpa nominal atau rekening (`memori_pilihan.md`) | disetujui Owner 2026-12-16; kode M2b–M2d selesai (PR #454, di-merge 2026-12-16; `memori_pilihan_pemasangan.md`); di server tabel `choice_memories` ada (MR1 2026-12-19: "M2 tabel: true"); uji web 2026-12-19 lulus (MR2: `ingatan`, `ingat`, `lupa`; perbaikan "Pesan lama tidak berlaku" PR #499 dipasang). M2 selesai |
| R1 | Specialist Router di AIOS Brain (`AIOS_ARCHITECTURE_v1.md`): satu pintu untuk teks, foto, dan mutasi, lalu meneruskan ke agent yang tepat (`orkestrator.md`) | usulan 2026-12-17 (diubah dari orkestrator baru ke pengisian Specialist Router yang sudah ada), disetujui Owner 2026-12-17 (R1a); kode R1b selesai (PR #458, di-merge 2026-12-17; `orkestrator.md`); menyala di server (MR1 2026-12-19: "Specialist router: enabled"); uji web 2026-12-19 lulus (kalimat biasa dijawab, 📝 Caranya, `catat pelanggan` lewat Router). Keuangan sudah ikut sebagai agent kedua di kode R1b (R1d). R1e (Ingatan M3, Penasihat usaha, Pengarah urutan kerja) disetujui Owner 2026-12-19, disesuaikan dengan keputusan yang ada (`orkestrator.md`, "R1e: disetujui Owner"); dikerjakan bertahap: R1e-1 (Ingatan M3 "biasanya", PR #504) dipasang 2026-12-20 (IB2); Owner 2026-12-20 setuju Ingatan M2–M4 (`ingatan.md`); R1e-2 (Penasihat usaha dengan angka dari catatan, AI lokal saja; PR #505) dipasang 2026-12-20 (PN1); R1e-3 (Pengarah: 📋 Kerja hari ini di Ringkasan web; PR #506) dipasang 2026-12-20 (PG1); M3c (kategori biasa untuk mutasi di `belum dikategorikan`, `keuangan.md`; PR #507) dipasang 2026-12-20 (KB1); M4 (arahan Owner dibaca agent, `arahan_owner.md`, halaman web 🧭 Arahan Owner; PR #508) dipasang 2026-12-20 (AR1: 🧭 Arahan Owner menampilkan A1–A8; jawaban "bagaimana cara" menyebut web AIOS). R1e dan Ingatan M2–M4 selesai |
| M1b | Tambah, Ubah, Hapus di setiap menu Telegram (`menu_tombol.md` "M1b"): sub menu 📋 Lihat, ➕ Tambah, ✏️ Ubah, 🗑️ Hapus untuk semua menu; hapus = pembatalan dengan jejak; yang tidak perlu dihilangkan setelah dicoba. Owner 2026-12-17: "Semua menu beri input update delete" | usulan 2026-12-17; Owner: "Kita kerjakan disini semua saja" (kode di sesi ini, bukan Duet). M1b-1 (sub menu semua menu, bagian Stok, migrasi 0033) di-merge 2026-12-17, menunggu dipasang (MB1–MB7). M1b-2 (ubah/hapus produk, pesanan, hapus biaya lewat tombol, tanpa migrasi) di-merge 2026-12-17, menunggu dipasang (MC1–MC7); hapus pembayaran jadi tahap sendiri. M1b-3 (supplier dan ingatan lewat tombol, tanpa migrasi) di-merge 2026-12-17, menunggu dipasang (MD1–MD5). M1b-4 (catatan uang dan dompet lewat tombol, migrasi 0034, PR #475) dan hapus pembayaran (migrasi 0035, PR #476) di-merge 2026-12-17. Semua tahap dipasang (B1 2026-12-20: migrasi 0033–0035 ada di server; menu Telegram sekarang hanya laporan, tombol yang sama ada di web, W6). M1b-5 (Owner 2026-12-20: tombol yang hanya menunjuk ke menu lain disembunyikan, 15 tombol di lima menu "hanya dilihat"; Baca produk dari foto tetap empat tombol; PR #514) dipasang 2026-12-20 (MT1: 💲 Harga bahan hanya 📋 Lihat). M1b selesai |
| W1 | Web AIOS di browser biasa (`web.md`; dulu Mini App, `mini_app.md`): masuk lewat `web` di bot, isi dan aturan sama dengan chat; lalu layar tabel dan isian. Owner 2026-12-18: "Sudah sekarang buat lewat web saja" | W1a (masuk lewat bot, alamat web, Traefik) dipasang 2026-12-18 (WB1–WB8). Owner: "Aplikasi web penuh": W1b (menu samping, ringkasan, tabel dengan cari, isian produksi/beli jadi, 4 tombol per menu; PR #479) dan kirim foto/PDF dari web (PR #480) dipasang 2026-12-18 (WC1), menunggu dicoba Owner (WC2). W2 (Owner: "semua running di web", Telegram hanya laporan): masuk dengan nama pengguna dan kata sandi, Akun saya, Pengguna web, Karyawan hanya Stok, Telegram hanya laporan (migrasi 0036); dipasang 2026-12-18 (WD1–WD7, dengan perbaikan PR #483); Owner sudah masuk web dengan kata sandi, Telegram hanya laporan. Sisa: WD8 (akun Admin/Karyawan), ditunda Owner 2026-12-20: dikerjakan setelah AIOS sekitar 90% selesai, karena tidak menyangkut pengambilan keputusan. W3 (isian berkolom pesanan, pembayaran, catatan uang) dipasang 2026-12-18. W3b (isian produk dan pelanggan) dipasang 2026-12-18. W4 (tambah orang dan cabut akses dari web, tanpa Telegram) dipasang 2026-12-18. W5 (Ringkasan: penjualan bulan ini, tagihan lewat jatuh tempo, stok menipis) dipasang 2026-12-18. W6 (Owner: "Ubah dan Hapus berkolom di web"): setiap form dari bot bisa diisi/diubah lewat isian berkolom; Hapus tetap pilih lalu konfirmasi; dipasang 2026-12-18 (WE1). W7 (Owner: "Laporan bergrafik di web"): halaman 📊 Grafik (penjualan dan uang masuk per bulan, produk terlaris, piutang per pelanggan, stok dibanding batas) dipasang 2026-12-18 (WF1: grafik tampil). W8 (Owner: "Ekspor Excel dari web"): 📥 Unduh Excel di setiap tabel dan di Grafik, angka asli; dipasang 2026-12-18 (WG1: Excel bisa diunduh). Owner 2026-12-18 "Lakukan semua bertahap": Q1d (pengenal jenis foto lewat web), W9 (tampilan HP: menu bawah, halaman ☰ Menu, tabel geser), lalu M2 dan R1; W9 dipasang dan diuji. Owner 2026-12-19 "Lakukan semua bertahap": W10 (🕘 Riwayat: catatan 30 hari terakhir, cari, Unduh Excel; catatan uang hanya Owner) dipasang 2026-12-19 (RW2: riwayat tampil); pengingat tagihan sudah ada di rekap pagi 08.00 |
| F5 | Uji pemulihan backup ke container sementara (`daily-backup.md`) | selesai 2026-12-09: 24/24 tabel, 521 file dokumen, pengaturan sama; diulang 2026-12-20: 50/50 tabel, 548 file, pengaturan sama; sekarang satu perintah (`scripts/admin/aios_restore_test.sh`) |
| F6 | `postgres.env` ikut backup malam, dan satu salinan backup lengkap di komputer Owner | selesai (PR #366), aktif di server 2026-12-09; salinan backup lengkap tersimpan di komputer Owner |
| F1 | Stok menipis: batas minimum per bahan (`batas stok`), peringatan di `stok`, setelah sisa bahan dan di rekap pagi (`stok_menipis.md`, migrasi 0017) | selesai (PR #368), aktif di server 2026-12-09 (M1–M7 lulus) |
| F3 | Riwayat harga bahan: `harga`, `harga <bahan>`; Owner dan Admin (`riwayat_harga.md`, tanpa migrasi) | selesai (PR #369), aktif di server 2026-12-09 (belum ada harga tercatat: surat jalan tidak berisi harga) |
| F4 | Ekspor Excel: `ekspor`, `ekspor 11-2026`; Owner dan Admin (`ekspor_excel.md`, tanpa migrasi) | selesai (PR #370), aktif di server 2026-12-09; susunan file diganti di 8f (PR #388) |
| F2 | Laporan pemakaian bahan: `pemakaian`, `pemakaian 11-2026`; Owner dan Admin; dari laporan sisa bahan (`pemakaian_bahan.md`, tanpa migrasi). Disetujui Owner 2026-12-10, dibuat sederhana ("jangan terlalu berkembang dulu"). Tiga perbaikan kecil dari uji P-0001 (pesan tanggal, kurung alamat, tanggal foto nota) ditunda Owner sampai AIOS selesai | selesai (PR #408, perbaikan temuan Codex PR #409), aktif di server 2026-12-10 (P1–P2 lulus: `pemakaian` menampilkan laporan Desember) |
| K5 | Penasihat keuangan (`keuangan.md`, "K5"). Owner 2026-12-20: "Untuk k5 yang di atas setuju, sekalian buat juga melaporkan saran setiap bulan, ingat hanya saran". K5a: saran tentang uang usaha lewat 💬 Ketik, angka dihitung kode, dibaca AI lokal saja, hanya Owner. K5b: saran bulanan tiap tanggal 1 pukul 08.30 untuk bulan lalu, disimpan, dikirim ke Telegram Owner, tampil di web 📈 Saran bulanan | terpasang 2026-12-20 (PR #528, #529; SB1–SB3 lulus; SB4 saran November dibuat lewat ➕ Tambah dan tampil bernomor). Kiriman otomatis ke Telegram dicek 1 Januari 2027 |
| K6 | Utang supplier dan pinjaman bank (`keuangan.md`, "K6"). Owner 2026-12-20: "Saya hutang ada 2 ke suplier sama ke bank"; cara catat disetujui ("Setuju, buat dengan cara ini"): pinjaman dicatat sekali (sisa pokok, angsuran, sisa kali, tanggal bayar), `bayar angsuran` membagi angsuran jadi pokok (mengurangi utang) dan bunga (biaya, perkiraan); utang supplier dengan jatuh tempo, dibayar sebagai bahan baku; pengingat di Kerja hari ini; neraca terisi; web 🏦 Utang khusus Owner; kata BCA di teks aplikasi diganti "bank" (Owner 2026-12-20) | dibuat (PR #520, migrasi 0037), dipasang 2026-12-20 (UT1–UT3: BACKUP OK, migrasi dan izin, active; U1 "Belum ada utang" dan menu 🏦 Utang tampil). U2–U4 lulus 2026-12-20 lewat isian web (angka asli, tidak dikirim ke chat); U5 menunggu akun Admin (WD8), dicakup tes otomatis |
| S1 | Form web Produksi dan Beli jadi memuat semua produk (`stok_barang.md`). Owner 2026-12-20: "Inner EF Pelangi" ada di stok barang jadi tetapi tidak ketemu di form, "kan aneh" | terpasang 2026-12-20 (KODE OK, active; stok sudah diupdate Owner) |
| S2 | Isian web yang jelas (`web.md` W6, `produk_resep.md`). Update stok: "Barang jadi" dan "Bahan" jadi judul, tanpa tabel Bahan/Takaran yang kosong. Form ✏️ Ubah produk: keterangan di bawah setiap kotak, contoh di kotak kosong, pilihan nama bahan dari stok dan pekerjaan dari daftar biaya. Owner 2026-12-20: "belum jelas apa yang dimasukkan" | terpasang 2026-12-20 (PR #523; KODE OK, active) |
| K6b | Isian berkolom untuk 🏦 Utang di web (`web.md` K6b): catat pinjaman bank, catat utang supplier, bayar utang/angsuran, masing-masing dengan keterangan. Owner 2026-12-20: "hal-hal seperti ini lebih enak dibuat tabel jadi tinggal mengisi" | terpasang 2026-12-20 (PR #525; KODE OK, active) |
| K6c | Isian berkolom untuk 👛 Dompet ➕ Tambah (`web.md`): nama, jenis, saldo awal, tanggal; searah permintaan Owner 2026-12-20 "lebih enak dibuat tabel jadi tinggal mengisi" | terpasang 2026-12-20 (PR #531; KODE OK, active); uji DM1 lulus: isian Dompet muncul di web |
| CS1 | Chief of Staff tahap 1: 🗺️ Peta AIOS (`peta_aios.md`): daftar semua bagian AIOS dengan status, persen selesai menuju target 90%, yang ditunda dibuka saat 90%; satu baris di 🏠 Ringkasan; hanya Owner, tanpa migrasi, tanpa AI. Owner 2026-12-20: "Chief of Staff dulu" | terpasang 2026-12-20 (PR #533; KODE OK, active), uji CS1 lulus: baris persen di Ringkasan dan 🗺️ Peta AIOS tampil |
| CS2 | Chief of Staff tahap 2: laporan Peta AIOS setiap Senin, ikut rekap pagi 08.00 di Telegram (`peta_aios.md`, `rekap_harian.md`): persen, sedang dikerjakan, berikutnya, menunggu Owner, jumlah yang ditunda (dan namanya saat sudah 90%). Tanpa migrasi, tanpa AI | terpasang 2026-12-20 (PR #534; KODE OK, active); uji Senin 2026-12-21 lulus (pesan Senin terkirim bersama 📣 Ide konten minggu ini) |
| CS3 | Peta AIOS dilengkapi dengan semua bagian Blueprint v1 dan Roadmap (`peta_aios.md`): Otak (Decision Engine, Knowledge, Advisor umum), masukan (suara, dokumen, link, video), antarmuka (WhatsApp, API, Mobile sebagai "nanti"; Voice satu arah, Owner 2026-12-20: "saya memberikan perintah lewat voice", digabung dengan memahami pesan suara, I3), Intelligence, integrasi luar, fondasi. Status baru `nanti` (bila dibutuhkan atau setelah v1 100%) ditampilkan tetapi tidak dihitung. Owner 2026-12-20: "masukkan juga, agar lebih jelas dan terarah" | terpasang 2026-12-20 (PR #536, #537; KODE OK, active) |
| BP1 | Roadmap disesuaikan dengan kenyataan dan arah v1 (status saja, revisi v1.4): Foundation, Intelligence, Business Capability, Interfaces, External Integrations. Blueprint tidak diubah: dikunci tes, perbedaan dicatat di `kesesuaian_blueprint.md`. Owner 2026-12-20: "blueprint tidak berubah, tapi sebagai acuan dan pembanding" | selesai (PR #538, di-merge 2026-12-20) |
| CL1 | CHANGELOG dirapikan: semua yang terpasang 2026-12-16 s.d. 2026-12-20 dicatat di "Unreleased" (VERSION tetap 0.2.0 sampai Owner memutuskan). Owner 2026-12-20: "rapikan CHANGELOG sekalian" | selesai (PR #539, di-merge 2026-12-20) |
| KT | Pembuat Konten (Content Production System, Blueprint prioritas 2; `pembuat_konten.md`): KT1 draf konten produk di web 📣 Konten, KT2 ide konten mingguan di rekap Senin, KT3 simpanan draf. Owner 2026-12-20: "fokus kita adalah bisa digunakan setiap hari" | disetujui Owner 2026-12-20 ("Kt 1 -3 setuju"; IG, Facebook, TikTok, YouTube; untuk semua pembeli; AI terbaik; selalu tanpa harga). KT4 posting otomatis lewat API resmi: usulan, dibahas setelah KT1–KT3 dipakai. KT1 selesai 2026-12-20 (draf lewat web 📣 Konten dan ketik, Claude terbaik dengan cadangan AI lokal, penjaga tanpa harga dari kode, migrasi 0039), terpasang 2026-12-20 (PR #540; Owner: "Sudah terpasang"). Uji KT1-d lulus 2026-12-20 (draf muncul, tanpa harga). Penjadwal pihak ketiga untuk KT4 dibandingkan di `pembuat_konten.md` (usulan Buffer). KT2 ide konten mingguan di rekap Senin terpasang 2026-12-20 (PR #542; KODE OK, active; uji di rekap Senin). KT2 lulus di rekap Senin 2026-12-21. KT3 tabel draf di web, cari, tombol ✅ Tandai sudah dipakai terpasang 2026-12-21 (PR #543; KODE OK, active), uji KT3-b lulus (tabel muncul, tombol ✅ jalan). **KT1–KT3 selesai; S1 Pembuat Konten selesai untuk tahap sehari-hari.** KT4 posting otomatis lewat Buffer dibuat 2026-12-23 (lihat baris U1). Berikutnya menurut Blueprint: S2 Digital Asset Generator (rancangan dulu) |
| AS | Digital Asset Generator (Blueprint prioritas 3; `aset_digital.md`): AS1 foto produk siap posting (ukuran IG/Story/TikTok/YouTube, bingkai, tulisan tanpa harga, diolah kode di server), AS2 tombol 🖼️ Buat gambar di bawah draf konten, AS3 simpanan gambar; usulan AS4 hapus latar belakang (AI kecil di server), AS5 katalog tanpa harga | rancangan 2026-12-21; Owner menjawab 2026-12-21: nama produk tidak dipakai di konten mana pun (cukup kardus + ukuran), YouTube cukup Shorts (dua ukuran sekaligus: persegi dan tegak), putih dan biru tua, AS4 "Sekarang sekalian". AS1–AS3 dibuat 2026-12-21 (web 🖼️ Gambar dan perintah `gambar`, tombol 🖼️ Buat gambar di bawah draf, tabel dan `gambar G-n`; draf konten KT1 juga tanpa nama produk dan YouTube = Shorts; migrasi 0040), terpasang 2026-12-21 (PR #545; KODE OK, active); uji AS1-d lulus 2026-12-21 (dua gambar muncul, tanpa nama produk dan harga). AS1–AS3 selesai. AS4 hapus latar belakang dibuat 2026-12-21 (pilihan Latar putih, AI kecil ISNet di prosesor server, sekitar 2 detik per foto, model diperiksa SHA-256, tanpa migrasi; paket numpy dan onnxruntime), terpasang 2026-12-21 (PR #546; Background removal: enabled), uji AS4-e lulus (latar jadi putih, produk utuh). **AS1–AS4 selesai; S2 Digital Asset Generator selesai untuk tahap sehari-hari.** Sesudahnya: AS5 katalog selesai 2026-12-22 (lihat baris U1); berikutnya menurut Blueprint S3 Creative Agent |
| CR | Creative Agent (Blueprint prioritas 4 dan Initial Specialist Creative; `creative_agent.md`): CR1 rencana kampanye sebulan (kode memilih produk dan momen, AI terbaik menyusun tema, hook, ide visual; tombol 📣 Buat konten dan 🖼️ Buat gambar per baris), CR2 ide video pendek berupa adegan, CR3 Senin pagi memakai rencana minggu itu; usulan CR4 gambar suasana buatan AI, CR5 gaya bahasa usaha | rancangan 2026-12-21; Owner: CR1–CR3 "Setuju dibuat", momen "Sudah cocok"; per bulan atau per minggu tidak dijawab, jadi keduanya disediakan; CR4 "Saya tidak paham" (dijelaskan, belum diputuskan). CR1–CR3 dibuat 2026-12-21 (web 🎨 Kampanye dan `buat kampanye …`, tombol 📣 dan 🖼️ per butir, `ide video <produk>`, rekap Senin memakai rencana; migrasi 0041; ikut diperbaiki tombol 🖼️ di bawah draf), terpasang 2026-12-21 (PR #548; KODE OK, active); uji CR1-d lulus 2026-12-21 (rencana muncul, draf jadi, tanpa harga). **CR1–CR3 selesai; S3 Creative Agent selesai untuk tahap sehari-hari.** CR4 ditunda (Owner 2026-12-23); CR5 dibuat 2026-12-23 (lihat baris U1). Prioritas jangka pendek Blueprint (1–4) semuanya selesai |
| CT | CTO, staf ahli teknis (Blueprint Initial Specialist CTO; `cto.md`): CT1 halaman 🛠️ Teknis di web (baca-saja: bot, database, AI lokal, backup, uji pemulihan, disk, memori, versi kode, migrasi, jumlah kesalahan), CT2 laporan teknis mingguan, CT3 cek sesudah pasang satu perintah; usulan CT4 pembaruan keamanan server, CT5 tanya teknis | rancangan 2026-12-21 (Owner memilih CTO sesudah prioritas 1–4 selesai); Owner: "Setuju dibuat, laporan Senin 07.00". CT1–CT3 dibuat 2026-12-21 (pemeriksaan otomatis menulis ringkasan teknis tanpa rahasia; web 🛠️ Teknis Owner; laporan teknis Senin 07.00; `aios_health_check.py --pasang`; uji pemulihan mencatat tanggal dan hasil; tanpa migrasi, tanpa paket baru, bot tanpa hak tambahan), terpasang 2026-12-21 (PR #550; KODE OK, active, HEALTH OK); uji CT-c lulus (PASANG OK, halaman 🛠️ Teknis tampil). **CT1–CT3 selesai; S4 CTO selesai untuk tahap sehari-hari.** CT4 dan CT5 tetap usulan |
| DK | Baca Word/Excel dan 📚 Pengetahuan (Blueprint Universal Ingestion; peta I4 dan O11; `baca_dokumen.md`): DK1 terima dan baca Word/Excel/CSV/teks di web 📎 dan Telegram, DK2 simpan sebagai pengetahuan dan `tanya:` dijawab AI lokal dengan sumber; DK3 Excel ke pencatatan (Produk, Pesanan/PO, Mutasi bank), DK4 ringkasan Word | rancangan 2026-12-21 (Owner memilih sesudah CTO); Owner: "Jurnal, literasi, data dll … agar ai lebih pintar", "Semua AI lokal saja", "Pengetahuan dulu". DK1–DK2 dibuat 2026-12-21 (migrasi 0042, hak `knowledge_runtime_role.sql`, tanpa paket baru, isi berkas tidak dikirim ke Claude, sembunyikan bukan hapus), terpasang 2026-12-21 (PR #552; active, Knowledge: enabled (local AI), PASANG OK). Uji Owner DK-d: "Respons ai tidak bisa membacanya" → DK2-b: pertanyaan tentang seluruh berkas (isi, ringkas) dan `P-n` membaca berkas dari awal, teks Word di isian formulir terbaca, pesan jelas untuk PDF hasil scan; terpasang (PR #553; KODE OK, active). Uji Owner DK-f: "Kenapa munculnya data lama" → DK2-c: `tanya :`, `tanya ringkas P-1`, `ringkas P-1` dikenali Pengetahuan, tidak lagi dijawab Penasihat usaha dari catatan usaha; terpasang (PR #554; KODE OK, active). Uji DK-h lulus: "Ya, ringkasan muncul dengan sumber P-1". **DK1–DK2 selesai; O11 Pengetahuan selesai untuk tahap ini.** Owner: "Sudah merge 555, lanjut DK3". DK3 dibuat 2026-12-21: Excel/CSV dengan `baca produk`, `catat po`, `impor bank` (web: pilihan 🏷️/📝/🏦) dibaca kode ke pratinjau yang sama dengan foto/PDF, ✅ Simpan; mutasi ditolak bila saldo tidak cocok; tanpa migrasi, tanpa AI; terpasang (PR #556; BACKUP OK, KODE OK, active). Uji Owner dengan foto tabel di 🏷️ Produk: dibaca AI lokal lebih dari 4 menit dan keluar "Banci Batik dll" (AI menyalin contoh dari petunjuknya) → DK3-b: nama contoh dihapus dari petunjuk pembaca foto produk dan nota, AI diminta mengosongkan hasil bila foto tidak terbaca; terpasang (PR #557; KODE OK, active). Uji DK-l: Excel surat jalan (dibuat dari foto atas permintaan Owner) dikirim di 🏷️ Produk → "Periksa produk dari Excel" muncul (DK3 berjalan) tetapi lembaran dan baris Total dianggap produk → DK3-c: tabel tanpa kolom Ukuran/lembar ditolak sebagai daftar produk, baris Total/Jumlah dilewati; terpasang (PR #558; KODE OK, active); uji DK-n lulus (Excel surat jalan ditolak, tanpa form produk). **DK1–DK3 selesai; I4 selesai.** DK4 selesai 2026-12-22 (lihat baris U1) |
| I3 | 🎤 Perintah suara (Blueprint Voice dan memahami pesan suara; peta I3; `perintah_suara.md`). Owner 2026-12-20: "saya memberikan perintah lewat voice". Web 🎤 Rekam suara di bawah kotak ketik setiap halaman, berkas suara lewat 📎, dan pesan suara Telegram; suara diubah jadi tulisan oleh Whisper `small` di server sendiri (tidak ke AI luar), lalu berjalan seperti perintah ketik; hanya Owner dan Admin; satu arah, jawaban tulisan; mencatat tetap lewat pratinjau ✅ Simpan. Diuji di browser dengan mikrofon tiruan: rekaman → «Catat pengeluaran 50 ribu untuk bensin» ±2 detik | selesai 2026-12-22 (PR #560 terpasang; uji Owner V5 lulus di web HP: «sisa po» terdengar dan dijawab) |
| O9 | 🗺️ Perencana: Rencana pesanan (Blueprint Planner; peta O9; `perencana.md`). `rencana`, `rencana P-12`, `rencana 500 <produk>`: langkah 1️⃣ barang jadi (sisa pesanan − stok = produksi), 2️⃣ bahan dari resep dibanding stok + yang masih datang dari PO, 3️⃣ beli (kurang berapa, ke supplier biasanya; `catat po`), 4️⃣ produksi dan kirim (`nota P-… kirim`). Dihitung kode, tanpa AI, tidak mengubah data; Owner dan Admin; menu 🧾 Penjualan → 🗺️ Rencana pesanan; Otak mengenali kalimat biasa. Diuji dengan database uji | terpasang 2026-12-22 (PR #562; KODE OK, active; uji `rencana` lulus). O9-b: jumlah boleh di belakang nama ("rencana inner ef batik 500" dari uji Owner) dan nama produk boleh sebagian; terpasang (PR #563). O9-c: jumlah dengan satuan kodi/ikat/pcs ("Rencana 20kd inner ef batik" dari uji Owner); terpasang (PR #564), uji Owner lulus. O9-d: langkah kirim untuk pesanan baru menyuruh catat pesanan dulu; menunggu dipasang |
| I5 | 🔗 Baca link web dan YouTube (Blueprint Universal Ingestion; peta I5; `baca_link.md`). `baca <link>` (atau link saja): halaman atau teks video dibaca di server, diringkas Claude (hanya isi halaman, tanpa data usaha; Owner setuju 2026-12-22 dengan batas) lalu AI lokal bila Claude gagal; Owner memeriksa lalu ✅ Simpan ke 📚 Pengetahuan. Link pribadi (Drive, Docs, WhatsApp, Telegram, e-mail, penyimpanan), berkunci, IP, dan jaringan dalam ditolak; isi web diperlakukan sebagai data. Setelan `AIOS_LINK_ENABLED`, `AIOS_LINK_CLAUDE_ENABLED`. Tanpa migrasi | terpasang 2026-12-22 (PR #566, L1–L2 OK). I5-b: hanya pengetahuan dan link yang disimpan, tanpa narasumber, promosi, komentar, atau isi halaman (Owner 2026-12-22); selesai 2026-12-22 (PR #567 terpasang, uji Owner lulus) |
| O12 | 💬 Advisor (Blueprint AIOS Brain: Advisor; peta O12; `advisor.md`). Di dalam Specialist Router: pertanyaan umum Owner (produktivitas, diskusi, topik lain) kini dijawab, bukan "belum tersedia" (Admin tetap hanya urusan usaha); keputusan yang ditimbang dijawab berurutan Pilihan, Kelebihan, Risiko, Saran, Langkah pertama; saran dan diskusi memakai bagian 📚 Pengetahuan yang cocok (dibaca AI lokal saja) dengan sumber P-n. Tanpa migrasi, tanpa setelan | selesai 2026-12-22 (PR #569 terpasang, uji Owner A2 lulus; lebih dari 3 menit). O12-b: bahan Pengetahuan untuk AI lokal diperkecil agar lebih cepat; menunggu dipasang |
| O10 | 📜 Decision Engine (Blueprint AIOS Brain: Decision Engine; peta O10; `aturan_aios.md`). Satu buku aturan untuk usulan AI: 🟢 boleh sendiri (melihat), 🟡 tanya dulu ke Owner (mengubah data, Jalankan/Batal), 🔴 dilarang (menghapus data, perintah tak dikenal, perubahan oleh selain Owner, data uang/rekening/Pengetahuan ke AI luar). Dipakai Router dan Otak; halaman web 📜 Aturan AIOS dengan hitungan hari ini. Owner 2026-12-22: "Setuju O10, lanjut". Tanpa migrasi, tanpa setelan | terpasang 2026-12-22 (PR #571; KODE OK, active); O10-b simbol menu 📜 (pilihan Owner, agar beda dari ⚖️ Neraca, PR #572 terpasang); uji Owner D2 lulus. **Selesai**; Peta AIOS 90%: N3 dan WD8 boleh dikerjakan |
| I6 | 🎬 Memahami video (Blueprint Universal Ingestion: Video; peta I6; `baca_video.md`). Owner 2026-12-22: "Setuju, kerjakan I6 dulu" (I6 sebelum L1, karena L1 butuh data beberapa bulan). Berkas video (📎 web, sampai 30 menit / 150 MB) → suara ditulis Whisper di server → diringkas AI lokal (aturan I5: tanpa nama dan promosi) → ✅ Simpan ke Pengetahuan / 🗑️ Buang; latar belakang, satu video sekaligus; tanpa Claude. Setelan `AIOS_VIDEO_ENABLED=1`, tanpa migrasi | selesai 2026-12-22 (PR #575 terpasang dan dinyalakan; uji Owner V3 lulus) |
| L1 | 🔎 Analisa usaha (Roadmap Intelligence; peta L1; `analisa_usaha.md`). Owner 2026-12-22: "dibuatkan saja dulu, yang tidak ada bisa dikosongkan"; data: PO ke pabrik dan mutasi bank. L1-a pola per bulan dan bahan, L1-b pelanggan (rutin / mulai jarang) dan pabrik, L1-c perkiraan bulan depan (rata-rata 3 bulan), L1-d harga bahan dan uang usaha per bulan; dihitung kode, hanya Owner, tanpa Claude, tanpa migrasi, tanpa setelan | L1-a–d selesai 2026-12-22 (PR #577 dan #578 terpasang; uji A2 lulus). L1-e (Saran bulanan membaca pola) dan L1-f (draf PO bulan depan, tersimpan hanya bila Owner menekan Simpan) disetujui Owner 2026-12-22, terpasang (PR #580), uji A3 lulus. **L1 selesai** (L1-e terlihat di Saran bulanan 1 Januari) |
| U1 | Usulan yang disetujui Owner 2026-12-22 ("Untuk ct4 sampe i3-b saya ok"), dikerjakan satu per satu sesudah L1: CT4 cek pembaruan keamanan server, CT5 tanya teknis, DK4 ringkasan Word oleh AI lokal, AS5 katalog produk, CR4 gambar suasana buatan AI, CR5 gaya bahasa usaha, KT4 posting otomatis (pilihan: Buffer), I3-b tombol 🎤 di isian berkolom | disetujui; CT4 dibuat 2026-12-22 (laporan pembaruan server di 🛠️ Teknis dan laporan Senin, kotak CT4-u di `cto.md`), selesai 2026-12-22 (PR #582, uji CT4-b lulus: kuning, CT4-u dan nyala ulang server oleh Owner lulus); CT5 tanya teknis selesai 2026-12-22 (PR #585, uji CT5-b lulus); DK4 ringkasan seluruh isi oleh AI lokal selesai 2026-12-22 (PR #587, migrasi 0043, uji DK4-d lulus); AS5 katalog dibuat 2026-12-22 (Owner: dua jenis, website dengan nama, ukuran, harga, gambar dan unduh PDF; media sosial ukuran P x L x T dan keterangan usulan AI, satu produk per gambar; halaman 🗂️ Katalog, migrasi 0044, `aset_digital.md`), terpasang 2026-12-22 (PR #589); lanjutan Owner: otomatis untuk semua produk jadi dengan foto umum, sheet tidak dibuatkan katalog (PR #590, tanpa migrasi); **AS5 selesai** (uji AS5-d lulus 2026-12-22: semua produk jadi muncul); CR4 **ditunda** (Owner 2026-12-23: "Dicatat dulu, kita kerjakan di lain waktu"); CR5 gaya bahasa usaha dibuat 2026-12-23 (🧭 Arahan Owner → 🗣️ Gaya bahasa usaha, dipakai 📣 Konten dan 🎨 Kampanye, tanpa migrasi; `creative_agent.md`), **CR5 selesai** (PR #592, uji CR5-b lulus 2026-12-23); KT4 posting lewat Buffer dibuat 2026-12-23 (tombol 📤 Kirim ke Buffer di bawah draf Instagram, Facebook, TikTok; masuk antrean Buffer; kunci `AIOS_BUFFER_API_KEY` diketik Owner di server; tanpa migrasi; `pembuat_konten.md`), terpasang 2026-12-23 (PR #593; KODE OK, active; `Buffer posting: enabled`); KT4-d gambar untuk draf dan kolom Gambar serta tombol 📤 di tabel 📣 Konten terpasang 2026-12-23 (PR #595); uji KT4-c lulus 2026-12-23 (Owner: "Ya, sudah masuk antrean Buffer"). **KT4 selesai.** YouTube (panjang maupun Shorts) tidak dikirim lewat Buffer oleh AIOS; diposting sendiri (rencana YouTube di `media_youtube.md`). I3-b 🎤 di samping kolom tulisan isian berkolom terpasang 2026-12-23 (PR #597; KODE OK, active), uji I3-b-1 lulus (Owner: "Ya, masuk ke kolom Catatan"). **U1 selesai** kecuali CR4 (ditunda Owner). Berikutnya: AIOS Media (MD) bila Owner memilih |
| MD | AIOS Media (`media_youtube.md`): proyek YouTube Owner di luar usaha (2 kanal video panjang, edukasi dan hiburan, bahasa Indonesia), video panjang dipotong lalu diunggah ke media sosial lain; tahap usulan MD1 profil kanal sampai MD7 klip ke Buffer | rancangan 2026-12-23 (Owner: "nanti kita bikin lagi project untuk YouTube atau sosial media"); belum disetujui untuk dibuat; dibahas sesudah U1 selesai |

Alasan urutannya:

- Peran (3) dibuat sebelum fitur baru supaya setiap fitur langsung tahu siapa
  boleh melakukan apa.
- Supplier (4) harus ada sebelum laporan pembelian (8), supaya satu supplier
  tidak terhitung dua kali karena namanya ditulis berbeda.
- Koreksi (6) dibuat setelah update stok (5), supaya bisa membetulkan
  keduanya.
- HPP (9) membutuhkan produk dan resepnya (7) serta harga bahan.
- Pesanan dan penjualan (10) membutuhkan pelanggan dan produk.

## Catatan Owner (2026-12-05)

### No 3: peran

Sekarang Owner bekerja sendiri. Peran tetap dibuat, tetapi isinya hanya Owner.
Nanti karyawan cukup mengirim `daftar` ke bot, lalu Owner menekan **Izinkan
sebagai Karyawan / Admin** atau **Tolak**. Setelah itu karyawan langsung
mendapat akses sesuai perannya. Ini juga menjawab backlog pelanggan di
`customer_intake_future_development.md`.

Keputusan tambahan (2026-12-05):

- Data dari **Karyawan langsung tersimpan**, tanpa menunggu Simpan dari
  Owner/Admin; Owner mendapat pemberitahuan setiap kali.
- **Hanya Owner** yang menerima, menolak dan mencabut pengguna. Admin tidak.
- Pemberitahuan dikirim untuk data dari **Admin dan Karyawan**.
- **Karyawan boleh** memakai baca foto surat jalan.

### No 4: daftar supplier

Keputusan Owner (2026-12-05):

- Supplier baru hanya boleh ditambahkan oleh **Owner dan Admin**. Karyawan
  hanya memilih supplier yang sudah ada di daftar.
- Mengganti nama dan menggabungkan dua supplier yang ternyata sama boleh
  dilakukan **Owner dan Admin**.
- Barang masuk dari Karyawan dengan supplier yang belum ada di daftar
  **tetap tersimpan** (stok ikut bertambah) dengan tanda "supplier belum
  terdaftar". Owner dan Admin diberi tahu, lalu memilih atau menambah
  suppliernya dengan tombol.
- Nama supplier lama dari catatan barang masuk tidak digabung otomatis;
  nama yang mirip ditampilkan untuk diputuskan.

### No 5: stok diperbarui dari sisa bahan

Owner **tidak** mencatat barang keluar atau pemakaian per kejadian. Cara
kerjanya:

1. Stok awal berasal dari surat jalan (barang masuk).
2. Pada hari berikutnya Owner menghitung **sisa bahan** dan mengirimkannya ke
   bot.
3. Bot menghitung bahan yang terpakai (stok sebelumnya dikurangi sisa) dan
   mencatatnya sebagai pemakaian.

Alasannya: belum ada karyawan gudang, dan pemakaian bahan cenderung tidak
pasti. Pencatatan per pemakaian bisa ditambahkan nanti.

Keputusan Owner (2026-12-05):

- Sisa bahan boleh dilaporkan **Owner, Admin dan Karyawan**; langsung
  tersimpan, dan Owner diberi tahu setiap laporan dari Admin / Karyawan.
- Kalau sisa hasil hitung **lebih banyak** dari stok di sistem, laporan
  diterima: stok mengikuti hasil hitung, dan kelebihannya dicatat sebagai
  **selisih lebih** (bukan pemakaian). Owner diberi tahu supaya bisa dicek,
  misalnya ada surat jalan yang belum dicatat.

### No 6: koreksi stok

Keputusan Owner (2026-12-06):

- Yang bisa dikoreksi: **jumlah, bahan dan harga** di surat jalan yang
  sudah tersimpan. Harga ikut, karena dipakai laporan pembelian (8) dan
  HPP (9).
- Yang boleh mengoreksi: **Owner dan Admin**; Owner diberi tahu bila Admin
  yang melakukan.
- Caranya: surat jalan yang salah **dibatalkan lalu dicatat ulang**.
  Riwayatnya tetap ada.
- Peringatan di pratinjau (hanya peringatan, tetap bisa disimpan):
  - **A. Surat jalan ganda**: supplier dan nomor surat jalan sama dengan
    yang sudah tersimpan.
  - **B. Harga berbeda lebih dari 20%** dari harga terakhir bahan itu.
    Kenaikan harga biasa lolos tanpa catatan; harga baru menjadi patokan
    berikutnya.
  - **C. Jumlah tidak biasa**: jauh lebih besar dari biasanya untuk bahan
    itu.
- **D. Rekap harian ke Owner** dibuat sesudah No 6.

### Usulan berikutnya (F), dicatat 2026-12-06

Owner berhenti sementara (2026-12-06). Saat dilanjutkan, pilih dari daftar
ini; urutan saran: **F5 dulu, lalu F1**. Semua bisa dikerjakan tanpa No 7–10.

Untuk usaha:

- **F1. Peringatan stok menipis.** Owner menentukan batas minimum per bahan
  (mis. `SH EF 600x1000: 500 lembar`); bot memberi tahu bila stok di bawah
  batas, supaya bisa pesan ke pabrik tepat waktu. *Disetujui 2026-12-09
  bersama F3, F4 dan No 8 (urutan: 6c → F1 → F3 → F4 → No 8); rincian di
  `stok_menipis.md`.*
- **F2. Laporan pemakaian bahan.** `pemakaian`: berapa lembar setiap bahan
  terpakai minggu / bulan ini, dari laporan sisa bahan.
- **F3. Riwayat harga bahan.** `harga <bahan>`: harga dari surat jalan ke
  surat jalan. Ini juga potongan awal laporan pembelian (No 8). *Disetujui
  2026-12-09; rincian di `riwayat_harga.md`.*
- **F4. Ekspor ke Excel.** `ekspor`: bot mengirim file Excel barang masuk dan
  stok, mis. untuk pembukuan. *Disetujui 2026-12-09; rincian di
  `ekspor_excel.md`.*

Untuk keamanan data:

- **F5. Uji pemulihan backup.** Backup malam belum pernah dicoba dipulihkan.
  Pulihkan ke database percobaan terpisah (data asli tidak disentuh), dipandu
  di server.
- **F6. Simpan salinan `/opt/aios/docker/postgres/.env`** di tempat aman milik
  Owner (bukan GitHub, bukan chat). File ini tidak ikut backup malam dan
  dibutuhkan untuk memasang ulang database (`docs/operations/isi_server.md`).

- **G1. Peringatan tulisan kurang jelas** (permintaan Owner 2026-12-09): baca
  foto menandai angka atau tanggal yang tidak pasti, dan peringatan salah
  tulis yang umum. Hanya peringatan, tidak menolak. Rincian di
  `sumber_data_pembelian.md`.

Yang juga masih terbuka: No 9 (HPP, berikutnya; menunggu jawaban Owner), lalu
10. Acuan data untuk No 7–9: `sumber_data_pembelian.md`.

### No 6c: perbaikan kecil (dikerjakan 2026-12-09)

Ditemukan saat uji di server; Owner memutuskan dikerjakan nanti, karena
fungsi dasarnya sudah jalan.

- **Peringatan ganda menurut nomor saja.** Peringatan A hanya muncul bila
  nomor **dan** supplier sama. Baca foto bisa membaca nama supplier berbeda
  (mis. "PT. UNIVERSAL JASA" untuk "PT. UNIVERSAL JASA KEMAS"), sehingga
  surat jalan yang sama tidak diberi peringatan. **Selesai:** peringatan
  muncul bila nomor sama dari supplier mana pun, dengan nama suppliernya.
- **Pesan salah yang menyebut barisnya.** Bila coli tidak cocok dengan
  jumlah (mis. 62 coli @ 50 untuk 5.138 lembar), bot hanya menampilkan
  aturan umum. **Selesai:** pesan menyebut barang ke berapa dan hitungannya,
  mis. "barang ke-2: 62 coli @ 50 lembar = 3.100 lembar, padahal jumlahnya
  5.138 lembar".
- **Kecepatan baca foto** (6 sampai 8 menit per foto di server tanpa GPU),
  sudah selesai lewat G.
  Diputuskan Owner 2026-12-09: Hostinger AI Router (Claude Haiku 5.5),
  cadangan otomatis ke AI lokal bila kredit habis atau gagal, paling banyak
  30 foto per hari. Lihat "Baca foto cepat lewat AI Router" di
  `goods_receipt_telegram_v1.md`.
- **"No. Surat Jalan: null" di pratinjau** bila nomor tidak diisi;
  seharusnya "-" seperti Tanggal. **Selesai.**
- Uji K7 (peringatan ganda dengan surat jalan yang sudah tercatat) belum
  terbukti di server, karena butir pertama di atas.

### No 7 dan 9: produk, resep dan HPP

Keputusan Owner (2026-12-06): No 7–10 ditunda; pekerjaan lain didahulukan.
Bila dikerjakan, urutannya **8 → 7 → 9 → 10**: laporan pembelian (8) tidak
butuh produk, sedangkan HPP (9) dan penjualan (10) butuh produk dan resep
(7). Pertanyaan untuk Owner sebelum No 7 dimulai (dijawab 2026-12-10: 1 Owner
dan Admin; 2 bisa lebih dari satu bahan; 3 ukuran dan harga jual; rincian di
`produk_resep.md`):

1. Siapa yang boleh menambah / mengubah produk (usulan: Owner dan Admin)?
2. Satu produk hanya satu jenis lembar, atau bisa lebih (mis. lem, tali)?
3. Data lain per produk (ukuran, harga jual, pelanggan)? Kalau belum perlu:
   nama, bahan dan out saja.

Usulan bentuk: form `Produk baru:` (Nama, Bahan dari daftar stok, Out) dan
perintah `produk` untuk daftar.

- Bahan saat ini adalah **lembaran (sheet) E-flute dan Single Face**. Nanti
  bertambah **B-flute**.
- **Acuan harga** per lembar adalah PO/DO ke pabrik (PT Universal Jasa Kemas)
  yang sudah dikirim Owner.
- Ada dua macam pemotongan: **out 1** dan **out 2**, yaitu satu lembar menjadi
  1 atau 2 potong. Jadi resep produk = lembar mana yang dipakai dan berapa
  out-nya. Contoh: produk 2 out memakai ½ lembar.
- Tahap pertama dibatasi pada kebutuhan itu, supaya cepat berdampak pada
  bisnis.
- Harapan jangka panjang: AI/agent mempelajari data PO, barang masuk, update
  stok dan penjualan, lalu memberi **rekomendasi HPP sebagai estimasi** yang
  menyesuaikan diri secara otomatis. Ini termasuk tahap Intelligence, yang
  harus dinilai tersendiri (lihat
  `docs/core-platform/stage-10.6.1-final-closure/03_HISTORICAL_CHAIN_ROLLBACK_AND_NEXT_ELIGIBILITY.md`).

### No 10: stok barang jadi, pesanan, penjualan (dijawab Owner 2026-12-10)

- Ada **dua stok**: stok **bahan** (lembaran, lem, tali; yang sekarang,
  tetap dihitung lewat sisa bahan, tidak dipotong otomatis dari resep) dan
  stok **barang jadi** (produk siap jual; belum ada, dibuat di No 10).
- Alur: ada **pesanan dulu** (dibuat atau dikirim kemudian) dan ada **jual
  langsung**.
- Pembayaran: **DP** dan **tempo**.
- Pesanan dicatat oleh **Owner, Admin dan Karyawan**; **pembayaran** dicatat
  oleh **Admin** (dan Owner); pesanan **dilihat semua**.
- Pelanggan **wajib** dari daftar pelanggan.
- Harga otomatis dari harga jual produk, **boleh diganti** per pesanan.
- Tempo: **plafon Rp20 juta** dan **paling lama 1–2 bulan**; dua tolok ukur
  itu diperingatkan (tidak ditolak) dan muncul di rekap pagi.
- **Nota / invoice** perlu: sementara dikirim ke **Owner dan Admin saja**,
  tidak langsung ke pelanggan; ke depan bisa langsung ke pelanggan.
- Plafon dihitung **per pelanggan**. Hasil produksi selesai dalam 1–3 hari,
  lalu dicatat setelah jadi. Produksi dicatat oleh semua (Owner, Admin,
  Karyawan). Pada jual langsung, Karyawan boleh mencatat "sudah dibayar
  tunai", dengan pemberitahuan ke Owner (usulan; bisa diubah).
- Stok barang jadi bertambah dari produksi dan beli jadi, berkurang saat
  dikirim. **Update stok** menghitung ulang barang jadi dan bahan dalam satu
  form.
- **HPP nyata tidak dibuat**, karena kondisi produksi tidak pasti. Laba
  memakai HPP perkiraan (No 9). Nanti, bila catatan produksi cukup, bot
  boleh menampilkan perbandingan saja.
- Urutan: 10a stok barang jadi; 10b pesanan, jual langsung, DP, tempo,
  plafon, nota ke Owner dan Admin (stok barang jadi berkurang saat dikirim);
  10c laporan penjualan, piutang, peringatan tempo di rekap pagi, laba dari
  HPP perkiraan.

### Uji ujung ke ujung P-0001 (2026-12-10)

Nota Irfan (transaksi sungguhan, Owner 2026-12-10), semua langkah lulus:
T1 pelanggan Irfan (Daleman) didaftarkan; T2 produk Inner EF Pelangi
(Rp30.000/kodi) dan Inner EF Lea (Rp47.000/kodi); T3 foto nota dengan
caption `baca nota` terbaca benar (40 kodi dan 50 kodi, Total Rp3.550.000;
tulisan "Pea" dicocokkan ke Inner EF Lea, dengan peringatan) lalu disimpan
sebagai P-0001; T4 `pesanan P-0001` menunjukkan sisa bayar dan lewat jatuh
tempo; T5 `nota P-0001 kirim` membuat N-0001; T6 `bayar P-0001 3.550.000
transfer` tercatat lunas; T7 detail akhir lunas.

Temuan untuk dikerjakan (ubah pelanggan dan tanggal: No 10b-5; urutan berikutnya
disetujui Owner 2026-12-10: 10b-5 → 10c → 10b-4):

- **Ubah pelanggan.** Alamat Irfan tersimpan sebagai teks contoh; belum ada
  perintah untuk mengubah data pelanggan.
- **Tanggal nota dan bayar.** Nota N-0001 dan pembayaran tercatat tanggal
  hari ini (10-12), bukan tanggal sebenarnya; perlu cara menulis tanggal
  (misalnya `bayar P-0001 3.550.000 transfer 15-06-2026`).
- **Stok minus.** Stok Inner EF Pelangi -800 pcs dan Inner EF Lea -1.000 pcs
  karena stok belum pernah dicatat; dibetulkan Owner lewat `update stok`
  sesuai hitungan gudang.
- **Pesan contoh terkirim ke bot.** Teks yang bukan perintah masuk sebagai
  input biasa; aman, tidak mengubah data.

### Pemasangan 10b-5, 10c, 10b-4 (2026-12-10)

PR #403–#406 di-merge Owner; perbaikan temuan Codex ikut di dalamnya (hak
UPDATE hanya pada kolom yang diizinkan; cek nama+kota kembar diulang sesudah
UPDATE; jual langsung memindahkan semua nota dan bayar; piutang tanpa batas
2.000 pesanan; laporan bulan ini berhenti di hari ini; rekap memberi
peringatan bila bagian penjualan gagal dibaca; harga dan jumlah di PDF tidak
dipotong).

- U1 backup, U2 kode, U3 migrasi 0027 dan hak akses: lulus.
- U4 `ubah pelanggan Irfan`: alamat diisi, kota Daleman → Mojokerto.
- U5 `ubah tanggal N-1 05-12-2026`, `ubah tanggal bayar P-1 07-12-2026`: lulus.
- U6 tanggal pesanan P-0001 09-06-2026 (salah baca dari foto) → 03-12-2026
  (Owner: kirim biasanya 2 hari sesudah pesan); jatuh tempo 02-01-2027.
- L2 `laporan penjualan` Desember: Rp3.550.000, uang masuk Rp3.550.000, laba
  perkiraan Rp550.000, piutang Rp0. L3 `piutang`: tidak ada. L4 rekap pagi:
  `RECAP OK`, masuk Telegram.
- N2 `nota pdf P-1`: Nota-P-0001.pdf benar (tanggal 03-12-2026, LUNAS, tanpa
  tempo).

Temuan kecil (untuk dikerjakan):

- **Pesan tanggal tidak terbaca** hanya memberi contoh tanggal; Owner lalu
  mengirim tanggalnya saja. Pesan sebaiknya memberi contoh perintah lengkap
  (`ubah tanggal P-1 15-06-2026`).
- **Teks contoh di form pelanggan** "(alamat …, minimal 5 huruf)" membuat
  Owner menulis alamat di dalam tanda kurung; kurung yang membungkus seluruh
  isi sebaiknya dibuang (dengan pemberitahuan), atau teks contoh tanpa kurung.
- **Tanggal di foto nota** (09-06-2026) terbaca salah; baca nota sebaiknya
  memberi peringatan bila tanggal pesanan jauh dari hari ini (lebih dari 30
  hari).

Masih terbuka: stok minus Inner EF Pelangi dan Inner EF Lea (Owner,
`update stok`), N3 kop usaha (menunggu nama dan alamat), uji tombol Ganti PO
(menunggu PO baru). F2 laporan pemakaian bahan selesai dan aktif 2026-12-10.
Tiga temuan kecil di atas ditunda Owner sampai AIOS selesai (2026-12-10);
dikerjakan sebagai penutup AIOS v1 (Owner 2026-12-10: "kita selesaikan aios v1
dulu"), selesai (PR #411), aktif di server 2026-12-11 (uji `ubah tanggal P-1
31-02-2026` lulus: balasan memberi contoh perintah utuh).

Keputusan Owner 2026-12-15: kode keuangan (bukti transfer dan mutasi) dikerjakan di proyek AIOS – Keuangan di Duet, bukan di sesi Claude Code. Tanpa data asli di Duet; pembacaan foto keuangan tetap AI lokal di server (`keuangan.md`, bagian "Tempat kerja kode keuangan").

Bukti transfer dari foto (`keuangan.md`, bagian "Bukti transfer dari foto"; tanpa migrasi): foto berketerangan
`bukti transfer` dibaca AI lokal saja, usulan pemasukan / pengeluaran dengan tombol Ya / Ubah. Dibuat di PR
(menunggu Owner), belum diuji di server. Berikutnya: Q1a/Q1b (pengenal jenis foto, AI lokal untuk foto tanpa
keterangan), lalu Q1c (bukti transfer dari pengenal diteruskan ke pembaca ini).

## Diskusi pondasi dengan Owner (2026-12-20)

Kesimpulan diskusi, disetujui Owner:

1. **Blueprint** (`docs/AIOS_ARCHITECTURE_v1.md`, acuan tertinggi) dan **Roadmap**
   (`docs/AIOS_Roadmap_Frozen.md`, hanya mencatat kemajuan) adalah satu-satunya
   blueprint dan roadmap (dicek di repo, semua branch, dan Google Drive). Owner:
   pengerjaan disesuaikan dengan keduanya dalam hal **urutan**; yang sudah berjalan
   dibiarkan; keputusan tetap di Owner; saran perbaikan boleh ("itu cuma acuan
   kerja saja").
2. **Dokumen pendukung** (`docs/architecture/`): Authority Hierarchy (urutan
   dokumen), Canonical Model (kamus istilah), Layer Architecture (7 lapisan, dijaga
   tes batas impor), Domain Foundation (aturan data untuk kode). Tetap sebagai
   pondasi, tidak ditulis ulang, tidak diperluas tanpa kebutuhan nyata.
   Domain Foundation dipakai **sebagian**: data Pelanggan (catat pelanggan, nama,
   kota, alamat, telepon di pesanan dan nota) dan amplop kejadian di jalur inti
   (Universal Ingestion, Event Engine, AIOS Core). Stok, pembelian, penjualan, dan
   keuangan dibangun langsung di `core/app` dengan aturan di `docs/business` dan
   tes otomatis. Blueprint sendiri tidak menyebut Domain Foundation; Roadmap
   mencatatnya di Foundation (🟡).
3. **API.** Arah keluar (AIOS memakai layanan lain) sudah dipakai: Telegram Bot API
   (bot, rekap pagi, monitoring), Anthropic API/Claude (kalimat dan baca foto; angka
   uang tidak dikirim), Hostinger AI Router (cadangan baca foto), Ollama (AI lokal,
   API di server sendiri). Arah masuk (program lain memakai AIOS) **belum ada**.
   Owner: API dibuat hanya bila benar-benar dibutuhkan; sementara pakai yang ada.
4. **WhatsApp**: dibuat hanya bila Owner membutuhkan. **Mobile app**: ditunda sampai
   AIOS 100%.
5. **AI lokal** (arahan Owner): pakai model lokal yang paling canggih yang cocok
   dengan server, dipasang sesuai kebutuhan. Model lama tetap dipakai bila masih
   sesuai dan memudahkan; dihapus bila sudah tidak sesuai, karena AI terus
   berkembang. Model dipilih lewat uji di server sendiri (ketepatan dan waktu),
   bukan hanya dari berita. Saat ini: `qwen3.5:4b` (kalimat, pengenal jenis foto,
   saran), `qwen2.5vl:7b` (baca foto), `qwen2.5:1.5b-instruct-q4_K_M` (uji Brain
   lama, dicek apakah masih dipakai). Calon pengganti untuk diuji: `qwen3.5:9b` dan
   `gemma4:e4b` (Desember 2026). Ganti model cukup lewat `runtime.env`, tanpa
   mengubah kode. Owner: uji dan penggantian AI lokal dikerjakan **setelah v1
   selesai 100%** (tidak dihitung di Peta AIOS).
6. Owner: "kita selesaikan dulu v1". Yang dikerjakan hanya isi Blueprint v1
   (`AIOS_ARCHITECTURE_v1.md`); hal di luar itu (mis. pembaruan AI lokal) setelah
   v1 selesai 100%. Bagian yang sudah ada dilewati, lalu lanjut ke berikutnya.
7. Pengerjaan selama ini sudah sesuai pondasi. Yang belum sejalan hanya catatan
   dokumen, dibahas berikutnya: Peta AIOS belum memuat semua bagian Roadmap; status
   Roadmap ketinggalan; Blueprint masih menyebut Telegram sebagai antarmuka utama.
   Penyelesaian (Owner 2026-12-20): Peta AIOS dilengkapi (CS3); Roadmap disesuaikan
   dengan kenyataan dan arah v1, termasuk Intelligence dan Foundation (BP1);
   **Blueprint tidak diubah**, tetap tulisan asli Owner sebagai acuan dan pembanding,
   dikunci tes; perbedaan seperti web sebagai antarmuka utama dicatat di
   `kesesuaian_blueprint.md`.

## AIOS v1 – Admin usaha selesai (2026-12-11)

Owner 2026-12-10: "kita selesaikan aios v1 dulu saja". Admin usaha (barang
masuk, stok, supplier, PO, produk dan HPP, penjualan, piutang, laporan, rekap
pagi) selesai dan aktif di server; versi naik dari 0.1.0-alpha ke 0.2.0
(disetujui Owner 2026-12-11: "Setuju 0.2.0") dan
roadmap dicatat (status saja, tanpa scope baru). Aktif di server 2026-12-11:
`/start` menjawab Version : 0.2.0 (perintah yang disalin dari kotak kode
terkirim sebagai teks biasa, jadi ketik `/start` sendiri atau kirim `status`).

Ini baru satu bagian dari AIOS. Yang belum: Otak (Chief of Staff, Penasihat,
Pengarah ke staf ahli, Ingatan, Perencana), staf ahli lain (mis. Keuangan,
Konten), Intelligence, Interfaces dan External Integrations. Langkah berikut
menunggu keputusan Owner. Usulan (2026-12-10): Otak dibangun bertahap, dimulai
dari memahami kalimat biasa dan mengarahkannya ke fitur Admin usaha yang
sudah ada; atau Keuangan lebih dulu.

Keputusan Owner 2026-12-11: langkah berikut **Otak bertahap, khusus Admin
usaha** (O1), setelah itu Keuangan. Hari yang sama Owner membeli kunci API
Anthropic: Claude Haiku 5.5 untuk Otak dan baca foto, AI lokal tetap
cadangan (O1c).

O1 dan O1c selesai 2026-12-11. Langkah berikut sesuai keputusan Owner:
**Keuangan** (K1–K3 disetujui Owner 2026-12-11, K4 dihapus, fokus bisnis; `keuangan.md`). K1-a dompet
dan catatan uang selesai. K1-b impor PDF e-Statement BCA selesai (Owner, 2026-12-12): Januari, Maret, dan
April 2026 diimpor ke dompet BCA lewat bot. Dengan keputusan Owner, bagian Poket Rupiah Menabung tidak dibaca
bot; rekap yang dipakai adalah rekap rekening utama yang pertama (branch `k1b-rekap-pertama`, PR #428).
K2 laporan keuangan per tahun selesai (`laporan keuangan 2026`, PR #431; lain-lain di luar laba, PR #432).
K2 arus kas per tahun (`arus kas 2026`, PR #433, digabung dan aktif di server 2026-12-12): uang masuk dan
keluar usaha; modal dan lain-lain ditampilkan terpisah, mutasi bank hanya pembanding.
Transfer ke supplier yang tidak punya barang masuk (Owner pilih B, 2026-12-12) ditampilkan sebagai baris "perlu dicek"
di laporan; tidak masuk laba, tetapi sudah dikurangkan di arus kas bersih (uang memang sudah keluar). Nilainya
perkiraan: transfer bahan baku dikurangi barang masuk yang ada harganya.
K2 laba rugi per tahun (`laba rugi 2026`): pendapatan, harga pokok, laba kotor, biaya per kategori, dan laba
bersih. Angka laba bersih sama dengan laporan keuangan. Owner only.
Ubah kategori catatan impor BCA (`ubah kategori K-12 listrik`, Owner saja, pilihan B 2026-12-12): kategori diubah
langsung tanpa membatalkan catatan; dijaga trigger di database (migrasi 0030). Catatan ketikan biasa tidak bisa diubah
kategorinya (batal lalu catat ulang).
Perintah `belum dikategorikan` (Owner saja): daftar catatan impor BCA yang masih lain-lain, dengan nomor K-,
supaya nomornya mudah dicari untuk `ubah kategori`. Menampilkan 30 terbaru.
Rekap pagi keuangan (`rekap_harian.md`): bagian keuangan usaha kemarin dan jumlah yang belum dikategorikan.
Berikutnya dalam K2: neraca (perlu saldo aset dan kewajiban yang belum ada di sistem).

Masih terbuka untuk Owner: stok minus Inner EF Pelangi dan Inner EF Lea
(`update stok`), N3 kop usaha (pilihan), uji tombol Ganti PO (menunggu PO
baru).

Keputusan Owner 2026-12-22: "Jangan tanyakan lagi untuk wd8 sebelum saya memintanya, juga wa": WD8 (akun Admin/Karyawan) dan WhatsApp tidak diusulkan atau ditanyakan sampai Owner sendiri memintanya.

Keputusan Owner 2026-12-20: "1 dan 2 menunggu 90%". N3 kop usaha di nota PDF dan WD8 akun
Admin/Karyawan dikerjakan setelah AIOS sekitar 90% selesai.

### Infrastruktur

- **Redis**: belum perlu. Penggunanya sedikit dan PostgreSQL sudah cukup.
- **Monitoring**: perlu, dalam versi sederhana lewat Telegram (no 2).
- **AIOS Stack / Intelligence**: belum. Fitur bisnis didahulukan. Satu-satunya
  pemakaian AI saat ini adalah baca foto surat jalan: lewat AI Router
  (berbayar, kredit di hPanel) dengan cadangan Ollama lokal.

### PR #1

PR #1 (`sprint-18-conversation-engine`) ditutup 2026-12-05 tanpa merge, atas
keputusan Owner. **Branch-nya tetap disimpan**, karena
`CORE_PLATFORM_AUTHORITY_DECISION.md` dan `CORE_PLATFORM_MILESTONE_OPENING.md`
merujuk commit `e6ac77a` di branch itu sebagai bukti sejarah.

## Perapian server Tahap B (2026-12-20)

Pemeriksaan B1 (hanya membaca), hasil di server 2026-12-20:

| Butir | Hasil |
|---|---|
| Kode | commit `c88bc08` (PR #508), layanan `active`, satu poller |
| Migrasi 0001–0036 | semua terpasang kecuali **0032** (hapus pelanggan, `ubah_pelanggan_tanggal.md`) |
| M1b (migrasi 0033–0035) | terpasang |
| Q1 pengenal jenis foto | `AIOS_PHOTO_CLASSIFIER_ENABLED=1` (aktif) |
| Q2 rekomendasi tindakan | saklar `AIOS_PHOTO_RECOMMENDATION_ENABLED` belum ada: kode terpasang, fitur mati |

Yang benar-benar belum terpasang (disetujui Owner 2026-12-20, "1 setuju, 2
setuju"). B2: `BACKUP OK` dan titik kembali dicatat. B3 hasilnya:

1. Migrasi 0032 + `scripts/admin/customer_hide_runtime_role.sql` (langkah H1–H5).
   **Dipasang 2026-12-20**: `ALTER TABLE` ×3, `GRANT`, `active`; uji
   `hapus pelanggan` menampilkan petunjuk (bukan "belum dipasang").
2. Q2: menyalakan `AIOS_PHOTO_RECOMMENDATION_ENABLED=1` (saklar AI, perlu
   persetujuan Owner; `rekomendasi_tindakan.md`). **Menyala 2026-12-20**:
   `Photo recommendation: enabled`; uji R1 (rekomendasi dan pratinjau) dan
   R2 (Batal, tidak ada yang tercatat) lulus.

Tahap B selesai: semua migrasi 0001–0036 terpasang, saklar Q1 dan Q2 menyala.

