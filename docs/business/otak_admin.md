# Otak Admin usaha (rencana O1)

Langkah pertama Otak AIOS. Keputusan Owner 2026-12-11:

- Fokus hanya **Admin usaha**, tidak melebar ("fokusnya menguasai admin
  usaha dulu jangan melebar ke semua"). Setelah ini baru Keuangan.
- AI **lokal dan gratis**: Qwen3.5 4B di container `aios-ollama` yang sudah
  ada. Kalimat tidak keluar dari server.
- Perintah yang **mengubah data** selalu menunggu tombol **[Jalankan]**.
  Perintah yang hanya melihat langsung dijalankan.
- Hanya **Owner dan Admin**. Karyawan tetap memakai perintah biasa.

## Cara kerja

1. Semua perintah yang sekarang tetap jalan seperti biasa. Otak hanya
   bekerja untuk kalimat yang **tidak dikenali** perintah mana pun (dulu
   dijawab "AIOS menerima input").
2. AIOS menjawab "🧠 Sebentar, saya pahami dulu kalimatnya…", lalu AI lokal
   memilih **satu** perintah dari daftar di bawah. AI hanya diberi kalimat,
   tanggal hari ini, dan daftar perintah. Isi database tidak dikirim ke AI.
3. Perintah hasil AI diperiksa lagi oleh AIOS. Yang tidak ada di daftar
   ditolak dengan "Maaf, saya belum paham".
4. Perintah **melihat** langsung dijalankan dan namanya disebut
   ("🧠 Saya jalankan: piutang"), supaya perintahnya mudah dihafal.
5. Perintah **mengubah** ditampilkan dulu:
   ```
   🧠 Maksud Anda:
   ubah tanggal P-1 03-12-2026
   [✅ Jalankan] [❌ Batal]
   ```
   Tombol berlaku 10 menit, sekali pakai, dan hanya untuk orang yang
   menulis kalimatnya. Peran diperiksa lagi saat tombol ditekan.
6. Perintah yang dipilih berjalan lewat jalur yang sama dengan perintah yang
   diketik, termasuk pemeriksaan hak akses dan peringatannya.

Bila kalimat ingin mengubah pesanan tetapi tidak menyebut nomornya
("tanggal pesanan Irfan salah"), Otak menjalankan `pesanan Irfan` supaya
nomornya terlihat. Setelah itu kirim kalimatnya lagi dengan nomor pesanan.
Bila AI tetap menulis perintah ubah dengan nama pelanggan (mis. `ubah tanggal
Irfan 04-12-2026`), AIOS mengubahnya menjadi `pesanan Irfan` dan tidak menebak
nomor pesanan. AI juga diberi beberapa contoh kalimat (uji 2026-12-11: kasus
tanpa nomor belum dipahami).

Satu kalimat diproses satu per satu. Diukur di server 2026-12-11: memuat
model pertama kali ± 1,5 menit, menjawab setelah model siap < 2 detik
(ditambah membaca daftar perintah). Model dibiarkan siap di memori 60 menit
setelah kalimat terakhir (± 4 GB RAM; AI baca foto tetap bisa mengambil
tempatnya bila perlu). Kalimat pertama setelah model dimuat ulang bisa butuh
beberapa menit; Otak menunggu sampai 10 menit (2026-12-11: batas 3 menit
terlalu pendek). Journal mencatat `Admin brain: answered in N s` atau
`Admin brain: model failed (...)`, tanpa isi kalimat.

## Perintah yang dikenal

Melihat: `stok`, `stok barang`, `piutang`, `pesanan`, `pesanan P-12`,
`pesanan <pelanggan>`, `pelanggan`, `ubah pelanggan <nama>` (hanya
menampilkan form), `laporan penjualan` (bulan ini, `11-2026`, `bulan lalu`),
`laporan pembelian`, `pemakaian`, `harga`, `harga <bahan>`, `sisa po`,
`nota pdf P-12`, `ekspor`, `produk`, `hpp`, `status`.

Mengubah (dengan tombol): `ubah tanggal P-12 / N-5 / bayar P-12 <tanggal>`,
`bayar P-12 <jumlah> tunai|transfer [tanggal]`, `nota P-12 kirim|ambil
[tanggal]` (seluruh sisa pesanan), `batal pesanan P-12`.

Belum: form panjang (pesanan baru, barang masuk, update stok, produk),
pengaturan pengguna dan supplier, Keuangan. Untuk itu tetap pakai perintah
atau form biasa.

## Pemasangan di server

Pengaturan di `runtime.env` (backup dulu, tulis dengan `sudo tee -a`):

- `AIOS_BRAIN_ENABLED=1` (perlu barang masuk aktif, untuk peran)
- opsional `AIOS_BRAIN_MODEL` (bawaan `qwen3.5:4b`) dan
  `AIOS_BRAIN_OLLAMA_URL` (bawaan sama dengan baca foto,
  `http://127.0.0.1:11434`), dan `AIOS_BRAIN_KEEP_ALIVE` (bawaan `60m`)

Model diunduh sekali ke container yang sudah ada:
`docker exec aios-ollama ollama pull qwen3.5:4b` (± 3 GB disk).

Journal: `Admin brain: enabled`. Telegram `status`: `Otak        : aktif (AI lokal)`.
Mematikan: hapus baris `AIOS_BRAIN_ENABLED=1`, lalu restart `aios`; semua
perintah biasa tetap jalan.
