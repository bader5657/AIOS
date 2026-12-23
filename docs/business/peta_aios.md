# Peta AIOS (Chief of Staff)

Status: dibuat 2026-12-20 (CS1). Owner 2026-12-20: "Chief of Staff dulu".
Dasar: `docs/AIOS_ARCHITECTURE_v1.md` ("Chief of Staff: menjaga visi, roadmap,
prioritas, backlog, mencegah proyek melebar tanpa alasan") dan keputusan Owner
2026-12-17 nomor 6 di `orkestrator.md` (Chief of Staff dibuat setelah Admin
usaha dan Keuangan stabil).

## Apa ini

Daftar semua bagian AIOS beserta statusnya. **Tabel di bawah dibaca langsung
oleh program** (`core/app/chief_of_staff.py`), sama seperti 🧭 Arahan Owner:

- Web, hanya Owner: halaman **🗺️ Peta AIOS** menampilkan persen selesai,
  pekerjaan yang sedang berjalan, berikutnya, yang menunggu keputusan Owner,
  dan yang ditunda sampai AIOS sekitar 90%.
- 🏠 Ringkasan (Owner): satu baris "AIOS xx% selesai (target 90%)".
- Telegram (CS2): setiap Senin, rekap pagi 08.00 ditambah satu pesan "🗺️ Peta AIOS
  (laporan Senin)": persen, yang sedang dikerjakan, berikutnya, menunggu
  keputusan Owner, dan jumlah yang ditunda (namanya disebut bila sudah 90%).
- Persen = baris berstatus `selesai` dibagi semua baris kecuali `nanti`. Semua
  baris sama bobotnya. Baris `berjalan` belum dihitung.
- Bila persen sudah 90 atau lebih, halaman menyebut bahwa pekerjaan yang
  ditunda sudah boleh dikerjakan (keputusan Owner 2026-12-20: "1 dan 2
  menunggu 90%").
- Hanya Owner yang menentukan isi daftar ini. Bagian baru, ganti nama, atau
  hapus baris lewat PR seperti biasa. Tidak ada migrasi database, tidak ada
  angka uang, tidak memakai AI.
- Usulan baru yang belum ada di daftar dicatat dulu sebagai baris `belum`,
  baru dikerjakan setelah Owner setuju. Inilah cara Chief of Staff mencegah
  proyek melebar.

Status yang dipakai: `selesai`, `berjalan`, `berikutnya`, `menunggu`
(menunggu keputusan Owner), `ditunda` (sampai AIOS sekitar 90%), `belum`,
`nanti` (bila dibutuhkan atau setelah v1 100%; ditampilkan tetapi **tidak
dihitung** dalam persen).

Isi daftar mengikuti Blueprint v1 (`AIOS_ARCHITECTURE_v1.md`) dan Roadmap
(`AIOS_Roadmap_Frozen.md`), dilengkapi 2026-12-20 atas permintaan Owner ("agar
lebih jelas dan terarah"). Urutan pengerjaan mengikuti Blueprint ("Short-Term
Priorities": Admin, Content Production System, Digital Asset Generator, Creative
Agent); keputusan tetap di Owner. "Long-Term Direction" di Blueprint (banyak
bisnis, website, ratusan specialist) adalah arah jangka panjang, bukan isi v1.

Voice (Owner 2026-12-20): hanya satu arah. Owner memberi perintah lewat suara,
AIOS menjawab dengan tulisan seperti biasa. Karena itu antarmuka Voice dan
"memahami pesan suara" di Universal Ingestion menjadi satu baris (I3).

## Daftar bagian

| Kode | Bagian | Pekerjaan | Status |
|---|---|---|---|
| A1 | Admin usaha | Barang masuk dan baca foto surat jalan | selesai |
| A2 | Admin usaha | Stok bahan, sisa bahan, koreksi, stok menipis | selesai |
| A3 | Admin usaha | Supplier, PO, laporan pembelian, riwayat harga | selesai |
| A4 | Admin usaha | Produk, resep, HPP perkiraan | selesai |
| A5 | Admin usaha | Stok barang jadi, produksi, beli jadi | selesai |
| A6 | Admin usaha | Pesanan, nota penjualan, pembayaran, piutang | selesai |
| A7 | Admin usaha | Laporan penjualan, pemakaian bahan, ekspor Excel, rekap pagi | selesai |
| A8 | Admin usaha | Kop usaha di nota PDF (N3) | selesai |
| K1 | Keuangan | Dompet dan catatan uang | selesai |
| K2 | Keuangan | Impor mutasi bank dari PDF | selesai |
| K3 | Keuangan | Laporan keuangan, arus kas, laba rugi, neraca | selesai |
| K4 | Keuangan | Utang supplier dan pinjaman bank | selesai |
| K5 | Keuangan | Penasihat keuangan dan saran bulanan | selesai |
| O1 | Otak | Kalimat biasa menjadi perintah | selesai |
| O2 | Otak | Specialist Router (satu pintu untuk teks, foto, mutasi) | selesai |
| O3 | Otak | Pengenal jenis foto dan rekomendasi tindakan | selesai |
| O4 | Otak | Ingatan (AIOS Memory) dan Arahan Owner | selesai |
| O5 | Otak | Penasihat usaha (Advisor, dari data usaha) | selesai |
| O6 | Otak | Pengarah: Kerja hari ini | selesai |
| O7 | Otak | Chief of Staff: Peta AIOS | selesai |
| O8 | Otak | Chief of Staff: laporan mingguan ke Telegram | selesai |
| O9 | Otak | Perencana (Planner) | selesai |
| O10 | Otak | Decision Engine: aturan kapan AIOS bertindak sendiri dan kapan bertanya | selesai |
| O11 | Otak | Knowledge: pengetahuan usaha (cara kerja, aturan, dokumen) yang bisa ditanyakan | selesai |
| O12 | Otak | Advisor: diskusi umum, strategi, produktivitas, evaluasi keputusan | selesai |
| I1 | Masukan | Terima dan simpan semua jenis (teks, foto, suara, video, PDF, dokumen, spreadsheet, link) | selesai |
| I2 | Masukan | Memahami teks, foto, dan PDF | selesai |
| I3 | Masukan | Perintah lewat suara (Voice): pesan suara dipahami seperti perintah ketik; satu arah, jawaban tetap tulisan; I3-b 🎤 di samping kolom isian (selesai 2026-12-23) | selesai |
| I4 | Masukan | Memahami dokumen Word dan spreadsheet | selesai |
| I5 | Masukan | Memahami link web dan YouTube | selesai |
| I6 | Masukan | Memahami video | selesai |
| W1 | Antarmuka | Web: masuk, menu, tabel, isian, ubah dan hapus | selesai |
| W2 | Antarmuka | Web: grafik, Excel, riwayat, tampilan HP | selesai |
| W3 | Antarmuka | Web: akun Admin dan Karyawan (WD8; Owner 2026-12-22: jangan ditanyakan lagi sebelum Owner memintanya) | ditunda |
| W4 | Antarmuka | Telegram untuk laporan | selesai |
| W6 | Antarmuka | WhatsApp (bila dibutuhkan Owner; Owner 2026-12-22: jangan ditanyakan sebelum Owner memintanya) | nanti |
| W7 | Antarmuka | API: pintu untuk program lain (bila benar-benar dibutuhkan) | nanti |
| W8 | Antarmuka | Mobile app (setelah v1 100%) | nanti |
| S1 | Staf ahli | Pembuat Konten (Content Production System); KT4 kirim ke antrean Buffer selesai 2026-12-23 | selesai |
| S2 | Staf ahli | Digital Asset Generator | selesai |
| S3 | Staf ahli | Creative Agent | selesai |
| S4 | Staf ahli | CTO (`cto.md`): CT1 halaman 🛠️ Teknis, CT2 laporan Senin, CT3 cek sesudah pasang | selesai |
| S5 | Staf ahli | AIOS Media: 2 kanal YouTube di luar usaha, video panjang dipotong ke media sosial lain (`media_youtube.md`) | nanti |
| L1 | Intelligence | Lapisan Intelligence: 🔎 Analisa usaha L1-a–d (`analisa_usaha.md`; Owner 2026-12-22: "dibuatkan saja dulu"; L1-a–f) | selesai |
| X1 | Integrasi luar | Layanan luar yang dipakai: Telegram, Claude, AI Router | selesai |
| X2 | Integrasi luar | Bank, marketplace, Google (bila dibutuhkan) | nanti |
| F1 | Fondasi | Core Platform, Domain Foundation Pelanggan, dan jalur inti | selesai |
| F2 | Fondasi | Domain Foundation untuk bagian lain, Repository, Storage, Validation (Roadmap; bila dibutuhkan) | nanti |
| B1 | Keamanan | Backup malam, uji pemulihan, monitoring | selesai |

## Bila berkas tidak terbaca

Halaman menampilkan "Peta AIOS belum terbaca" dan bagian lain AIOS tetap
berjalan. Log server mencatat `AIOS map unavailable`.

## Uji coba (setelah dipasang)

1. CS1: web, masuk sebagai Owner. 🏠 Ringkasan menampilkan "AIOS … selesai
   (target 90%)". Menu **🗺️ Peta AIOS** menampilkan persen dan daftar per
   bagian.
2. CS2: Senin pagi setelah pukul 08.00, rekap pagi di Telegram diikuti pesan
   "🗺️ Peta AIOS (laporan Senin)".
