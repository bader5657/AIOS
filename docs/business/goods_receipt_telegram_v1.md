# Barang masuk lewat Telegram (v1)

Status: **aktif di produksi** sejak 2026-12-05, baik form ketikan maupun baca
foto. Sudah diuji dengan dua surat jalan asli (SJ-26070256 dan SJ-26120861).

## Keputusan Owner (2026-12-05)

Dijawab Owner dalam percakapan, atas empat pertanyaan pilihan:

1. **Prosedur: cara sederhana.** Sama seperti fitur pelanggan: rencana,
   tes otomatis, persetujuan Owner, lalu pemasangan langkah demi langkah dengan
   backup. Untuk kemampuan ini, keputusan ini **menggantikan** rantai
   persetujuan Stage 0.33C (Step 4–7, P4S7, rekonsiliasi baseline runtime) di
   `docs/intelligence/`. Persetujuan lama sudah kedaluwarsa
   (2026-09-26), dan acuan runtime-nya sudah usang setelah server dibersihkan
   pada 2026-12-05. Kode kandidat/posting lama dan role database-nya
   (`aios_material_receipt_candidate_*`, `aios_material_inventory_posting_*`)
   tidak diubah dan tetap tidak aktif.
2. **Harga dicatat.** Harga per satuan dan total per baris, dalam rupiah bulat.
3. **Daftar bahan otomatis.** Bahan yang belum ada ditandai `[bahan baru]` di
   pratinjau dan ditambahkan ke daftar saat Simpan.
4. **Stok langsung bertambah.** Satu tombol Simpan mencatat surat jalan dan
   menambah stok dalam satu transaksi.

## Cara pakai (chat pribadi Owner dengan bot)

| Ketik | Hasil |
|---|---|
| `catat barang masuk` | Petunjuk dan form kosong |
| form yang sudah diisi | Pratinjau dengan tombol **Simpan** / **Batal** |
| `stok` | Daftar stok semua bahan |
| `batal barang` | Membatalkan draft yang sedang menunggu |
| `barang masuk` | Sama dengan `catat barang masuk` |
| foto + keterangan `barang masuk` | Foto surat jalan dibaca AI menjadi form |

Form:

```
Masukkan barang masuk:

Supplier: Pabrik Sheet
No. Surat Jalan: SJ-01
Tanggal: 01-09-2025
Barang:
Sheet E Flute 720x565 K150/M125/M125; 3.000 lbr; 1.663
Single Face 585x525 M125/M125; 6000 lbr; 729
Lem Pelangi; 200 kg; 31.000; 40 coli
```

Menyalin dari surat jalan pabrik sheet (nama ditulis persis seperti di surat
jalan; harga diambil dari PO):

```
Supplier: Pabrik Sheet
No. Surat Jalan: SJ-26093454
Tanggal: 19-09-2026
Barang:
SH EF 700x565 K125/M125/M125; 6,072 Lbr; 1.936; 121 coli @ 50
SH EF 700x565 K125/M125/M125; 10,500 Lbr; 1.936; 210 coli @ 50
```

- `6,072 Lbr` dibaca 6.072 lembar (koma ribuan seperti cetakan surat jalan).
  Untuk kg, koma tetap desimal: `1,5 kg` = satu setengah kg.
- `121 coli @ 50` artinya 121 coli isi 50; sisanya (22 lembar) dicatat sebagai
  satu coli kecil, sama seperti "(1 coly @ 22 Lbr)" di surat jalan. Coli yang
  isinya sama cukup ditulis `40 coli`.
- Satu bahan boleh muncul di beberapa baris (misalnya dari dua PO); stoknya
  dijumlahkan.

Baris barang: `nama; jumlah satuan; harga per satuan; jumlah coli`. Harga, coli,
No. Surat Jalan dan Tanggal boleh kosong. Satuan: kg, lembar, pcs, roll, pack.
Pemisah `|` juga diterima. Maksimal 20 barang per surat jalan.

