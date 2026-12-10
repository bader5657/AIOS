# Laporan pembelian (rencana No 8)

Disetujui Owner 2026-12-09 ("ok lakukan semua"). Bentuknya boleh meniru
Excel rekap pembelian Owner (`sumber_data_pembelian.md`).

## Tahap 1 (dikerjakan 2026-12-09): dari surat jalan yang dicatat bot

Rincian di bawah adalah **usulan awal**; Owner bisa minta diubah.

| Ketik di Telegram | Hasil |
|---|---|
| `laporan pembelian` | Pembelian **bulan ini** (WIB) |
| `laporan pembelian 11-2026` | Pembelian November 2026 (juga `11/2026`) |

Isi laporan:

- Ringkasan: jumlah surat jalan, jumlah supplier, total rupiah, dan
  naik/turun dibanding bulan lalu.
- **🏭 Per supplier**: jumlah surat jalan dan nilai. Bila daftar supplier
  (No 4) aktif, ejaan berbeda untuk satu supplier dihitung sekali.
- **📦 Per bahan**: jumlah, nilai, harga rata-rata, harga terendah–tertinggi.
  Ukuran yang ditulis terbalik (920x510 = 510x920) dihitung **satu bahan**
  (aturan Owner 2026-12-09); gramatur berbeda tetap bahan berbeda.
- **⚠️ Tanpa harga**: barang yang harganya tidak diisi disebutkan, tidak
  ditebak, dan tidak ikut total (permintaan Owner: peringatan saja).

Aturan:

- Bulan dihitung dari **waktu dicatat** di bot (sama dengan rekap pagi dan
  `ekspor`).
- Surat jalan yang dibatalkan tidak ikut.
- **Hanya Owner dan Admin.**
- Hanya membaca; tidak ada migrasi dan pengaturan baru. Aktif bersama
  barang masuk (journal `Purchase report: enabled`).

Contoh:

```
🧾 Laporan pembelian Desember 2026
3 surat jalan dari 2 supplier, total Rp8.116.000 (naik 35% dari bulan lalu Rp6.000.000).
⚠️ 1 barang tanpa harga, tidak ikut total (lihat di bawah).

🏭 Per supplier
- PT. A: 2 surat jalan, Rp7.366.000
- CV. B: 1 surat jalan, Rp750.000

📦 Per bahan
- SH EF 920x510: 4.000 lembar, Rp7.366.000, rata-rata Rp1.842/lembar (Rp1.829–Rp1.879) (termasuk ditulis SH EF 510x920)
- SH SF 600x1000: 500 lembar, Rp750.000, rata-rata Rp1.500/lembar
- Lem: 2,5 kg, harga belum ada
```

### Pemasangan di server

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| P1 | Ambil kode terbaru, restart `aios` | `KODE OK`; `Purchase report: enabled` di journal |
| P2 | Telegram: `laporan pembelian` | Laporan bulan ini |

Mematikan: kembali ke kode sebelumnya. Tidak ada data yang berubah.

## Tahap 2: PO, harga, sisa pesanan dan DP (disetujui Owner 2026-12-09)

Harapan Owner: **sekali kirim foto**, bot sudah tahu bahannya, harganya dan
kategorinya. Tidak ada daftar pilihan ukuran yang panjang (di Excel Owner
ada 27 ukuran dan 9 gramatur). Harga ada di **PO, nota dan DO**; surat jalan
hanya bukti barang masuk. Bentuk dan rumus mengikuti Excel rekap pembelian
Owner (`sumber_data_pembelian.md`), yang menurut Owner "sudah mendekati yang
diharapkan".

Keputusan Owner 2026-12-09:

1. **Cara mencatat PO**: foto PO dibaca AI, pratinjau, lalu Simpan (sama
   seperti foto surat jalan). Keterangan foto: `catat po`. **DO adalah surat
   jalan** yang sudah dicatat lewat `catat barang masuk` (Owner 2026-12-09),
   jadi tidak ada jalan terpisah untuk DO; surat jalan dicocokkan ke PO di
   8d. Nota menyusul nanti. Tulisan tangan lain di PO, mis. angka dalam
   kurung, diabaikan. Tulisan tangan "po. 02/09/26" di pojok kanan atas
   adalah tanggal, dan juga diabaikan (Owner 2026-12-09): No. PO tidak diisi
   dari tulisan itu, tanggal diambil dari tanggal tercetak.
