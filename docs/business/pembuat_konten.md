# Pembuat Konten (Content Production System)

Status: **disetujui Owner 2026-12-20** ("Kt 1 -3 setuju"). Dikerjakan bertahap:
KT1, lalu KT2, lalu KT3.

## Jawaban Owner (2026-12-20)

1. Diposting di **Instagram, Facebook, TikTok, YouTube**; lainnya menyusul.
2. Pembeli yang dituju: **semua** (pabrik/pengrajin, toko, reseller, pembeli
   eceran).
3. AI penulis: **"yang terbaik saja"**: Claude model terbaik (`claude-opus-5-5`,
   bisa diganti lewat `AIOS_CONTENT_MODEL`), cadangan AI lokal bila Claude tidak
   menjawab. Yang dikirim ke Claude hanya nama produk, ukuran, tujuan, gaya, dan
   catatan Owner.
4. Harga: **"Jangan ditulis, selalu tanpa harga"**. Harga tidak pernah dikirim ke
   AI dan draf yang menyebut "Rp" ditolak kode.

## Dasar di pondasi

- Blueprint v1, "Short-Term Priorities" nomor 2: **Content Production System**
  (setelah Shoegabox Admin, yang sudah selesai). "Initial Specialists":
  **Content**. "Long-Term Direction": menghasilkan konten otomatis.
- Core Principle: satu antarmuka, pengguna tidak memilih agent. Konten diminta
  lewat web (menu atau 💬 Ketik); Specialist Router yang mengarahkan ke staf ahli
  Konten.
- Universal Ingestion: foto produk yang dikirim disimpan aslinya dulu, baru
  dipakai (sudah berjalan untuk semua foto).
- Roadmap: Business Capability. API dan integrasi luar (mis. kirim langsung ke
  Instagram) **tidak** dibuat sekarang (Owner 2026-12-20: API bila benar-benar
  dibutuhkan).
- Owner 2026-12-20: "fokus kita adalah bisa digunakan setiap hari", jadi yang
  dipakai sehari-hari dibuat lebih dulu.

## Yang dibuat lebih dulu (dipakai setiap hari)

### KT1. Draf konten produk

Di web, menu baru **📣 Konten** (bagian baru "Pemasaran"):

