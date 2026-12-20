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
- Persen = baris berstatus `selesai` dibagi semua baris. Semua baris sama
  bobotnya. Baris `berjalan` belum dihitung.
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
(menunggu keputusan Owner), `ditunda` (sampai AIOS sekitar 90%), `belum`.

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
| A8 | Admin usaha | Kop usaha di nota PDF (N3) | ditunda |
| K1 | Keuangan | Dompet dan catatan uang | selesai |
| K2 | Keuangan | Impor mutasi bank dari PDF | selesai |
| K3 | Keuangan | Laporan keuangan, arus kas, laba rugi, neraca | selesai |
| K4 | Keuangan | Utang supplier dan pinjaman bank | selesai |
| K5 | Keuangan | Penasihat keuangan dan saran bulanan | selesai |
| O1 | Otak | Kalimat biasa menjadi perintah | selesai |
| O2 | Otak | Specialist Router (satu pintu untuk teks, foto, mutasi) | selesai |
| O3 | Otak | Pengenal jenis foto dan rekomendasi tindakan | selesai |
| O4 | Otak | Ingatan dan Arahan Owner | selesai |
| O5 | Otak | Penasihat usaha | selesai |
| O6 | Otak | Pengarah: Kerja hari ini | selesai |
| O7 | Otak | Chief of Staff: Peta AIOS | selesai |
| O8 | Otak | Chief of Staff: laporan mingguan ke Telegram | selesai |
| O9 | Otak | Perencana (Planner) | belum |
| O10 | Otak | AI lokal ke model terbaru yang cocok, diuji di server (arahan Owner 2026-12-20) | berikutnya |
| W1 | Web | Masuk, menu, tabel, isian, ubah dan hapus | selesai |
| W2 | Web | Grafik, Excel, riwayat, tampilan HP | selesai |
| W3 | Web | Akun Admin dan Karyawan (WD8) | ditunda |
| S1 | Staf ahli | Pembuat Konten | belum |
| S2 | Staf ahli | Creative | belum |
| S3 | Staf ahli | Digital Asset Generator | belum |
| S4 | Staf ahli | CTO | belum |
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
