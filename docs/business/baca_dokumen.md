# Baca Word dan Excel (Masukan I4) dan 📚 Pengetahuan (Otak O11)

Status: **DK1–DK2 terpasang 2026-12-21** (PR #552; active, `Knowledge: enabled (local AI)`,
PASANG OK); DK2-b (PR #553) dan DK2-c (PR #554) terpasang; **uji Owner lulus**: "ringkas P-1"
menampilkan ringkasan dengan sumber P-1. **DK1–DK3 selesai** (DK3 dengan perbaikan DK3-b dan DK3-c). Owner
memilih "Baca Word/Excel" sesudah CTO selesai.

## Keputusan Owner (2026-12-21)

- Berkas yang dipakai, kata Owner: "Jurnal, literasi, data dll, termasuk semua
  yang ada di atas, agar ai lebih pintar, jika saya sewaktu waktu mengerti
  informasi saya berikan ke ai saya".
- **Semua AI lokal saja.** Isi berkas tidak pernah dikirim ke Claude.
- **Pengetahuan dulu**: simpan berkas sebagai pengetahuan dan bisa ditanya.
  Excel ke pencatatan (Produk, Pesanan/PO, Mutasi bank) menyusul.

## Dasar di pondasi

- Blueprint v1, "Universal Ingestion": semua jenis berkas diterima, file asli
  disimpan dulu. Peta AIOS: I4 "Memahami dokumen Word dan spreadsheet" dan O11
  "Knowledge: pengetahuan usaha yang bisa ditanyakan".
- Dipakai ulang: pembaca PDF yang sudah ada, alur "📎 Berkas ini apa?" di web,
  AI lokal Otak Admin (`answer_local`), hak akses Owner.

## Yang dibuat

### DK1. Terima dan baca Word, Excel, CSV, teks

- Web: tombol **📎 Kirim berkas** menerima foto, PDF, `.docx`, `.xlsx`, `.csv`,
  `.txt`/`.md` (paling besar 20 MB). Berkas Word/Excel/CSV/teks memunculkan
  pilihan **📚 Simpan ke Pengetahuan**; PDF mendapat pilihan yang sama di
  samping pilihan lama.
- Telegram: kirim berkas dengan keterangan `simpan pengetahuan [judul]`, atau
  balas berkas dengan kalimat itu.
- Kode di server mengubah isi menjadi teks tanpa paket baru. Excel: setiap
  lembar, baris dengan judul kolom menjadi "Judul: isi". Rumus dibaca hasilnya
  saja; makro tidak pernah dijalankan. Berkas Word/Excel lama (`.doc`, `.xls`),
  berkata sandi, atau rusak diberi tahu, tidak dibaca paksa.

### DK2. 📚 Pengetahuan dan `tanya:`

- Isi dipotong per bagian (sekitar 1.000 huruf) dan disimpan dengan nomor
  **P-n**. Pencarian kata memakai indeks database (kata awal juga cocok:
  "kardus" menemukan "kardusnya").
- `tanya: <pertanyaan>`: kode mencari bagian yang paling cocok, AI lokal
  menyusun jawaban **hanya dari bagian itu**, selalu dengan sumber
  (P-n, judul, bagian). Tanpa AI lokal, AIOS menampilkan potongan yang cocok.
- Pertanyaan tentang seluruh berkas ("apa isi utama berkas ini?", "ringkas")
  membaca berkas terbaru dari awal; `tanya: ringkas P-n` membaca berkas P-n
  (DK2-b, sesudah uji Owner: jawaban "tidak bisa membacanya").
- Tanpa titik dua juga dikenali (DK2-c, sesudah uji Owner: muncul data lama
  dari Penasihat usaha): `tanya : …`, `tanya ringkas P-1`, `ringkas P-1`,
  `isi P-1`. Pertanyaan "tanya …" lain tanpa titik dua tetap ke Penasihat usaha.
- `pengetahuan` (daftar), `pengetahuan P-n` (lihat),
  `sembunyikan pengetahuan P-n` (disembunyikan, tidak dihapus). Web: halaman
  **📚 Pengetahuan** di bagian Lainnya.
- Hanya Owner. Otak Admin mengenali kalimat biasa untuk perintah ini.

### DK3. Excel/CSV ke pencatatan (dibuat 2026-12-21)

Owner: "Sudah merge 555, lanjut DK3". Tabel dibaca **kode** di server, tidak ke
AI mana pun; hasilnya masuk ke pratinjau yang sama dengan foto/PDF, dan tidak
ada yang tersimpan sebelum **✅ Simpan**.

- Web: Excel/CSV yang dikirim lewat 📎 memunculkan pilihan **🏷️ Daftar produk**,
  **📝 PO**, **🏦 Mutasi bank**, atau **📚 Simpan ke Pengetahuan**. Di halaman
  Produk, PO, dan Keuangan pilihan itu terisi sendiri.
- Telegram: kirim berkas `.xlsx`/`.csv` dengan keterangan `baca produk`,
  `catat po`, atau `impor bank` (atau balas berkasnya dengan kalimat itu).
  Paling besar 5 MB.
- Kolom dikenali dari judulnya:
  - **Produk**: Nama (Nama Barang), Ukuran, out 1 / out 2 / Lembar, Kategori,
    Gramatur. Paling banyak 30 produk per kiriman; lembar dicocokkan ke stok.
  - **PO**: Ukuran dan Jumlah (Dipesan), Gramatur, Harga, Kategori; Supplier,
    Tanggal, No. PO, DP sebagai kolom atau baris "label: isi" di atas tabel.
    Satu PO per berkas.
  - **Mutasi bank**: Tanggal, Keterangan, Debet dan Kredit (atau Jumlah dengan
    DB/CR), Saldo; satu bulan per berkas. Ditolak bila saldo tidak cocok,
    sama seperti e-Statement PDF. Baris PEND (belum dibukukan) tidak ikut.
- Tanggal Excel dan angka Excel dibaca apa adanya; rumus dibaca hasilnya.

## Aturan

- Tidak ada yang tersimpan tanpa perintah Owner (pilihan 📚 atau keterangan).
- Isi berkas tidak ditulis ke catatan server dan tidak dikirim ke Claude.
- Jawaban `tanya:` disertai sumber; Owner diminta memeriksa sumber bila penting.

## Tahapan

| Kode | Isi | Status |
|---|---|---|
| DK1 | Terima dan baca Word/Excel/CSV/teks (web dan Telegram) | selesai 2026-12-21 |
| DK2 | 📚 Pengetahuan, `tanya:` dengan AI lokal dan sumber | selesai 2026-12-21 (uji Owner lulus sesudah DK2-b dan DK2-c) |
| DK2-b | Pertanyaan tentang seluruh berkas dan `P-n` membaca berkas dari awal; Word dengan isian formulir; pesan PDF hasil scan | terpasang 2026-12-21 (PR #553) |
| DK2-c | `tanya` tanpa titik dua dan `ringkas P-n` tidak lagi diambil Penasihat usaha | terpasang 2026-12-21 (PR #554); uji lulus |
| DK3 | Excel/CSV ke pencatatan: Produk, PO, Mutasi bank (pratinjau, ✅ Simpan; kode saja, tanpa AI) | selesai 2026-12-21 (PR #556; uji Owner: Excel dibaca dalam detik oleh kode, tidak ada yang tersimpan tanpa Simpan; Simpan dari Excel sungguhan menunggu ada berkas) |
| DK3-b | Petunjuk AI pembaca foto produk dan nota tanpa nama contoh (uji Owner: foto PO dan foto surat jalan dikirim di halaman 🏷️ Produk, yang selalu membaca foto sebagai daftar produk; terbaca "Banci Batik dll", disalin dari contoh petunjuk). Foto yang bukan daftar produk sekarang dijawab "belum bisa dibaca" dengan arahan ke halaman 📝 PO, 🚚 Barang masuk, atau 🧾 Pesanan | terpasang 2026-12-21 (PR #557; KODE OK, active) |
| DK3-c | Tabel tanpa kolom Ukuran/lembar ditolak sebagai daftar produk; baris Total/Jumlah tidak dianggap barang (uji Owner: Excel surat jalan di 🏷️ Produk menjadi 4 "produk", termasuk "Total"; tidak ada yang tersimpan) | selesai 2026-12-21 (PR #558; uji DK-n lulus: Excel surat jalan ditolak dengan arahan ke 🚚 Barang masuk) |
| DK4 | Ringkasan isi Word oleh AI lokal | usulan |

## Pemasangan

Migrasi `0042_knowledge.up.sql`, hak `scripts/admin/knowledge_runtime_role.sql`,
lalu mulai ulang. Catatan mulai menulis `Knowledge: enabled (local AI)` bila
Otak Admin menyala, atau `enabled (search only, no local AI)`.