Nama bahan sebaiknya selalu ditulis dengan pola yang sama:
`jenis ukuran gramatur`, misalnya `Sheet E Flute 720x565 K150/M125/M125`.
Bot otomatis merapikan `720 x 565` atau `720X565` menjadi `720x565` dan
`K150 / M125` menjadi `K150/M125`, sehingga tetap dihitung sebagai bahan yang
sama. Urutan ukuran tidak ditukar: `920x510` dan `510x920` dianggap dua bahan.
Ukuran yang sama dengan gramatur berbeda juga dua bahan.

## Baca foto surat jalan (AI lokal)

Keputusan Owner (2026-12-05): foto surat jalan dibaca AI, karena Owner memilih
memotret daripada mengetik. Keputusan Owner (2026-12-04, sesudahnya): tanpa
layanan berbayar, jadi AI dijalankan sendiri di server (Ollama, model gratis
`qwen2.5vl:7b`), tanpa kunci API dan tanpa login.

- Kirim **foto** surat jalan dengan keterangan (caption) `barang masuk`, atau
  balas (reply) foto yang sudah terkirim dengan `barang masuk`. Gambar yang
  dikirim sebagai **file** (JPG/PNG) juga dibaca. Format lain (HEIC, PDF)
  dijawab dengan pesan agar dikirim sebagai foto.
- Gambar diputar sesuai orientasi kamera lalu diperkecil menjadi paling besar
  1600 piksel, karena gambar 4000 piksel jauh lebih lambat di CPU.
- Bot mengirim foto ke Ollama di server yang sama (`127.0.0.1:11434`), lalu
  menampilkan **form yang sudah terisi** dan pratinjau dengan tombol
  Simpan/Batal. Di produksi (4 CPU tanpa kartu grafis), satu foto butuh 4–6
  menit; uji di server dengan foto lebih kecil butuh 40 detik sampai 2 menit.
  Bot memberi tahu bahwa prosesnya bisa sampai 10 menit. Foto dibaca satu per
  satu, di jalur terpisah, jadi form ketikan tidak ikut tertunda.
- Hasil uji produksi: jumlah, coli dan nama barang terbaca tepat. **Tanggal**
  sekali salah terbaca, dan **nama supplier** sekali terpotong. Keduanya
  dibetulkan Owner lewat perintah database, karena koreksi lewat bot belum
  ada (lihat `rencana_pengembangan.md` no 6).
- AI hanya **menyalin tulisan** (jumlah seperti `3,138 Lbr`, catatan coli
  seperti `(62 coly @ 50 Lbr)`, tanggal seperti `02 Jul 2026`). Angka dan
  tanggal dibaca oleh program dengan aturan yang sama seperti form ketikan. Uji
  dengan surat jalan asli menunjukkan model yang diminta langsung memberi angka
  malah menghitung sendiri (62 x 50 = 6.200, padahal tercetak 3.138).
- Model lokal masih bisa salah, terutama **tanggal**. Form itu melewati
  pemeriksaan yang sama seperti form ketikan, dan stok baru bertambah setelah
  Owner menekan Simpan. Kalau ada yang salah, atau harga ingin ditambahkan,
  salin form, perbaiki, lalu kirim ulang. Draft baru menggantikan draft dari
  foto.
- Harga tidak tercetak di surat jalan, jadi hasil bacaan tidak memuat harga.
- Pemeriksaan Owner dilakukan **sebelum** foto diunduh atau dibaca; orang lain
  tidak bisa memakai AI.
- Foto tanpa keterangan `barang masuk` tetap masuk arsip seperti biasa.
- Data: dengan AI lokal saja, foto tidak keluar dari server (dengan AI Router,
  lihat di bawah). Bot menolak alamat Ollama yang bukan lokal/privat.
- Pengaturan di `runtime.env`: `AIOS_GOODS_RECEIPT_PHOTO_ENABLED=1` (wajib),
  `AIOS_GOODS_RECEIPT_PHOTO_OLLAMA_URL` (bawaan `http://127.0.0.1:11434`),
  `AIOS_GOODS_RECEIPT_PHOTO_MODEL` (bawaan `qwen2.5vl:7b`).

