# Creative Agent (Pengarah Kreatif)

Status: **CR1–CR3 terpasang 2026-12-21** (PR #548; KODE OK, active); uji CR1-d
lulus (rencana muncul, draf jadi, tanpa harga). **CR1–CR3 selesai.** CR4 gambar
suasana buatan AI **ditunda** (Owner 2026-12-23: "Dicatat dulu, kita kerjakan di lain waktu"). CR5 gaya bahasa
usaha selesai 2026-12-23 (PR #592, uji CR5-b lulus: tagar tetap muncul di draf). Owner 2026-12-21: CR1–CR3 "Setuju dibuat", daftar momen
"Sudah cocok".
Dasar: Digital Asset Generator AS1–AS4 selesai 2026-12-21; urutan berikutnya
menurut Blueprint.

## Dasar di pondasi

- Blueprint v1, "Short-Term Priorities" nomor 4: **Creative Agent**; juga salah
  satu "Initial Specialists" (Creative). Blueprint tidak merinci isinya, jadi
  rancangan ini mengisi celah yang belum dikerjakan Pembuat Konten dan Pembuat
  Gambar: **ide dan rencana**, bukan teks atau gambar satuan.
- Yang sudah ada dan dipakai ulang, tidak dibuat dua kali:
  - KT2 memilih produk untuk minggu ini (laris, stok banyak, belum pernah dibuat).
  - KT1 menulis teks; AS1–AS4 membuat gambar. Creative Agent **menyambungkan
    keduanya** lewat tombol, bukan menulis ulang.
- Core Principle: satu antarmuka. Diminta lewat web atau 💬 Ketik; Specialist
  Router memilih Creative tanpa Owner memilih agent.
- Aturan yang sudah berlaku tetap: tanpa harga, tanpa nama produk (cukup kardus
  + ukuran), YouTube = Shorts, warna putih dan biru tua.
- Owner 2026-12-20: "fokus kita adalah bisa digunakan setiap hari".

## Yang diusulkan dibuat lebih dulu

### CR1. Rencana kampanye (sebulan)

Di web, 🏷️ Produk → **🎨 Kampanye** → ➕ Tambah: pilih bulan (dan boleh satu
catatan Owner, mis. "fokus pembeli toko online").

1. **Kode** memilih bahan dari data AIOS: produk laris 30 hari, stok banyak,
   produk yang belum pernah dibuatkan konten, dan **momen** bulan itu dari
   daftar tetap (mis. 12.12, akhir tahun, Ramadan, Lebaran, tahun ajaran baru,
   musim belanja online). Angka penjualan dan harga **tidak** dikirim ke AI.
2. **AI terbaik** (Claude, cadangan AI lokal, sama seperti KT1) menyusun
   rencana 4 minggu: tema mingguan, sudut cerita (hook), ide visual untuk foto
   atau video, dan saluran (Instagram, Facebook, TikTok, YouTube Shorts).
3. Setiap baris rencana punya tombol **📣 Buat konten** (KT1, terisi produk,
   saluran dan catatan tema) dan **🖼️ Buat gambar** (AS1, latar putih).
4. Rencana disimpan (perlu migrasi kecil), bisa dilihat lagi, dan baris yang
   sudah dikerjakan ditandai ✅.

### CR2. Ide video pendek (storyboard)

Dari satu produk: naskah video 15–30 detik **berupa adegan** (adegan 1: apa
yang difoto, teks di layar, durasi), siap direkam dengan HP untuk Reels,
TikTok, dan YouTube Shorts. Lewat 💬 Ketik: `ide video <produk>`, atau tombol di
rencana CR1. Tanpa migrasi bila cukup disimpan sebagai draf konten.

### CR3. Pengingat kampanye

Senin pagi, ide konten KT2 diganti oleh baris rencana CR1 minggu itu bila ada
(tidak dua pesan). Tidak ada AI saat pengiriman; hanya membaca rencana tersimpan.

## Usulan tambahan (perlu persetujuan, bukan tahap ini)

- **CR4. Gambar suasana buatan AI** (mis. kardus di meja pengemasan toko
  online) dari foto produk. Pilihan: layanan gambar luar (foto keluar server,
  berbayar per gambar) atau AI gambar di server (berat, lambat tanpa kartu
  grafis). Keputusan Owner. **Ditunda** 2026-12-23 (Owner: "Dicatat dulu,
  kita kerjakan di lain waktu"); pilihan layanan dan biaya dibahas saat
  dikerjakan.
- **CR5. Gaya bahasa usaha** yang tetap (sapaan, slogan) disimpan di 🧭 Arahan
  Owner dan dipakai KT1 dan CR1.

## Aturan yang dijaga

- Hanya Owner dan Admin. Rencana tidak mengubah data usaha.
- Tanpa harga, nomor telepon, rekening, alamat, atau nama produk.
- AI hanya menerima: kardus + ukuran, "ready", tema/momen, catatan Owner.
- Rencana kampanye sendiri tidak memposting apa pun; draf dari rencana bisa
  dikirim ke antrean Buffer lewat 📤 (KT4, `pembuat_konten.md`).

## Pertanyaan untuk Owner (dijawab 2026-12-21)

1. CR1–CR3: **"Setuju dibuat"**.
2. Momen: **"Sudah cocok"**.
3. Per bulan atau per minggu: tidak dijawab, jadi **keduanya disediakan**;
   Owner memilih setiap kali (bulan ini, bulan depan, minggu ini, minggu depan).
4. CR4 gambar suasana buatan AI: Owner menjawab "Saya tidak paham"; dijelaskan
   di chat, **belum diputuskan** dan tidak dibuat.

## Cara kerja (CR1–CR3, dibuat 2026-12-21)

### CR1. 🎨 Kampanye

- Web: 🏷️ Produk → **🎨 Kampanye** → ➕ Tambah: pilih Untuk (bulan ini, bulan
  depan, minggu ini, minggu depan) dan boleh isi catatan. Ketik:
  `buat kampanye bulan depan catatan: fokus toko online`.
- **Kode** memilih sampai 10 produk dengan urutan ide konten Senin (KT2): paling
  laris 30 hari, stok banyak, belum pernah dibuat konten, lalu yang siap kirim.
  AI hanya menerima kode (P1, P2, …), "kardus ukuran …", "ready", dan kata
  seperti "paling laris"; **tanpa nama produk, harga, atau angka stok**.
- **Momen** periode itu dari daftar tetap: tanggal kembar (1.1 sampai 10.10),
  Harbolnas 11.11 dan 12.12, akhir tahun (20–31 Desember), Juli tahun ajaran
  baru, menjelang Ramadan (4 minggu sebelumnya, pesanan kemasan hampers),
  Ramadan, Lebaran. Tanggal Ramadan dan Lebaran 2026–2030 **perkiraan**.
- AI terbaik (Claude, cadangan AI lokal; sama dengan KT1) menyusun: ringkasan,
  lalu per minggu 2 butir (rencana sebulan) atau 3 butir (rencana seminggu):
  produk, saluran, momen, tema, kalimat pembuka (paling banyak 8 kata), ide
  foto/video. Teks yang memuat harga, telepon, rekening, atau nama produk dibuang
  kode.
- Di bawah rencana, setiap butir punya tombol **📣 Konten n** (menjalankan
  Pembuat Konten KT1 untuk produk dan saluran itu, dengan tema sebagai catatan)
  dan **🖼️ Gambar n** (Pembuat Gambar AS1: foto terakhir produk, gaya label,
  latar putih, kalimat pembuka sebagai tulisan). Butir yang sudah dibuatkan
  konten ditandai ✅.
- `kampanye` = daftar rencana; `kampanye K-3` = satu rencana dengan tombolnya.
  📋 Lihat = tabel butir rencana (cari dan 📥 Excel seperti tabel lain).
- Migrasi 0041 (`campaign_plans`, `campaign_items`); rencana hanya ditambah,
  hanya tanda ✅ yang diisi.

### CR2. Ide video pendek

Ketik `ide video <nama produk>`: draf TikTok dari Pembuat Konten (judul dan
naskah adegan 15–30 detik), bisa dipakai juga untuk Reels dan YouTube Shorts.
Butir rencana untuk TikTok atau YouTube juga menghasilkan naskah adegan lewat
tombol 📣. Tanpa migrasi.

### CR3. Rekap Senin

Senin pagi, bila ada rencana kampanye untuk minggu itu, pesan **🎨 Rencana
kampanye minggu ini** menggantikan 📣 Ide konten minggu ini (satu pesan, bukan
dua). Bila tidak ada rencana, ide konten KT2 tetap dikirim seperti biasa.

### Perbaikan ikut (AS2)

Tombol 🖼️ Buat gambar di bawah draf konten sebelumnya selalu menjawab "Produk
draf ini sudah tidak ada di daftar produk", karena nomor produk draf tidak ikut
dibaca. Diperbaiki di sini.

### Pemasangan CR1–CR3

Jalankan satu per satu sebagai `aiosadmin` di `aios-prod-01`, setelah PR digabung.

CR1-a (titik kembali):

```bash
sudo systemctl start aios-backup.service && sleep 2 && sudo journalctl -u aios-backup.service -n 5 --no-pager | grep "BACKUP OK"; cd /opt/aios-src && echo "TITIK KEMBALI $(git rev-parse --short HEAD)"
```

Hasil: `BACKUP OK` dan `TITIK KEMBALI …`.

CR1-b (kode, migrasi 0041 dan izin):

```bash
cd /opt/aios-src && git fetch origin main && git merge --ff-only origin/main && [ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] && echo "KODE OK" && docker exec -i aios-postgres psql -U aios -d aios -v ON_ERROR_STOP=1 --single-transaction < migrations/postgres/0041_campaign_plans.up.sql && docker exec -i aios-postgres psql -U aios -d aios -v ON_ERROR_STOP=1 < scripts/admin/campaign_plans_runtime_role.sql
```

Hasil: `KODE OK`, lalu `CREATE TABLE`, `CREATE TABLE`, `CREATE INDEX`, `REVOKE`,
`REVOKE`, `GRANT`, `GRANT`, `GRANT`.

CR1-c (jalankan ulang):

```bash
sudo systemctl restart aios && sleep 15 && systemctl is-active aios && sudo journalctl -u aios -n 80 --no-pager | grep "Campaigns"
```

Hasil: `active` dan `Campaigns: enabled`.

CR1-d (uji): web → 🏷️ Produk → 🎨 Kampanye → ➕ Tambah, Untuk "Bulan depan",
Kirim. Tunggu sampai rencana muncul (bisa 1–3 menit), lalu tekan 📣 Konten 1.
Cukup jawab: rencana muncul dan draf konten jadi, ya atau tidak, dan apakah ada
harga.

## Tahap kerja (setelah disetujui)

| Kode | Pekerjaan | Migrasi |
|---|---|---|
| CR1 | 🎨 Kampanye: rencana sebulan atau seminggu, tombol 📣 dan 🖼️ per butir, disimpan (**dibuat**) | 0041 |
| CR2 | `ide video <produk>` (naskah adegan) (**dibuat**) | tidak (disimpan sebagai draf konten) |
| CR3 | Senin pagi memakai butir rencana minggu itu (**dibuat**) | tidak |
| CR4 | Gambar suasana buatan AI (**ditunda**, Owner 2026-12-23) | belum ditentukan |
| CR5 | Gaya bahasa usaha di 🧭 Arahan Owner (**selesai** 2026-12-23) | tidak |

## CR5 Gaya bahasa usaha (selesai 2026-12-23)

Disetujui dalam daftar U1 ("Untuk ct4 sampe i3-b saya ok").

- Web → **🧭 Arahan Owner** (khusus Owner) → bagian **🗣️ Gaya bahasa usaha**:
  sapaan untuk pembeli (mis. Kak), slogan usaha, ciri gaya tulisan, tagar
  tetap, dan kata yang tidak dipakai. Semua boleh kosong; mengosongkan semua
  lalu 💾 Simpan menghapusnya.
- Dipakai AI setiap menulis draf konten (KT1, 📣 Konten, juga Senin pagi) dan
  rencana kampanye (CR1, 🎨 Kampanye). Tagar tetap selalu ditaruh di depan
  tagar draf oleh kode, walaupun AI lupa.
- Tidak boleh memuat nomor panjang (telepon, rekening), tautan, atau harga:
  bila ada, tidak disimpan dan muncul peringatan.
- Disimpan di berkas kecil `/opt/aios/data/settings/gaya_bahasa.json` (tanpa
  migrasi). Aturan kode yang membuang harga, telepon, rekening, dan nama
  produk dari draf tetap berjalan.

### Pemasangan CR5 (sebagai `aiosadmin` di `aios-prod-01`)

**CR5-a** (kode dan jalankan ulang; tanpa migrasi):

```
cd /opt/aios-src && git fetch origin main && git merge --ff-only origin/main && [ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] && echo "KODE OK" && sudo systemctl restart aios && sleep 15 && systemctl is-active aios
```

Hasil yang diharapkan: `KODE OK` lalu `active`.

**CR5-b** (uji): web → 🧭 Arahan Owner → isi sapaan dan satu tagar tetap →
💾 Simpan. Muncul "✅ Gaya bahasa usaha tersimpan". Lalu 📣 Konten → buat satu
draf: tagar tetap ada di bagian #️⃣ Tagar.
