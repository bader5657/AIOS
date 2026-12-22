# 🔎 Analisa usaha (L1 Intelligence)

Owner 2026-12-22: "Sebenarnya semuanya saya butuhkan ... jika dibuatkan l1-a sampai l1-d tidak masalah.
Bagaimana jika dibuatkan saja dulu, yang tidak ada bisa dikosongkan." Datanya: PO ke pabrik (sudah di AIOS)
dan keuangan dari mutasi bank (e-Statement yang sudah diimpor).

## Cara kerja

- Halaman web **🔎 Analisa usaha** (`/analisa`, hanya Owner) dan **📥 Unduh Excel**.
- Semua angka **dihitung kode AIOS** dari data yang sudah tersimpan. Tidak ada AI yang menebak angka, dan tidak
  ada data yang dikirim keluar server (tidak ke Claude).
- Bagian tanpa data **dibiarkan kosong** dengan alasannya, dan terisi sendiri begitu datanya ada.
- Tampilan menyamping (Owner 2026-12-22: "jangan ke bawah, menyamping seperti field"): kartu berdampingan,
  tabel per bulan mendatar (bulan sebagai kolom), dan bagian yang belum ada datanya dikumpulkan dalam satu kartu
  kecil ⏳ Belum terisi. Tombol **L1-a · L1-b · L1-c · L1-d** di atas (Owner: "tampil di atas dan tinggal klik"):
  satu bagian ditampilkan sekali klik, L1-a lebih dulu; 📥 Unduh Excel tetap berisi semuanya. Kode L1-a–d hanya
  untuk dokumen dan kode, tidak ditampilkan (Owner: "cukup untuk kode saja"): tombolnya bernama Pola, Pelanggan dan
  pabrik, Perkiraan bulan depan, Harga dan uang. Di HP kartu tersusun satu kolom; tabel lebar digeser ke samping.
- Hanya membaca. Tidak ada tabel baru (tanpa migrasi), tanpa setelan.

| Kode | Isi | Sumber | Keadaan sekarang |
|---|---|---|---|
| L1-a Pola | PO ke pabrik per bulan (PO, lembar, nilai; bulan teramai dan tersepi); 10 bahan paling banyak dipesan dan bulan teramainya; penjualan per bulan | PO; pesanan | PO terisi; penjualan kosong sampai pesanan dicatat |
| L1-b Pelanggan dan pabrik | Pelanggan: rutin, ⚠️ mulai jarang (lebih dari dua kali jarak pesan biasanya, paling sedikit 30 hari), baru; PO per pabrik | pesanan; PO | pabrik terisi; pelanggan kosong sampai pesanan dicatat |
| L1-c Perkiraan bulan depan | Rata-rata 3 bulan terakhir per bahan (lembar) dan per produk (pcs), dengan bulan yang sama tahun lalu sebagai pembanding musim | PO; pesanan | bahan terisi |
| L1-d Harga dan uang | Perubahan harga bahan dari PO pertama ke terakhir yang berharga; uang masuk/keluar usaha per bulan; uang keluar per kategori | PO; catatan uang dan mutasi bank | terisi bila ada harga di PO dan mutasi bank |

Catatan: "Selisih" uang per bulan bukan laba (pembelian bahan dan modal ikut terhitung). Laba per produk tetap di
laporan laba yang sudah ada (10c), dan butuh pesanan penjualan.

## Status

| Langkah | Isi | Status |
|---|---|---|
| L1-a–d | Halaman 🔎 Analisa usaha + Excel, dihitung kode | terpasang 2026-12-22 (PR #577; Owner: muncul) |
| L1-a–d tampilan | Tombol L1-a–d di atas, kartu menyamping, tabel bulan mendatar, ⏳ Belum terisi | selesai 2026-12-22 (PR #578; KODE OK, active; uji A2 lulus: Owner "Ya sesuai") |
| L1-e (usulan) | AI lokal merangkum analisa ini dalam 🔮 Saran bulanan tanggal 1 | usulan, setelah L1-a–d dipakai |

## Pasang

**A1** (ambil kode, jalankan ulang; sebagai `aiosadmin` di `aios-prod-01`):

```bash
cd /opt/aios-src && git fetch origin main && git merge --ff-only origin/main && [ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] && echo "KODE OK" && sudo systemctl restart aios && sleep 15 && systemctl is-active aios
```

Hasil: `KODE OK` dan `active`.

**A2** (uji): buka web → **🔎 Analisa usaha**. Tabel PO per bulan dan bahan terisi; bagian penjualan dan
pelanggan kosong dengan alasannya. Jawab ya/tidak saja, tanpa tangkapan layar berisi angka.