Aktivasi: `goods_receipt_photo_activation_runbook.md`.

### Baca foto cepat lewat AI Router (2026-12-09)

Keputusan Owner (2026-12-09): baca foto memakai **Hostinger AI Router**
(model Claude), karena AI lokal butuh 6 sampai 8 menit per foto. Keputusan ini
mengganti keputusan 2026-12-04 (tanpa layanan berbayar). Foto surat jalan
dikirim keluar server ke Hostinger dan Anthropic.

- Urutan: foto dibaca dulu lewat AI Router (model `claude-haiku-5.5`,
  biasanya kurang dari 1 menit). Kalau gagal, foto **otomatis** dibaca AI
  lokal (Ollama) seperti sebelumnya, dan pengirim mendapat pesan
  "Pembaca foto cepat sedang tidak tersedia, foto dibaca AI lokal; bisa sampai
  10 menit." Gagal berarti: kredit habis, kunci salah, internet putus,
  lebih dari 90 detik, jawaban tidak lengkap, atau batas harian tercapai.
- Hemat kredit: model termurah yang bisa membaca gambar, **satu kali coba**
  per foto (tanpa ulang), jawaban dibatasi 3.000 token, gambar diperkecil
  1600 piksel, dan paling banyak **30 foto per hari** lewat AI Router.
  Perkiraan biaya sekitar 0,07 kredit per foto. Hitungan harian mulai dari nol
  lagi setiap hari (WIB) dan juga setelah bot di-restart.
- Owner diberi tahu **paling banyak sekali sehari** bila AI Router menolak
  (kemungkinan kredit habis atau kunci salah), dan sekali sehari bila batas
  harian tercapai. Internet putus atau terlalu lama tidak dikirim ke Owner;
  cukup pesan ke pengirim.
- Setelah kredit diisi ulang, foto berikutnya otomatis kembali lewat AI
  Router, tanpa restart.
- AI lokal (`aios-ollama`) tetap dipasang dan tetap dipantau health check,
  karena dia cadangannya.
- Hasil bacaan tetap hanya form yang harus diperiksa dan ditekan Simpan oleh
  pengguna; aturan baca angka, coli dan tanggal sama seperti di atas.
- Pengaturan di `runtime.env`: `AIOS_AI_ROUTER_API_KEY` (kunci dari hPanel;
  tanpa baris ini hanya AI lokal yang dipakai), `AIOS_AI_ROUTER_MODEL`
  (bawaan `claude-haiku-5.5`), `AIOS_AI_ROUTER_DAILY_LIMIT` (bawaan 30; `0`
  berarti tidak memakai AI Router).
- Journal: `Goods photo reading: enabled (AI Router first, local fallback)`;
  tiap foto menulis `Goods photo: read with AI Router` atau
  `Goods photo: AI Router unavailable (<kode>), reading with local AI`.
  Kunci, foto dan isi jawaban tidak pernah ditulis ke journal.
- `status` menampilkan `Baca foto   : aktif (AI Router, cadangan AI lokal)`.

### Claude langsung (kunci Anthropic, 2026-12-11)

Owner 2026-12-11 membeli kunci API Anthropic dan memilih Claude Haiku 5.5
untuk Otak dan baca foto.

- Bila `runtime.env` berisi `AIOS_ANTHROPIC_API_KEY`, foto (surat jalan, PO,
  nota penjualan) dibaca langsung oleh Claude lewat API Anthropic,
  menggantikan tempat AI Router. Kunci AI Router boleh tetap ada, tetapi
  tidak dipakai selama kunci Anthropic ada.
