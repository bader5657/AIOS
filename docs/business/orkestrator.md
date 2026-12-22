# Specialist Router di AIOS Brain (rencana R1)

Status: R1a diputuskan Owner (2026-12-17). **R1b: kode selesai, menyala di server** (dicek 2026-12-19: `Specialist router: enabled`); diuji lewat web 2026-12-19 dan lulus. Keuangan sudah ikut sebagai agent kedua (R1d). R1e disetujui Owner 2026-12-19, disesuaikan dengan keputusan yang ada (lihat "R1e: disetujui Owner"); dikerjakan bertahap. Lihat "Cara kerja R1b" di bawah.

Konsep ini sudah ada di `docs/AIOS_ARCHITECTURE_v1.md` sebagai **Specialist Router**, bagian dari
**AIOS Brain** (bersama Chief of Staff, Advisor, Decision Engine). Perilaku Brain di
`docs/architecture/AIOS_LAYER_ARCHITECTURE.md` masih UNRESOLVED. Dokumen ini mengusulkan cara mengisinya,
bukan konsep baru.

## Apa itu

Specialist Router adalah satu penerima di dalam bot. Setiap kalimat teks, foto,
atau mutasi yang masuk diterima lebih dulu oleh Specialist Router. Ia memutuskan
agent mana yang mengerjakannya, lalu menampilkan hasilnya untuk Owner.

Specialist Router tidak melakukan pekerjaan agent sendiri. Ia hanya mengarahkan,
memeriksa, dan menanyakan Owner bila perlu.

## Kenapa di dalam bot

Proyek di Duet tidak bisa saling memanggil secara otomatis. Karena itu
Specialist Router harus berjalan di server, di dalam bot, bukan di Duet.
Proyek "AIOS – Otak" di Duet tidak dipakai sebagai router; itu tetap tempat rancangan dan prompt.

## Agent yang diarahkan