1. Isian: pilih produk (dari daftar produk), tujuan (Instagram, Facebook,
   TikTok, YouTube), gaya (santai atau resmi), catatan tambahan (mis. "promo
   akhir tahun"). Untuk TikTok dan YouTube draf berisi judul, deskripsi, tagar,
   dan **naskah video singkat** (adegan per adegan), karena keduanya platform
   video.
2. Boleh melampirkan foto produk; foto disimpan seperti foto lain.
3. AIOS membuat **3 pilihan draf**: teks pendek, teks panjang, dan tagar. Fakta
   diambil dari data AIOS oleh kode: nama produk, ukuran, dan "ready stock" bila
   stok barang jadi ada (angka stok tidak ditulis). Tanpa harga.
4. Owner menyalin draf dan memposting sendiri. **AIOS tidak memposting apa pun.**
5. Juga bisa lewat 💬 Ketik, mis. "buatkan caption untuk Inner EF Pelangi buat
   status WA".

### KT2. Ide konten mingguan

Setiap Senin, ikut rekap pagi (seperti Peta AIOS): 5 ide posting minggu ini
dari data, mis. produk yang stoknya banyak (perlu didorong), produk terlaris
bulan lalu, produk baru. Hanya ide; draf dibuat lewat KT1.

### KT3. Simpanan draf

Halaman 📣 Konten menampilkan draf yang pernah dibuat (30 terbaru), bisa dicari,
dan ditandai "sudah dipakai". Draf yang ditandai tidak diusulkan lagi minggu
depan supaya konten tidak berulang.

## Sesudahnya (bukan tahap ini)

- Mengolah foto produk (hapus latar, bingkai, teks di gambar): **Digital Asset
  Generator**, prioritas Blueprint nomor 3.
- Ide desain dan kampanye: **Creative Agent**, prioritas nomor 4.
- **KT4 posting otomatis** (disetujui dalam daftar U1 2026-12-22, pilihan
  Buffer; **selesai 2026-12-23**, lihat "KT4 posting lewat Buffer" di bawah).
  Catatan awal: Upload otomatis ke
  Instagram, Facebook, TikTok, dan YouTube **hanya bisa lewat API resmi
  masing-masing** (Meta Graph API untuk Instagram dan Facebook, TikTok Content
  Posting API, YouTube Data API). Syaratnya: akun bisnis/kreator, aplikasi
  terdaftar dan disetujui tiap platform, serta izin login Owner. Cara tanpa API
  (robot yang mengklik di browser) melanggar aturan platform dan bisa membuat
  akun diblokir, jadi tidak dipakai. Dibahas setelah KT1–KT3 dipakai sehari-hari.
- **Pilihan lain untuk KT4: penjadwal pihak ketiga** (Owner 2026-12-20 "Jika
  pihak ketiga bagaimana?"). Layanan ini sudah punya izin resmi dari platform,
  jadi tidak perlu mendaftar aplikasi sendiri. Perbandingan 2026-12-20 (harga
  dari situs pembanding, berubah-ubah; cek halaman harga resmi sebelum memilih):

  | Layanan | IG, FB, TikTok, YouTube | Gratis | Berbayar (kira-kira) | API untuk AIOS |
  |---|---|---|---|---|
  | Buffer | ya (YouTube: Shorts) | 3 akun, 10 posting terjadwal per akun | sekitar $5–6 per akun per bulan | ya, semua paket termasuk gratis (batas berbeda) |
  | Metricool | ya | 1 merek, 20 posting per bulan | Starter sekitar $20–25 per bulan | hanya paket Advanced (sekitar $85+ per bulan) |
  | Publer | ya | 3 akun, 10 posting per akun | Professional sekitar $5 per akun | hanya paket Business ke atas |
  | Later | ya (YouTube terbatas) | tidak ada, hanya coba 14 hari | Starter sekitar $19 per bulan | tidak ada |

  Usulan: Buffer, karena API-nya ada di semua paket dan keempat platform
  didukung. Coba manual dulu (salin draf KT1, jadwalkan di Buffer); bila cocok,
  KT4 menyambungkan AIOS ke Buffer (kunci API disimpan di server, tidak lewat
  chat). Hanya draf tanpa harga yang dikirim ke Buffer.

## Keputusan Owner 2026-12-21 (ikut AS1)

- "untuk nama jangan di pakai di konten manapun karena tidak umum": nama produk
  **tidak dikirim ke AI dan tidak ditulis** di draf. Fakta untuk AI hanya
  "kardus ukuran …" dan "ready"; baris dan tagar yang memuat nama produk dibuang
  kode.
- "untuk YouTube buat YouTube short saja": tujuan YouTube berarti **YouTube
  Shorts** (video tegak pendek); isian web menulis "YouTube Shorts".
- Di bawah draf ada tombol 🖼️ Buat gambar (AS2, `aset_digital.md`).

## KT1 dibuat (2026-12-20)

Cara kerja:

- Web: 🏷️ Produk → **📣 Konten** → ➕ Tambah. Isian: produk, untuk (Instagram,
  Facebook, TikTok, YouTube), gaya (santai/resmi), catatan. Dipasang di bagian
  🏷️ Produk, bukan bagian baru "Pemasaran", supaya tombol menu utama Telegram
  tidak berubah (6 tombol). Bisa dipindah bila Owner mau.
- Ketik: `buat konten <produk> untuk <instagram|facebook|tiktok|youtube>
  [santai|resmi] [catatan: ...]`; `konten` = 10 draf terbaru; `konten D-3` = isi
  lengkap satu draf. Kalimat biasa ("buatkan konten Produk Uji A untuk ig")
  dipahami Otak.
- Yang dikirim ke AI hanya: nama produk, ukuran, "ready" bila stok barang jadi
  ada (tanpa angka), tujuan, gaya, catatan. Harga, angka stok, HPP, dan keuangan
  tidak pernah dikirim.
- Penulis: Claude model terbaik (`claude-opus-5-5`; bisa diganti lewat
  `AIOS_CONTENT_MODEL`), paling banyak 40 draf per hari (`AIOS_CONTENT_DAILY_LIMIT`).
  Bila Claude tidak menjawab, menolak, atau batas harian habis, AI lokal yang
  menulis. Draf menyebut siapa penulisnya.
- Penjaga dari kode: baris draf yang memuat harga (Rp, angka ribuan, rb/jt, kata
  "harga"), nomor telepon, atau rekening dibuang sebelum ditampilkan. Tagar yang
  memuat harga juga dibuang.
- Draf disimpan (migrasi 0039, tabel `content_drafts`): hanya ditambah, tidak
  diubah atau dihapus; nanti hanya ditandai "sudah dipakai" (KT3).
- Hanya Owner dan Admin; Karyawan dan grup ditolak.

Belum di KT1 (menyusul): lampiran foto produk, ingatan gaya pilihan Owner,
pencarian dan tanda "sudah dipakai" (KT3).

### KT2 dibuat (2026-12-20)

Setiap Senin, rekap pagi (sesudah 🗺️ Peta AIOS) mengirim **📣 Ide konten
minggu ini**: sampai 5 produk, dipilih kode dari data:

1. paling laris 30 hari terakhir (2 produk): "ajak pembeli pesan lagi";
2. stok paling banyak dan siap kirim (2 produk): "perlu didorong";
3. belum pernah dibuat konten;
4. sisanya produk lain yang siap kirim.

Produk yang sudah dibuat drafnya 7 hari terakhir dilewati supaya posting tidak
berulang. Tujuan bergiliran Instagram, TikTok, Facebook, YouTube. Tiap ide
diberi perintah `buat konten <produk> untuk <tujuan>` yang tinggal diketik atau
dipilih di 📣 Konten. Tanpa AI dan tanpa angka. Tanpa migrasi (memakai tabel
0039); cukup pasang kode. Pertama terlihat di rekap Senin sesudah dipasang.

### KT3 dibuat (2026-12-21)

- Web 🏷️ Produk → 📣 Konten → 📋 Lihat sekarang berupa **tabel** 200 draf
  terbaru (No, Tanggal, Produk, Untuk, Ditulis, Awal teks, Dipakai) dengan
  kolom cari dan 📥 Unduh Excel seperti tabel lain.
- Di bawah setiap draf ada tombol **✅ Tandai sudah dipakai** (web dan
  Telegram). Bisa juga diketik: `pakai konten D-3`. Tanda tidak bisa dihapus
  (draf hanya ditambah).
- Cari lewat ketik: `cari konten <kata>` mencari di nama produk, catatan, dan isi
  draf (10 terbaru).
- Ide konten Senin (KT2) melewati produk yang drafnya ditandai dipakai dalam 14
  hari terakhir, supaya posting tidak berulang.
- Otak: `cari konten …` langsung dijalankan; `pakai konten D-n` minta Ya dulu
  karena menyimpan tanda.
- Tanpa migrasi (kolom `used_at` sudah ada di 0039); cukup pasang kode.

### Hasil uji (2026-12-21)

KT1-d lulus (draf muncul, tanpa harga), KT2 lulus (📣 Ide konten minggu ini
muncul di rekap Senin), KT3-b lulus (tabel muncul, tombol ✅ jalan). KT1–KT3
selesai.

### Pemasangan KT1

Jalankan satu per satu sebagai `aiosadmin` di `aios-prod-01`, setelah PR digabung.

KT1-a (titik kembali):

```bash
sudo systemctl start aios-backup.service && sleep 2 && sudo journalctl -u aios-backup.service -n 5 --no-pager | grep "BACKUP OK"; cd /opt/aios-src && echo "TITIK KEMBALI $(git rev-parse --short HEAD)"
```

Hasil: `BACKUP OK` dan `TITIK KEMBALI …`.

KT1-b (kode, migrasi 0039 dan izin):

```bash
cd /opt/aios-src && git fetch origin main && git merge --ff-only origin/main && [ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] && echo "KODE OK" && docker exec -i aios-postgres psql -U aios -d aios -v ON_ERROR_STOP=1 --single-transaction < migrations/postgres/0039_content_drafts.up.sql && docker exec -i aios-postgres psql -U aios -d aios -v ON_ERROR_STOP=1 < scripts/admin/content_drafts_runtime_role.sql
```

Hasil: `KODE OK`, lalu `CREATE TABLE`, `CREATE INDEX`, `REVOKE`, `GRANT`, `GRANT`.

KT1-c (jalankan ulang):

```bash
sudo systemctl restart aios && sleep 8 && systemctl is-active aios && sudo journalctl -u aios -n 80 --no-pager | grep "Content maker"
```

Hasil: `active` dan `Content maker: enabled (Claude, AI lokal)`.

KT1-d (uji): web → 🏷️ Produk → 📣 Konten → ➕ Tambah, pilih satu produk, untuk
Instagram, Kirim. Tunggu sampai draf muncul (bisa 1–3 menit). Cukup jawab: draf
muncul, ya atau tidak, dan apakah ada harga di dalamnya.

## Aturan yang dijaga

- Hanya Owner dan Admin. Draf tidak mengubah data usaha.
- Tidak ada nomor rekening, telepon, atau alamat dalam draf (Arahan Owner A3);
  kontak ditambahkan Owner sendiri saat memposting.
- Angka stok, HPP, laba, dan data keuangan **tidak pernah** dikirim ke AI mana
  pun untuk konten.
- Arahan Owner baru bagian "konten" (mis. gaya bahasa usaha) bisa ditambahkan
  Owner di `arahan_owner.md`.
- Ingatan: gaya yang sering dipilih Owner diingat setelah Ya (seperti M2).

## Tahap kerja (setelah disetujui)

| Kode | Pekerjaan | Migrasi |
|---|---|---|
| KT1 | Isian 📣 Konten di web, draf dari data, juga lewat 💬 Ketik | ya: tabel draf konten |
| KT2 | Ide konten mingguan di rekap pagi Senin | tidak |
| KT3 | Simpanan draf, cari, tandai "sudah dipakai" | ikut KT1 |

## KT4 posting lewat Buffer (selesai 2026-12-23)

Terpasang 2026-12-23 (PR #593 dan #595); uji KT4-c lulus (Owner: "Ya, sudah
masuk antrean Buffer").

Disetujui Owner dalam daftar U1 ("Untuk ct4 sampe i3-b saya ok"; pilihan Buffer).

Cara kerja:

- Di bawah setiap draf Instagram, Facebook, atau TikTok yang belum dipakai ada
  tombol **📤 Kirim ke Buffer** (Owner dan Admin; di web dan Telegram). Tombol
  hanya muncul bila kunci Buffer sudah dipasang di server.
- Yang dikirim: teks panjang draf (atau teks pendek) dan tagarnya, dengan
  gambar dari 🖼️ Gambar (gambar yang dibuat dari draf itu, kalau tidak ada,
  gambar terbaru produknya). Instagram dan Facebook memakai gambar persegi;
  TikTok memakai gambar tegak. Draf sudah tanpa harga, telepon, rekening, dan
  nama produk.
- Instagram dan TikTok wajib bergambar: bila belum ada, AIOS meminta menekan
  🖼️ Buat gambar dulu. Facebook boleh teks saja.
- Draf masuk **antrean Buffer** semua akun jaringan itu yang tersambung di
  Buffer, lalu Buffer memposting sesuai jadwal antreannya. Owner masih bisa
  mengubah atau menghapusnya di Buffer sebelum terbit.
- Setelah terkirim, draf ditandai sudah dipakai (KT3), jadi tidak terkirim dua
  kali. Bila Buffer menolak, pesan alasannya muncul dan tombolnya tetap ada.
- YouTube tidak lewat Buffer (YouTube perlu video).
- Kunci Buffer hanya disimpan di server (`AIOS_BUFFER_API_KEY` di
  `runtime.env`), diketik sendiri oleh Owner; tidak pernah lewat chat.

### Persiapan Owner (sekali, di HP atau komputer)

1. Buat akun di Buffer (paket gratis cukup untuk mulai).
2. Di Buffer, sambungkan akun Instagram (akun bisnis atau kreator), halaman
   Facebook, dan TikTok usaha.
3. Atur jadwal antrean di Buffer (jam-jam posting).
4. Buka pengaturan API Buffer (Settings → API), tab Personal, buat kunci baru
   (+ New Key). **Jangan kirim kunci itu ke chat atau difoto.**

### Gambar dan draf sekaligus (KT4-d, 2026-12-23)

Owner 2026-12-23: "bagaimana caranya jika draft itu saya tambahkan gambar dan
bisa dikirim sekaligus ke buffer". Satu tekanan 📤 mengirim teks panjang,
tagar, dan gambar draf (persegi untuk Instagram/Facebook, tegak untuk TikTok)
dalam satu posting. Gambarnya:

1. Tekan 🖼️ Buat gambar di bawah draf (memakai foto terakhir produknya).
2. Bila produknya belum punya foto: kirim fotonya dengan keterangan
   `gambar D-3` (nomor draf), di web lewat 📎 Kirim berkas di halaman
   📣 Konten. Foto disimpan sebagai foto produk, gambarnya langsung dibuat
   untuk draf itu.
3. Tekan 📤 Kirim ke Buffer.

Tanpa gambar, Facebook dikirim sebagai tulisan saja; Instagram dan TikTok
meminta gambar dulu.

Tabel 📣 Konten (Owner 2026-12-23: "tombol kirim ke buffer itu taruh sebelah
kanan dari kolom sudah dipakai ... tambahkan kolom juga gambar"): kolom
**Gambar** (`ada (G-4)` atau `belum`, gambar yang ikut terkirim) sebelum
**Dipakai**, lalu kolom **Tombol**: 📄 Buka (isi lengkap dengan ✅ dan 🖼️) dan,
bila Buffer tersambung, draf belum dipakai, dan salurannya Instagram, Facebook
atau TikTok, **📤 Kirim ke Buffer**. Tombol itu mengetik `kirim konten D-3 ke
buffer`, sama dengan menekan 📤 di bawah draf.

### Pemasangan KT4 (sebagai `aiosadmin` di `aios-prod-01`)

**KT4-a** (kode; tanpa migrasi):

```
cd /opt/aios-src && git fetch origin main && git merge --ff-only origin/main && [ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] && echo "KODE OK" && sudo systemctl restart aios && sleep 15 && systemctl is-active aios
```

Hasil: `KODE OK` lalu `active`.

**KT4-b** (kunci Buffer; Owner menempelkan kuncinya sendiri saat diminta,
kunci tidak tampil di layar):

```
F=/opt/aios/runtime/config/runtime.env && sudo grep -q "^AIOS_BUFFER_API_KEY=" "$F" && echo "SUDAH ADA" || { sudo cp -p "$F" "$F.bak-buffer" && read -rsp "Tempel kunci Buffer lalu Enter: " K && echo && printf 'AIOS_BUFFER_API_KEY=%s\n' "$K" | sudo tee -a "$F" >/dev/null && unset K && sudo systemctl restart aios && sleep 15 && systemctl is-active aios && sudo journalctl -u aios -n 80 --no-pager | grep "Buffer posting"; }
```

Hasil: `active` lalu `Buffer posting: enabled`.

**KT4-c** (uji): web → 📣 Konten → buat draf Facebook (atau Instagram setelah
🖼️ Buat gambar) → tekan **📤 Kirim ke Buffer**. Muncul "📤 Draf D-… masuk
antrean Buffer …", dan postingnya terlihat di antrean Buffer.

Mematikan: hapus baris `AIOS_BUFFER_API_KEY` dari `runtime.env`, lalu restart
`aios`; tombol 📤 hilang, draf tetap bisa disalin manual.