- Cadangan tetap AI lokal (`qwen2.5vl:7b`), dengan aturan yang sama: gagal
  atau ditolak → dibaca AI lokal; Owner diberi tahu sekali sehari bila Claude
  menolak (kode, mis. kredit habis; isi ulang di Claude Console,
  platform.claude.com) atau batas harian tercapai. Pemberitahuan ini juga
  dikirim saat foto PO dan nota penjualan gagal dibaca Claude atau AI Router
  (temuan Codex #418).
- Pengaturan: `AIOS_ANTHROPIC_MODEL` (bawaan `claude-haiku-5-5`),
  `AIOS_ANTHROPIC_DAILY_LIMIT` (bawaan 30 foto per hari; `0` berarti tidak
  memakai Claude untuk foto).
- Satu percobaan ulang otomatis bila koneksi putus, menunggu paling lama 2
  menit per foto.
- Journal: `Goods photo reading: enabled (Claude first, local fallback)`,
  `Goods photo: read with Claude` atau `Goods photo: Claude unavailable
  (<kode>), reading with local AI`. `status`: `Baca foto   : aktif (Claude,
  cadangan AI lokal)`.
- Foto keluar dari server ke Anthropic; nomor telepon, alamat dan rekening di
  foto tetap tidak dibaca dan tidak disimpan.

### Tulisan kurang jelas (G1, 2026-12-09)

Permintaan Owner: bila tulisan di foto kurang jelas, yang bertugas (Owner,
Admin atau Karyawan yang mengirim foto) **diingatkan**, tidak ditolak. AI
diminta menulis catatan singkat untuk angka atau tanggal yang tidak pasti
(paling banyak 5). Catatan itu tampil di hasil baca, mis.:

```
Perhatian: Kurang jelas di foto: jumlah baris 2: 3,138 atau 3,188. Cocokkan dengan kertasnya.
```

Catatan tidak pernah masuk ke form; angka di form tetap hasil bacaan yang
harus diperiksa. Bila Admin / Karyawan menyimpan, Owner tetap mendapat
pemberitahuan seperti biasa. AI lokal boleh tidak mengisi catatan ini.

## Aturan

- Owner aktif (`business_owner`) dan, sejak tahap 3b sistem peran, Admin /
  Karyawan aktif (`business_members`), di chat pribadi; pesan terusan ditolak.
  Setiap orang punya draft sendiri. Simpan dari Admin / Karyawan langsung
  tersimpan, dan Owner menerima pemberitahuan (`sistem_peran.md`).
- Pratinjau berlaku 10 menit; draft baru atau `batal barang` membatalkan draft lama.
- Simpan dua kali (atau tombol ditekan dua kali) hanya mencatat sekali.
- Satu transaksi: `material_receipts` (status `POSTED`), `material_receipt_items`
  (dengan harga), satu `inventory_movements` `RECEIPT` per baris dengan saldo
  sebelum/sesudah, dan `material_stock`. Gagal di tengah berarti tidak ada yang
  tersimpan.
- Nama bahan dicocokkan tanpa membedakan huruf besar/kecil dan spasi ganda,
  per satuan: "Lem Pelangi (kg)" dan "Lem Pelangi (pcs)" adalah dua bahan.
- Role runtime `aios_goods_receipt_runtime`
  (`scripts/admin/goods_receipt_runtime_role.sql`) tidak bisa mengubah atau
  menghapus catatan barang masuk, item, maupun pergerakan stok. Bot juga
  menolak berjalan jika role-nya diberi hak berlebih.

## Belum termasuk (pengembangan berikutnya)

- **Koreksi stok.** Catatan yang sudah disimpan tidak bisa diubah lewat bot.
  Salah catat perlu fitur koreksi tersendiri (pergerakan pembalik), yang belum
  dibuat. Karena itu pratinjau harus diperiksa sebelum Simpan.
- Barang keluar / pemakaian bahan, daftar supplier, laporan pembelian, HPP.

## Berkas

`migrations/postgres/0009_goods_receipt_telegram.*.sql`,
`core/app/goods_receipt_form.py`, `core/app/goods_receipt.py`,
`core/adapters/postgres_goods_receipt.py`,
`core/adapters/telegram/goods_receipt.py`, `core/app/goods_receipt_photo.py`,
`core/adapters/ollama_goods_reader.py`, tes di `tests/unit/app/test_goods*`,
`tests/unit/adapters/test_telegram_goods_receipt.py`,
`tests/integration/goods_receipt/`.