2. **Siapa**: Owner dan Admin.
3. **Harga dibedakan per supplier**, dan harga **sudah termasuk PPN**.
4. **DP**: cukup dicatat dan diberi peringatan bila tidak sama dengan 50%.
   Pembayaran dan bukti transfer tidak dicatat.
5. **Data lama** dari Excel (88 foto PO, Juli 2025 sampai Oktober 2026) boleh
   dimasukkan ke bot sebagai data awal. Data yang janggal tetap hanya
   peringatan, bukan acuan (keputusan sebelumnya).
6. **Ekspor**: `ekspor` mengirim satu file, susunan dan rumus seperti Excel
   Owner. Bisa juga **hanya data yang diperlukan**, mis. `ekspor stok`
   mengirim Excel berisi stok bahan saja. Lembar barang masuk tanpa kolom
   Harga, Total dan Status (surat jalan yang dibatalkan tidak dimasukkan).
7. Di Telegram cukup **data seperlunya** (mis. `harga 600x1000`); data
   lengkap ada di file Excel.

Bahan dikenali dari **kategori** (EF / SF), **ukuran** (ditulis terbalik =
sama) dan **gramatur**; tidak perlu dipilih dari daftar.

Langkah (satu PR per langkah, urut):

| Kode | Isi |
|---|---|
| 8b | Catat PO dari foto PO (`catat po`): baris PO (kategori, ukuran, gramatur, dipesan, harga/lbr), supplier, tanggal; peringatan tulisan kurang jelas dan harga beda jauh. Harga terakhir per supplier dan bahan menjadi **daftar harga** otomatis; `harga` memakainya. |
| 8c | Masukkan data lama dari Excel Owner (skrip di server; file tidak masuk repo). |
| 8d | Surat jalan dicocokkan ke PO (kategori + ukuran + gramatur, supplier): diterima, sisa, status (Lengkap / Sebagian / Belum diterima). Bila ada beberapa PO yang masih terbuka untuk bahan yang sama, yang dipakai **PO terlama dulu**; pratinjau menyebut PO mana, dan Owner/Admin bisa memilih PO lain dengan tombol. Nilai surat jalan dari harga PO; `laporan pembelian` memakainya. |
| 8e | DP: DP diminta (dari foto) dicatat, peringatan bila tidak 50%. |
| 8f | `ekspor` menjadi satu file terpadu dengan rumus: Riwayat, EF, SF, Rekap, PO, Dokumen (DP), Rekap bulan, Stok. Ekspor sebagian: `ekspor stok`, `ekspor barang masuk`, `ekspor po`, `ekspor harga` (masing-masing satu lembar). Selesai (PR #388); rincian di `ekspor_excel.md`. |

Out per lembar dan potensi pcs/kodi ikut tercatat bila ada di data lama;
resep lengkap tetap No 7.

### 8b: PO dari foto (dikerjakan 2026-12-09)

| Ketik / kirim di Telegram | Hasil |
|---|---|
| Foto PO dengan keterangan `catat po` (atau balas foto dengan `catat po`) | AI membaca foto; bot mengirim form hasil baca dan pratinjau dengan tombol Simpan / Batal |
| `catat po` | Cara mengisi dan form kosong untuk diketik |
| `batal po` | Draft PO dibatalkan |
| `harga` | Daftar harga dari PO: per bahan dan supplier, harga terakhir (per lembar, termasuk PPN) |
| `harga 1175x525` | Harga PO bahan itu; ukuran terbalik dianggap sama |
| `koreksi po` | Daftar PO terbaru dengan tombol; pilih PO yang salah, lalu 🗑 Batalkan PO. PO lama: `koreksi po <No. catatan>` |

Form (hasil baca foto bentuknya sama; boleh disalin, diperbaiki, lalu
dikirim):

```
PO pembelian:
Supplier: PT. Universal Jasa Kemas
Tanggal: 02-09-2026
No. PO:
DP diminta: 19.439.000
Barang:
EF 1175x525 K125/M125/M125; 6.000; 2.882
EF 700x565 K125/M125/M125; 6.000; 1.898
EF 1175x525 WK150/M125/M125; 3.000; 3.496
```

- Supplier dibaca dari kotak transfer ("AN : PT. ..."), supaya sama dengan
  nama di surat jalan.
- Nama bahan disimpan seperti di surat jalan: `SH EF 1175x525 K125/M125/M125`.
- Nomor HP, alamat dan rekening di kertas **tidak** dibaca dan tidak disimpan.
- PO **tidak** mengubah stok; stok tetap dari surat jalan.
- Peringatan (Simpan tetap bisa): DP tidak sama dengan 50% nilai PO (dengan
  selisihnya), harga kosong, harga beda lebih dari 20% dari PO terakhir
  supplier itu, PO kedua dari supplier yang sama di tanggal yang sama,
  tulisan kurang jelas di foto.
- Owner dan Admin; Owner diberi tahu bila Admin menyimpan PO. Karyawan
  ditolak.

Pemasangan di server:

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| O1 | Backup | `BACKUP OK` |
| O2 | Ambil kode terbaru | `KODE OK` |
| O3 | Migrasi 0018 (`docker exec -i aios-postgres psql -U aios -d aios -v ON_ERROR_STOP=1 --single-transaction < /opt/aios-src/migrations/postgres/0018_purchase_orders.up.sql`) | `CREATE TABLE` dan `CREATE INDEX` (masing-masing 3x), `COMMENT`, `REVOKE` |
| O4 | Hak akses: perintah yang sama dengan `scripts/admin/purchase_orders_runtime_role.sql` | `GRANT` (3x) |
| O5 | Tambah `AIOS_PURCHASE_ORDERS_ENABLED=1` ke `runtime.env` (`sudo tee -a`), restart `aios` | `Purchase orders: enabled` di journal |
| O6 | Telegram: `status`, lalu kirim foto PO dengan keterangan `catat po`, Simpan, lalu `harga` | `PO          : aktif`; pratinjau dengan peringatan DP; harga PO tampil |

Mematikan: hapus baris pengaturan, restart. Tabel boleh tetap ada.

### Koreksi PO (disetujui Owner 2026-12-09)

Saat uji di server, PO pertama yang salah baca (harga baris 2 Rp1.848,
seharusnya Rp1.898) ikut tersimpan di samping PO yang sudah dibetulkan. Agar
pesanan tidak terhitung dua kali di 8d, PO yang salah bisa dibatalkan:

- `koreksi po`: 10 PO terbaru, masing-masing satu tombol (tanggal, supplier,
  jumlah barang, nilai). Pilih, periksa, lalu **🗑 Batalkan PO**.
- Owner dan Admin; Owner diberi tahu bila Admin membatalkan.
- PO yang dibatalkan **tetap tersimpan** sebagai riwayat, tetapi tidak
  dihitung lagi di daftar harga, peringatan PO ganda, sisa pesanan dan
  laporan. Stok tidak berubah (PO memang tidak mengubah stok).
- Yang salah dicatat ulang dengan foto atau form `catat po`.

Pemasangan di server (setelah O1–O6):

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| K1 | Backup, lalu ambil kode terbaru | `BACKUP OK`, `KODE OK` |
| K2 | Migrasi 0019 (`docker exec -i aios-postgres psql -U aios -d aios -v ON_ERROR_STOP=1 --single-transaction < /opt/aios-src/migrations/postgres/0019_purchase_order_cancellations.up.sql`) | `CREATE TABLE`, `REVOKE` |
| K3 | Hak akses: perintah yang sama dengan `scripts/admin/purchase_order_cancellations_runtime_role.sql` | `GRANT` |
| K4 | Restart `aios` (tanpa pengaturan baru) | `Purchase orders: enabled` |
| K5 | Telegram: `koreksi po`, pilih PO dengan nilai Rp38.868.000, 🗑 Batalkan PO; lalu `harga 700x565` | PO dibatalkan; harga Rp1.898 |

### 8c: data PO lama dari Excel (dikerjakan 2026-12-09)

Excel Owner ("Rekap Pembelian Bahan") berisi 88 foto PO, Juli 2025 sampai
Oktober 2026. Keputusan (Owner 2026-12-09, "jika anda bisa membuat yang lebih
baik dan canggih buat saja"):

- Satu foto = satu PO. Baris barang dari lembar **Riwayat Foto** (tanggal,
  EF/SF, ukuran, gramatur, jumlah, harga per lembar termasuk PPN); DP diminta
  dari lembar **Dokumen Foto**.
- Supplier semua foto: **PT. UNIVERSAL JASA KEMAS** (email ke Marketing UJK,
  transfer ke PT. Universal Jasa Kemas; dicek di contoh foto 2025 dan 2026).
- Dimasukkan **sesuai Excel**: baris tanpa harga tetap tanpa harga. Catatan
  Excel (DP tulisan beda, harga kurang jelas, dll.) ditampilkan sesudah impor
  untuk dicek; yang salah dibetulkan dengan `koreksi po` lalu `catat po`.
- PO yang **sudah ada di bot** (PO dari supplier yang sama di tanggal yang
  sama, mis. 02-09-2026 yang diketik di Telegram) **dilewati**.
- Dijalankan dua kali aman: tiap foto disimpan sekali
  (`excel-import:FOTO-001`, dst.). PO hasil impor yang dibatalkan tidak
  diimpor lagi.
- Waktu simpan PO impor = pukul 12.00 WIB di tanggal PO, supaya urutan riwayat
  tetap benar.
- File Excel **tidak** masuk repo; tautan, nama file dan kolom lain tidak
  dibaca. Out per lembar dan potensi pcs/kodi belum dimasukkan (No 7).

Skrip: `scripts/admin/import_purchase_orders_excel.py` (library bawaan
Python, menulis lewat `docker exec aios-postgres psql` seperti migrasi).

Pemasangan di server (setelah K1–K5):

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| I1 | Backup, lalu ambil kode terbaru | `BACKUP OK`, `KODE OK` |
| I2 | Pindahkan Excel ke server sebagai `/tmp/po_lama.xlsx`: dengan `scp` dari PC, atau (dipakai 2026-12-09) tempel versi ringkas sebagai teks base64 dalam beberapa bagian, masing-masing dicek `sha256sum -c` | `OK` untuk tiap bagian dan file akhir |
| I3 | Uji coba: `python3 -I /opt/aios-src/scripts/admin/import_purchase_orders_excel.py --supplier "PT. UNIVERSAL JASA KEMAS" /tmp/po_lama.xlsx` | `UJI COBA (belum disimpan)`, 87 PO, 137 baris, FOTO-080 02-09-2026 dilewati |
| I4 | Simpan: perintah yang sama dengan `--apply`, lalu hapus `/tmp/po_lama.xlsx` | `IMPORT OK` |
| I5 | Telegram: `harga 630x550`, `koreksi po` | harga terakhir per gramatur tampil (riwayat maks. 20 PO terbaru per pemasok: `harga 630x550 k150/m125/m125`); daftar PO berisi PO lama |

Hasil di server 2026-12-09: `IMPORT OK`, 87 PO, 137 baris, 31-07-2025 s/d
30-10-2026; FOTO-080 (02-09-2026) dilewati. Sebelum impor, 4 angka di Excel
dibetulkan setelah dicocokkan dengan foto aslinya dan hitungan DP 50%
(disetujui Owner): FOTO-063 harga baris 2, FOTO-019 harga baris 2 yang tadinya
kosong, DP FOTO-022 dan FOTO-010. DP FOTO-012 memang tertulis demikian di
kertas, jadi dibiarkan dan tetap diberi tanda.

### PO lama sudah diterima (disetujui Owner 2026-12-09)

Owner: "itu data lama semua sudah datang". Barang dari semua PO lama (Excel
8c, Juli 2025 sampai Oktober 2026, termasuk PO 02-09-2026 yang diketik di
Telegram) sudah diterima lengkap. Tanpa koreksi, 8d akan menganggap PO itu
masih menunggu barang dan, karena **PO terlama dulu**, surat jalan baru akan
dicocokkan ke PO lama.

- Tiap PO yang masih berlaku dengan tanggal sampai batas yang diberikan
  (`--until`) dicatat di tabel `purchase_order_closures` (migrasi 0020) sebagai
  **sudah diterima sebelum pencatatan** (`received_before_tracking`).
- 8d menghitung PO itu **Lengkap**: tidak dicocokkan ke surat jalan baru dan
  tidak muncul di sisa pesanan.
- PO-nya **tidak diubah**: tetap ada di riwayat, daftar harga, `koreksi po`
  dan laporan. PO yang sudah dibatalkan dan PO tanpa tanggal tidak disentuh.
- PO sesudah batas itu tetap terbuka; uji coba menyebut tanggalnya untuk dicek.
- Dijalankan dua kali aman. Belum ada hak akses bot: 8d yang menambahkannya.

Skrip: `scripts/admin/close_old_purchase_orders.py` (library bawaan Python,
menulis lewat `docker exec aios-postgres psql` seperti migrasi).

Pemasangan di server (setelah I1–I5):

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| L1 | Backup, lalu ambil kode terbaru | `BACKUP OK`, `KODE OK` |
| L2 | Migrasi 0020 (`docker exec -i aios-postgres psql -U aios -d aios -v ON_ERROR_STOP=1 --single-transaction < /opt/aios-src/migrations/postgres/0020_purchase_order_closures.up.sql`) | `CREATE TABLE`, `REVOKE` |
| L3 | Uji coba: `python3 -I /opt/aios-src/scripts/admin/close_old_purchase_orders.py --until 2026-10-31` | `UJI COBA (belum disimpan)`, kira-kira 88 PO (87 dari Excel, 1 dari bot: 02-09-2026; kurang bila ada yang dibatalkan); cek daftar "Tetap terbuka" |
| L4 | Simpan: perintah yang sama dengan `--apply` | `TUTUP OK` |
| L5 | Ulangi L4 | `Ditandai diterima : 0 PO`, `Sudah ditandai` sama dengan jumlah di L4 |

Hasil di server 2026-12-09: L3 dan L4 88 PO (87 dari Excel, 1 dari bot:
02-09-2026), 31-07-2025 s/d 30-10-2026, tidak ada yang tetap terbuka; L5
`Ditandai diterima : 0 PO`, `Sudah ditandai : 88`.


### 8d: surat jalan dicocokkan dengan PO (dikerjakan 2026-12-09)

Keputusan Owner 2026-12-09: "produksi tidak selalu pas, terkadang ada kurang
lebih, biasanya lebih 100-200"; surat jalan tanpa PO tetap disimpan dengan
peringatan.

- Saat surat jalan dicatat (form atau foto), tiap **lembaran** dicocokkan ke
  baris PO dari **supplier yang sama** dengan kategori, ukuran (ditulis
  terbalik = sama) dan gramatur yang sama. Nama supplier dibandingkan tanpa
  PT/CV/UD, titik, spasi dan huruf besar ("PT. UNIVERSAL JASA KEMAS" = "PT
  Universal Jasa Kemas"); dengan daftar supplier, ejaan lain dari supplier yang
  sama juga cocok.
- Bila beberapa PO masih terbuka untuk bahan yang sama, dipakai **PO terlama
  dulu**. PO yang dibatalkan (`koreksi po`) dan PO lama yang sudah ditandai
  diterima (migrasi 0020) tidak pernah dipakai.
- Satu baris surat jalan masuk utuh ke satu baris PO: kelebihan produksi
  dihitung untuk PO itu, bukan awal PO berikutnya.
- Status baris PO:
  - **Lengkap**: datang sama atau lebih dari pesanan (ditulis "lebih X
    lembar"), atau kurang paling banyak **200 lembar** (ditulis "kurang X
    lembar"). Baris yang Lengkap tidak dipakai lagi; surat jalan berikutnya
    masuk ke PO berikutnya.
  - **Sebagian**: kurang lebih dari 200 lembar (ditulis "sisa X lembar").
  - **Belum diterima**: belum ada yang datang.
  Batas 200 lembar ada di `core/app/order_receipts.py` (`TOLERANCE`) dan mudah
  diubah.
- Pratinjau barang masuk menampilkan bagian **📋 Cocok dengan PO** (PO mana,
  pesan, sudah datang, status sesudah surat jalan ini). Lembaran tanpa PO
  diberi peringatan "⚠️ ... tidak ada PO untuk barang ini." dan tetap bisa
  disimpan. Bahan selain lembaran (lem, tinta, dll.) tidak dicocokkan.
- Saat **Simpan**, pencocokan dihitung lagi (bisa saja ada surat jalan lain
  yang tersimpan sesudah pratinjau) dan disimpan di tabel
  `purchase_order_receipts` (migrasi 0021), satu baris per baris surat jalan,
  hanya bisa ditambah.
- Surat jalan yang dibatalkan (`koreksi barang masuk`) tidak dihitung lagi:
  barangnya kembali menjadi sisa PO.
- `sisa po` (Owner/Admin): semua PO yang barangnya belum lengkap, terlama di
  atas, per baris: pesan, datang, status.

Belum di langkah ini (8d lanjutan, menunggu persetujuan Owner): tombol untuk
memilih PO lain di pratinjau, nilai surat jalan dari harga PO, dan
`laporan pembelian` yang memakainya.

Pemasangan di server (setelah L1–L5):

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| D1 | Backup, lalu ambil kode terbaru | `BACKUP OK`, `KODE OK` |
| D2 | Migrasi 0021 (`docker exec -i aios-postgres psql -U aios -d aios -v ON_ERROR_STOP=1 --single-transaction < /opt/aios-src/migrations/postgres/0021_purchase_order_receipts.up.sql`) | `CREATE TABLE`, `CREATE INDEX`, `REVOKE` |
| D3 | Hak akses: perintah yang sama dengan `scripts/admin/purchase_order_receipts_runtime_role.sql` | `GRANT`, `GRANT` |
| D4 | Jalankan ulang bot (`sudo systemctl restart aios`, lalu `systemctl is-active aios`) | `active` |
| D5 | Telegram: `sisa po` | `Semua PO sudah lengkap diterima. 👍` (semua PO lama sudah ditandai di L4) |
| D6 | Telegram: kirim form barang masuk dari supplier itu dengan satu lembaran, lalu tekan **Batal** | Pratinjau memuat "tidak ada PO untuk barang ini"; tidak ada yang tersimpan |

Hasil di server 2026-12-10: D1–D6 lulus. `sisa po` menjawab "Semua PO sudah
lengkap diterima" (semua PO lama ditandai di L4); pratinjau surat jalan uji
(dibatalkan, tidak disimpan) memberi peringatan "tidak ada PO untuk barang ini".

Perbaikan sesudah pemasangan (PR #382, temuan Codex, aktif 2026-12-10): nama
seperti tercetak di surat jalan ("Sheet E Flute 700x565 K125/M125/M125",
"Single Face" = SF, gramatur "WK 150/M125") ikut dicocokkan, dan `sisa po` serta
pencocokan tidak lagi dibatasi 2.000 baris (PO yang sudah lengkap dilewati).
Uji pratinjau "Sheet E Flute ..." memberi peringatan "tidak ada PO", tanda
lembaran dikenali.

### Nama lembaran seragam di stok (disetujui Owner 2026-12-10)

Stok dicatat per nama bahan. "SH EF 700x565 K125/M125/M125" dan "Sheet E Flute
700x565 K125/M125/M125" dulu menjadi dua baris stok walaupun barangnya sama.
Sekarang setiap lembaran (kategori EF/SF, ukuran, gramatur) disimpan dengan satu
nama:

- Bila lembaran yang sama sudah ada di stok (ukuran boleh terbalik), dipakai nama
  yang sudah ada itu; bila ada lebih dari satu, yang berawalan "SH" dulu, lalu yang
  stoknya paling banyak.
- Bila belum ada, namanya "SH EF 700x565 K125/M125/M125" (ukuran seperti
  tertulis, gramatur tanpa spasi).
- Pratinjau menulis `[tertulis: "..."]` bila nama diubah. Tulisan asli surat jalan
  tetap disimpan di baris surat jalan (`candidate_material_description`).
- Bahan selain lembaran (lem, tinta, dll.) tidak diubah.

Stok lama yang sudah terpecah dua nama tidak digabung otomatis. Surat jalan baru
masuk ke nama "SH ..." bila ada.

Pemasangan: tanpa migrasi. Ambil kode terbaru, lalu jalankan ulang bot.

Hasil di server 2026-12-10: pratinjau "Sheet E Flute 700x565 K125/M125/M125"
menulis "SH EF 700x565 K125/M125/M125" dengan `[tertulis: ...]` (uji dibatalkan,
tidak disimpan).

### 8d lanjutan: pilih PO lain dan nilai dari harga PO (disetujui Owner 2026-12-10)

- Bila surat jalan cocok dengan PO, pratinjau punya tombol **🔁 Ganti PO**. Tombol
  itu menampilkan, per lembaran, semua PO yang masih menunggu barang untuk bahan
  itu (✅ = yang dipakai sekarang) dan pilihan **Tanpa PO**. Setelah memilih,
  pratinjau baru dikirim dengan PO pilihan; tombol Simpan di pratinjau lama juga
  tetap memakai pilihan itu.
- Pilihan disimpan di draft (berlaku 10 menit seperti draft). Saat Simpan, PO
  pilihan dipakai walaupun barisnya sudah Lengkap; PO yang sudah tidak menunggu
  barang lagi (dibatalkan, ditutup, atau lengkap semua) kembali ke PO terlama.
- **Nilai dari harga PO**: lembaran yang di surat jalan **tanpa harga** memakai
  harga baris PO-nya. Pratinjau menulis "· harga PO Rp1.898" dan "💰 Nilai dari
  harga PO". Harga itu disimpan di baris surat jalan, jadi `harga`, `laporan
  pembelian` dan `ekspor` ikut memakainya.
- Harga yang ditulis di surat jalan tetap dipakai; bila beda dari harga PO ada
  peringatan "harga Rp…, di PO Rp…".

Pemasangan: tanpa migrasi. Ambil kode terbaru, lalu jalankan ulang bot.

Perbaikan dari temuan Codex (PR #389, tanpa migrasi): lembaran yang sama
ditulis dua arah di satu surat jalan baru mendapat satu nama; nama tertulis
yang panjang tidak lagi membuat form yang benar ditolak "terlalu besar";
tombol PO memakai nomor PO lengkap (tidak bisa tertukar); bila lembaran lebih
banyak dari tombol, ada tombol **➡️ Lembaran berikutnya**. Temuan "PO yang
sudah Lengkap masih bisa dipilih" tidak diubah: itu disengaja (Owner yang
memilih).

Temuan Codex atas PR #389 (PR #391): pratinjau menampilkan paling banyak 40
huruf dari nama tertulis (dihitung setelah tanda khusus ditulis, mis. `\"`), supaya 20 barang dengan nama panjang tetap muat
satu pesan Telegram (teks lengkap tetap tersimpan). Tidak diubah: PO ke-39
untuk satu lembaran yang sama (tidak realistis; pratinjau menyebut PO yang
tidak muat), dan pilihan PO lama di draft saat pemasangan (belum pernah ada:
semua PO lama sudah ditutup).