| Agent | Mengerjakan | Status |
|---|---|---|
| Admin usaha | Surat jalan, nota, PO, pesanan, stok, pembelian, penjualan | sudah ada (perintah, Q1 dan Q2 foto) |
| Keuangan | Transfer masuk dan keluar, mutasi bank, dompet, laporan keuangan | sudah ada sebagian (K1 dan K2, impor PDF, kata kunci transfer) |
| Otak | Memahami kalimat teks biasa yang tidak dikenali perintah | sudah ada (O1) |
| Penasihat | Saran usaha, hanya membahas usaha | dasar di Router (saran usaha dijawab AI, 2026-12-17) |
| Pengarah | Menyusun arahan dan mengatur urutan kerja staf | rancangan (PR #423, belum digabung) |
| Ingatan | Menyimpan pilihan Owner dan contohnya | sebagian (memori kata, M2) |

## Cara memutuskan (aturan)

1. **Foto atau mutasi keuangan** -> Keuangan. Dibaca AI lokal di server.
2. **Foto surat jalan, nota, atau PO** -> Admin usaha (Q1 mengenali jenisnya dulu).
3. **Kalimat teks** -> Otak memilih satu perintah. Bila perintah itu termasuk
   Admin usaha atau Keuangan, Specialist Router meneruskannya ke agent itu.
4. **Bila tidak yakin** -> Specialist Router bertanya dengan paling banyak 4
   pilihan. Tidak menebak.
5. **Ingatan** (M2 dan M3) dipakai sebelum agent mengusulkan. Bila ingatan ada, usulan
   menyebutnya dan Owner tetap menekan Ya.

## Batas keamanan

- Tidak ada agent yang mengubah data tanpa tombol **Ya / Jalankan** dari
  Owner atau Admin.
- Hanya Owner dan Admin yang bisa memakai Specialist Router. Karyawan tetap
  memakai perintah biasa.
- Keuangan tidak pernah dikirim ke Claude (Anthropic). Yang boleh dikirim
  ke Claude hanya kalimat teks biasa, tanpa nominal, rekening, atau alamat.
- Setiap keputusan Specialist Router dicatat jenisnya dan agent yang dipilih,
  tanpa isi nominal.

## Tahapan

| Kode | Pekerjaan | Hasil yang diharapkan |
|---|---|---|
| R1a | Dokumen ini disetujui Owner, termasuk pengisian Specialist Router yang sudah ada | Keputusan tertulis |
| R1b | Specialist Router di bot: meneruskan teks ke Otak dan foto ke Q1 | Semua masukan melewati satu pintu |
| R1c | Aturan keputusan (poin "Cara memutuskan") dengan tes | Tes lulus tanpa data asli |
| R1d | Keuangan ditambahkan sebagai agent kedua, setelah Admin usaha diuji di server | Owner bisa memakai dua agent lewat satu pintu |
| R1e | Agent lain (Penasihat, Pengarah, Ingatan) hanya setelah R1d stabil | Ditentukan kemudian |

## Yang belum diputuskan

0. Perilaku Brain sudah diputuskan untuk R1b (lihat "Keputusan Owner 2026-12-17"), termasuk Chief of Staff, yang ditunda (nomor 6).

1. Apakah Specialist Router menampilkan satu jawaban gabungan, atau langsung
   jawaban dari agent yang dipilih?
2. Apakah Pengarah (PR #423) dibuka lagi sebagai bagian dari R1e?
3. Apakah Keuangan boleh menjadi agent kedua sebelum Admin usaha selesai
   diuji di server?

## Keputusan Owner (2026-12-17) untuk R1b

1. **Jawaban gabungan.** Bila pertanyaan menyentuh dua bagian (misalnya stok dan keuangan), satu jawaban gabungan yang ditampilkan.
2. **Hanya Owner** yang boleh mengubah data lewat Specialist Router. Admin tidak. Bisa dibahas lagi nanti.
3. **Setuju: paling banyak 4 pilihan** bila Router tidak yakin.
4. **Teks: Claude dulu**, lalu AI lokal sebagai cadangan (sama seperti Otak sekarang).
5. **Saran usaha dulu.** Pertanyaan umum bisa ditambahkan nanti.
6. **Chief of Staff: nanti**, setelah Admin usaha dan Keuangan stabil. Tidak dibuat sekarang.
   Owner 2026-12-20: "Chief of Staff dulu". Tahap 1 (CS1): 🗺️ Peta AIOS (`peta_aios.md`).
7. **Jawaban hanya ke Owner** untuk sekarang. Bisa dibahas lagi setelah sistem dinilai sudah baik.
8. **Catatan keputusan:** jenis dan agent yang dipilih, tanpa nominal. Disetujui.
9. **Ingatan (M2 dan M3) dibaca dulu** sebelum Router mengusulkan tindakan. Disetujui.

Perubahan Owner (2026-12-17, setelah PR #458): Router melayani **Admin dan Owner** ("rubah menjadi admin dan
owner"); aturan 2 tetap, hanya Owner yang mengubah data lewat Router. **Saran usaha langsung dijawab** ("2 iya");
pertanyaan umum tetap "belum tersedia".

## Cara kerja R1b (kode)

- Saklar: `AIOS_ROUTER_ENABLED=1` di `runtime.env`, dengan Otak yang sudah aktif
  (`AIOS_BRAIN_ENABLED=1`, `AIOS_GOODS_RECEIPT_ENABLED=1`). Tanpa saklar, semua persis seperti sebelumnya.
  Journal: `Specialist router: enabled (Owner and Admin)`. Tanpa migrasi.
- **Owner dan Admin** di chat pribadi lewat Router; jawaban ke chat pengirimnya sendiri. Karyawan tetap
  memakai jalur sekarang. Perintah yang diketik langsung tetap dengan izin seperti sekarang.
- Urutan:
  1. Perintah yang sudah ada, foto berketerangan, PDF e-Statement, dan bukti transfer: jalur
     `route_business` seperti sekarang. Mutasi dan bukti transfer tetap dibaca AI lokal (Keuangan),
     tidak pernah ke Claude.
  2. Foto tanpa keterangan: pengenal jenis Q1, tidak berubah. Setelah Ya, jalur Q1/Q2 yang sudah ada.
  3. Kalimat lain: Router membaca Ingatan (M2) dulu, lalu bertanya ke Claude (cadangan AI lokal;
     kalimat soal uang hanya AI lokal). Perintah yang dipilih (Admin usaha atau Keuangan) dijalankan
     lewat jalur yang sama dengan perintah yang diketik.
- Melihat: langsung dijalankan. Dua bagian (mis. `stok` dan `dompet`): satu jawaban gabungan.
- Mengubah: "Maksud Anda" dengan Jalankan / Batal (10 menit, sekali pakai), hanya untuk Owner. Owner
  diperiksa lagi saat tombol ditekan. Admin melihat perintahnya tanpa tombol Jalankan, dan bisa
  mengetiknya sendiri bila berhak.
- Tidak yakin: paling banyak 4 tombol (3 pilihan + Batal). Pilihan yang mengubah data tetap ditampilkan
  dulu dengan Jalankan.
- Pertanyaan umum: sejak Advisor O12 (2026-12-22, `advisor.md`) dijawab untuk Owner sebagai teman
  diskusi; Admin tetap mendapat satu kalimat "hanya untuk Owner".
- Saran usaha: dijawab AI (Claude dulu, cadangan AI lokal; soal uang hanya AI lokal), singkat, dengan
  tanda "pendapat AI, tidak mengubah data". AI hanya diberi kalimatnya, tidak diberi isi database.
- Catatan journal: `Specialist router: input=<teks|foto|mutasi> agent=<...>`, tanpa isi kalimat,
  nominal, rekening, atau alamat.
- Kode: `core/app/specialist_router.py`, `core/adapters/telegram/specialist_router.py`.

## Tambahan Owner 2026-12-17: revisi form dan pilihan

- Pertanyaan "bagaimana cara ...", "gimana caranya ...", atau "cara ..." langsung dijawab dengan langkah
  singkat (📝 Caranya), tanpa bertanya balik. Langkahnya menyebut perintah yang diketik; form ditampilkan
  modulnya sendiri.
- Bila Router tidak yakin, pilihannya berupa tindakan (mis. ➕ Catat pelanggan baru, 👥 Lihat pelanggan,
  ✏️ Ubah pelanggan), bukan daftar data seperti nama pelanggan atau dompet. Paling banyak 4 tombol.
- Tindakan yang dipilih diteruskan sebagai perintah dasarnya (mis. `catat pelanggan`) ke modul pemiliknya
  (Admin usaha atau Keuangan), yang menampilkan form, daftar, atau caranya. Router tidak menulis form.
- Jawaban dan pilihan Router sendiri tidak menampilkan nominal, nomor rekening, alamat, atau telepon
  (diganti •••). Pada "Maksud Anda", Jalankan tetap memakai perintah persis seperti yang diketik. Jawaban
  modul (mis. saldo dompet) tetap seperti biasa.
- **Owner 2026-12-17 "Tampilkan nominal":** pada "Maksud Anda" milik Owner (yang punya tombol Jalankan),
  nominal ditampilkan agar bisa dicek sebelum menekan Jalankan, mis. `keluar 850rb listrik dari Kas Toko`.
  Nomor rekening (angka sesudah "rek"/"va" atau 10 digit ke atas), telepon, dan alamat tetap diganti •••.
  "Maksud Anda" untuk Admin (tanpa tombol Jalankan) dan jawaban Router lainnya tetap menyembunyikan nominal.
- Syarat Owner: nominal hanya boleh tampil bila pembacaannya tetap di server. Karena itu kalimat yang memuat
  kata uang **atau angka mirip nominal** (mis. 1.500, angka 4 digit ke atas, atau angka sesudah dp,
  diskon, total, ongkos, dan sejenisnya; juga sesudah diganti
  ingatan) hanya dibaca AI lokal, tidak pernah dikirim ke Claude. Tanggal seperti 03-12-2026 saja tidak
  dihitung. "Maksud Anda" dikirim lewat Telegram ke Owner, sama seperti kalimat yang Owner ketik sendiri.

## Tambahan Owner 2026-12-17: "Ubah" tanpa nama

- Bila Otak hanya menemukan **satu** tindakan yang mungkin, tindakan itu langsung dijalankan (tanpa
  "Pilih salah satu" berisi satu pilihan). Perubahan data tetap lewat Jalankan/Batal milik Owner.
- `ubah pelanggan` tanpa nama: modul Penjualan menampilkan pelanggan sebagai tombol (paling banyak 30,
  sisanya diketik `ubah pelanggan <nama>`). Tekan satu, form ubahnya dikirim. Hanya Owner dan Admin,
  daftar hanya bisa dipakai orangnya sendiri, sekali tekan, berlaku 15 menit. Ini langkah modul sesudah
  tindakan dipilih, bukan pilihan tebakan Otak (aturan PR 461 tetap berlaku untuk Otak).

## Uji Router di server tanpa Telegram (Owner 2026-12-17)

`scripts/admin/router_check.py` memberi Router kalimat contoh (fiktif) sebagai Owner, Admin aktif
pertama, dan orang lain, lalu mencetak `OK` atau `GAGAL: <alasan>` per kasus dan `SEMUA OK` di akhir.
Router hanya ditanya apa yang AKAN dilakukan: tidak ada perintah yang dijalankan, tidak ada pesan
Telegram, tidak ada data yang diubah (hanya membaca peran dan ingatan). Tombol Jalankan dan pilihan
langsung dibatalkan. Kalimat dikirim ke AI yang sama dengan bot (Claude dulu, AI lokal cadangan;
kalimat soal uang hanya AI lokal).

```
cd /opt/aios-src && sudo env PYTHONDONTWRITEBYTECODE=1 /opt/aios/runtime/venv/bin/python scripts/admin/router_check.py
```

| Kode | Siapa | Kalimat | Benar bila |
|---|---|---|---|
| U1 | Owner | stok bahan sekarang berapa | menjalankan `stok` |
| U2 | Owner | stok bahan dan saldo dompet | jawaban gabungan `stok` + `dompet` (AI lokal, bisa beberapa menit) |
| U3 | Owner | tanggal pesanan P-1 harusnya 3 Desember | Maksud Anda dengan Jalankan / Batal (lalu Batal) |
| U4 | Owner | laporan bulan ini | 2–4 tombol tindakan laporan (penjualan, pembelian, dompet, catatan uang, pemakaian, ekspor) dengan Batal, atau langsung salah satunya |
| U5 | Owner | bagaimana supaya saya lebih fokus dan tidak menunda pekerjaan | 💬 Advisor (O12) |
| U6 | Owner | sebaiknya strategi promosi ... | 💡 Saran usaha |
| U7 | Admin | piutang siapa saja | menjalankan `piutang` |
| U12 | Admin | cuaca hari ini bagaimana | satu kalimat "Diskusi umum hanya untuk Owner" (O12) |
| U8 | Admin | batalkan pesanan P-1 | Maksud Anda tanpa Jalankan |
| U9 | orang lain | (tidak ditanya) | tidak dilayani Router |
| U10 | Owner | bagaimana cara catat pelanggan baru | 📝 Caranya, tanpa tombol |
| U11 | Owner | pelanggan baru | tombol Catat pelanggan baru / Lihat pelanggan / Ubah pelanggan, bukan nama |

Jawaban datang dari AI, jadi sesekali satu kasus bisa berbeda; ulangi sekali sebelum menyimpulkan.
Tanpa Admin aktif, U7 dan U8 tertulis `LEWAT`.

## R1e: disetujui Owner (2026-12-19)

Owner 2026-12-19: setuju usulan 1, 2, dan 3, disesuaikan dengan arah repo
("jika arahnya sama dan ada pengembangan yang lebih baik, tidak terlalu keluar
jalur bisa dijalankan"). Usulan disesuaikan dengan keputusan yang sudah ada:

| Kode | Agent | Yang dibuat | Sesuai keputusan |
|---|---|---|---|
| R1e-1 | Ingatan (M3) | M3 didefinisikan: pilihan yang sering diulang, yaitu supplier biasa untuk bahan dan cara bayar biasa (tunai/transfer) pelanggan. "Biasanya …" dihitung dari catatan yang sudah ada dan ditampilkan sebagai petunjuk; tidak ada yang disimpan sendiri (`memori_pilihan.md`, "M3") | M2: hanya bila Owner menekan Ya; tanpa nominal, rekening, alamat, atau nomor telepon. Keputusan R1b nomor 9: Ingatan (M2 dan M3) dibaca dulu sebelum Router mengusulkan |
| R1e-2 | Penasihat usaha | Pertanyaan tentang data usaha ("produk mana yang paling laku?", "siapa yang telat bayar?") dijawab dari angka yang dihitung kode AIOS; AI lokal di server hanya merangkai kalimat. Saran usaha tanpa angka tetap seperti sekarang (Claude dulu, cadangan AI lokal) | R1b nomor 4 dan 5 (soal uang hanya AI lokal; saran usaha dulu, pertanyaan umum nanti); K5 di `keuangan.md` (angka dihitung kode, AI lokal menjelaskan) |
| R1e-3 | Pengarah (urutan kerja) | Daftar kerja hari ini di Ringkasan web, dihitung kode dari data: tagihan yang perlu ditagih, bahan yang perlu dibeli, pesanan yang belum dikirim, catatan uang yang belum berkategori. Tanpa AI, tidak mengubah data | Planner di `AIOS_ARCHITECTURE_v1.md`; web sebagai kontrol penuh, Telegram hanya laporan. PR #423 (mengarahkan pesan ke Admin usaha atau Keuangan) sudah dikerjakan oleh R1b |

Urutan: R1e-1, lalu R1e-2, lalu R1e-3, satu PR per langkah. Batas keamanan
di atas tetap berlaku: tidak ada perubahan data tanpa tombol Ya dari Owner.

## R1e-2: Penasihat usaha dengan angka dari catatan (2026-12-20)

Owner 2026-12-20: "Setuju m2-m4. Lalu semua kerjakan bertahap" (`ingatan.md`).

- Bila Router menilai kalimat sebagai **saran** dan kalimat itu menyangkut data
  usaha sendiri (kata seperti laku, terlaris, telat, piutang, tagih, stok,
  bahan, penjualan, pelanggan, supplier), Penasihat menyiapkan **fakta dari
  catatan** yang dihitung kode (`core/app/business_advisor.py`):
  - penjualan 3 bulan terakhir per bulan, dan produk terlaris serta paling sedikit dipesan;
  - piutang, yang lewat jatuh tempo, dan 5 pelanggan dengan sisa terbesar, termasuk cara bayar biasanya (Ingatan M3);
  - bahan di bawah batas minimum, dengan supplier biasanya (Ingatan M3).
- Fakta berisi angka uang, jadi **hanya AI lokal di server** yang membacanya.
  Claude hanya menerima kalimat Owner untuk memilih bagian, seperti
  sekarang (keputusan R1b nomor 4).
- Jawaban: "💡 Penasihat usaha …", lalu **📊 Angka dari catatan** di
  bawahnya, langsung dari kode. Jadi setiap angka yang dilihat Owner berasal
  dari catatan, bukan karangan AI.
- Saran tanpa data (mis. promosi) tetap seperti sebelumnya: Claude dulu,
  cadangan AI lokal. Bila fakta tidak bisa dibaca, saran juga kembali seperti
  sebelumnya.
- Tidak mengubah data, tidak menyimpan apa pun, tanpa migrasi. Owner dan
  Admin, lewat 💬 Ketik di web.
- K5a (Owner 2026-12-20): pertanyaan Owner tentang uang usaha mendapat angka
  keuangan (laba rugi 3 bulan, biaya terbesar, saldo, utang, piutang) dari
  `core/app/finance_advice.py`; jawabannya "💡 Penasihat keuangan (hanya
  saran …)". Rincian di `keuangan.md`, "K5".

## R1e-3: Pengarah, daftar kerja hari ini (2026-12-20)

Di atas Ringkasan web ada **📋 Kerja hari ini**. Daftarnya dihitung kode dari
catatan, tanpa AI, dan tidak mengubah data. Setiap baris membuka halamannya.

| Urutan | Pekerjaan | Halaman | Siapa |
|---|---|---|---|
| 1 | 💳 Tagih: pesanan lewat jatuh tempo, yang paling lama lebih dulu, dengan cara bayar biasanya (Ingatan M3) | 💵 Pembayaran | Owner, Admin |
| 2 | 🚚 Kirim: pesanan yang belum dikirim semua | 🧾 Pesanan dan nota | Owner, Admin |
| 3 | 🛒 Beli: bahan di bawah batas minimum, dengan supplier biasanya (Ingatan M3) | 🚨 Batas stok bahan | semua |
| 4 | 🏷️ Beri kategori: catatan uang hasil impor yang masih lain-lain | 🧾 Catatan uang | Owner |

Paling banyak 5 baris per jenis; sisanya disebut jumlahnya. Bila tidak ada:
"Tidak ada pekerjaan mendesak hari ini." Tanpa migrasi.
