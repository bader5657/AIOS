# Koreksi stok dan peringatan input

Rencana kerja no 6 di `rencana_pengembangan.md`. Keputusan Owner
2026-12-06.

- **6a, peringatan di pratinjau barang masuk:** aktif di server (PR #354).
- **6b, pembatalan surat jalan lalu dicatat ulang:** aktif di server
  (PR #355).

Dipasang bersama 2026-12-06 (K1–K6). Perbaikan kecil yang ditunda ada di
`rencana_pengembangan.md`, bagian "No 6c".

## Tujuan

Bot tidak bisa tahu pasti angka mana yang benar, tetapi bisa memberi tanda
kalau ada yang janggal. Tanda itu muncul **sebelum** Simpan, supaya
kelalaian tertangkap sebelum stok berubah. Kalau tetap ada yang salah dan
sudah tersimpan, surat jalannya dikoreksi (6b).

## 6a: peringatan di pratinjau

Peringatan hanya **catatan**: tombol Simpan tetap bisa ditekan kalau
isinya memang benar. Peringatan muncul di pratinjau barang masuk, baik dari
form yang diketik maupun dari foto surat jalan, untuk Owner, Admin dan
Karyawan.

| | Peringatan | Kapan muncul |
|---|---|---|
| A | Surat jalan ganda | Nomor surat jalan sama dengan surat jalan yang sudah tersimpan, **dari supplier mana pun** (sejak 6c, 2026-12-09; foto bisa membaca nama supplier sedikit berbeda). Bila suppliernya sama tertulis "dari supplier ini", bila beda nama suppliernya disebut. Huruf besar/kecil dan spasi tidak dihitung. Kalau daftar supplier aktif, semua tulisan nama supplier yang sama ikut dihitung. Tanpa nomor surat jalan, tidak ada pemeriksaan. |
| B | Harga berbeda | Harga per satuan berbeda **lebih dari 20%** dari harga terakhir bahan itu, naik maupun turun. Kenaikan biasa (sampai 20%) lolos tanpa catatan. Setelah Simpan, harga baru menjadi patokan berikutnya. |
| C | Jumlah tidak biasa | Jumlah **lebih dari 3 kali** jumlah terbanyak bahan itu di satu surat jalan sebelumnya. Bahan baru tidak diperiksa. |
| D | Ukuran terbalik (G1, 2026-12-09) | Bahan **baru** yang sama dengan bahan di stok kalau ukurannya dibalik, mis. `560x630` padahal stok `630x560`. Disarankan menulis seperti yang sudah ada supaya stoknya satu. |
| E | Gramatur lain (G1, 2026-12-09) | Bahan **baru** dengan ukuran yang sudah ada di stok (urutan ukuran tidak dihitung) tetapi tulisan lain, biasanya gramaturnya, mis. `920x510 K150/...` padahal stok `920x510 K125/...`. Paling banyak 2 bahan mirip disebut. |

Contoh di pratinjau:

```
Perhatian, periksa lagi (kalau memang benar, tetap tekan Simpan):
⚠️ Surat jalan ganda? No. SJ-01 dari supplier ini sudah tercatat (tanggal 01-09-2025).
⚠️ "Kertas": harga Rp25.000, terakhir Rp2.500 (naik 900%).
⚠️ "Kertas": 15.000 lembar, paling banyak sebelumnya 1.500 lembar.
⚠️ "SH EF 560x630 K150/M125/M125" bahan baru, tetapi ukurannya terbalik dari "SH EF 630x560 K150/M125/M125". Kalau barangnya sama, tulis seperti yang sudah ada supaya stoknya jadi satu.
⚠️ "SH EF 510x920 K150/M125/M125" bahan baru; ukuran ini sudah ada sebagai "SH EF 920x510 K125/M125/M125". Periksa gramaturnya.
```

Untuk foto surat jalan, hasil baca juga menulis **"Kurang jelas di foto: ...
Cocokkan dengan kertasnya."** bila AI ragu membaca suatu angka atau tanggal
(G1, lihat `goods_receipt_telegram_v1.md`).

Batas 20% dan 3 kali bisa diubah kalau nanti terasa terlalu sering atau
terlalu jarang.

Tidak ada perubahan database: peringatan dibaca dari surat jalan yang sudah
tersimpan.

## 6b: membatalkan surat jalan yang salah

Hanya **Owner dan Admin**. Bila Admin yang membatalkan, Owner diberi tahu.

1. Kirim `koreksi barang masuk` (atau `batalkan barang masuk`). Bot
   menampilkan 10 surat jalan terakhir, masing-masing dengan tombol
   (tanggal · nomor surat jalan · supplier). Surat jalan yang lebih lama:
   `koreksi barang masuk <No. catatan>`; No. catatan ada di pesan "Barang
   masuk tersimpan". Kalau ada beberapa catatan dengan awalan yang sama,
   bot menampilkan semuanya sebagai tombol.
2. Tekan surat jalan yang salah. Bot menampilkan isinya dan **akibat ke
   stok** setiap bahan, misalnya `Lem Pelangi: 250 kg → 50 kg`.
3. Tekan **🗑 Batalkan surat jalan**, atau **❌ Tidak**.
4. Catat surat jalan yang benar dengan `barang masuk` seperti biasa.
   Peringatan "surat jalan ganda" tidak muncul untuk surat jalan yang sudah
   dibatalkan.

Aturan stok:

- Stok setiap bahan dikurangi sebanyak isi surat jalan itu.
- **Kecuali** bahan yang sudah dilaporkan di sisa bahan **sesudah** surat
  jalan itu disimpan: stoknya sudah mengikuti hitungan nyata, jadi tidak
  diubah. Di pratinjau tertulis `stok tetap ... (sudah ada laporan sisa
  bahan ...)`.
- Kalau stok sekarang lebih kecil dari isi surat jalan, pembatalan ditolak;
  laporkan sisa bahan dulu.

Yang tidak berubah:

- Surat jalan dan barisnya tetap tersimpan sebagai riwayat, dengan catatan
  kapan dan oleh siapa dibatalkan. Tidak ada data yang dihapus.
- Surat jalan yang dibatalkan tidak dihitung lagi di daftar supplier, dan
  tidak dipakai sebagai patokan peringatan harga dan jumlah.

Migrasi `0016_receipt_cancellations`:

- `receipt_cancellations`: satu baris per surat jalan yang dibatalkan
  (kapan, oleh siapa). Hanya bisa ditambah.
- `inventory_movements` mendapat jenis `RECEIPT_CANCEL` (jumlah negatif),
  yang menunjuk ke baris surat jalan yang dibatalkan.
- `receipt_cancellations_runtime_role.sql`: bot boleh membaca dan menambah
  pembatalan; tidak ada hak mengubah atau menghapus.

## Pemasangan di server (6a dan 6b sekaligus)

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| K1 | Backup | `BACKUP OK` |
| K2 | Ambil kode terbaru | `KODE OK` |
| K3 | Migrasi 0016 (`docker exec -i aios-postgres psql -U aios -d aios -v ON_ERROR_STOP=1 --single-transaction < /opt/aios-src/migrations/postgres/0016_receipt_cancellations.up.sql`) | `CREATE TABLE`, `ALTER TABLE`, `REVOKE` |
| K4 | Hak akses: perintah yang sama dengan `scripts/admin/receipt_cancellations_runtime_role.sql` | `GRANT` |
| K5 | Tambah `AIOS_RECEIPT_CORRECTION_ENABLED=1` ke `runtime.env` (`sudo tee -a`), restart `aios` | `Receipt correction: enabled` di journal |
| K6 | Telegram: `status`, lalu `koreksi barang masuk` (**jangan tekan** 🗑) | `Koreksi     : aktif`; daftar surat jalan dengan tombol |
| K7 | Telegram: kirim form barang masuk dengan nomor surat jalan yang sudah pernah dicatat, **jangan tekan Simpan**, lalu `batal barang` | Pratinjau menampilkan "⚠️ Surat jalan ganda?" |

## Kembali ke kondisi semula

- 6a: kode sebelumnya, lalu restart. Tidak ada data yang berubah.
- 6b: hapus baris `AIOS_RECEIPT_CORRECTION_ENABLED=1`, restart;
  `koreksi barang masuk` dijawab "Koreksi barang masuk belum diaktifkan."
- `0016_receipt_cancellations.down.sql` hanya bisa dijalankan **sebelum**
  ada surat jalan yang dibatalkan; setelah itu berhenti dengan error dan
  tidak ada yang berubah.

## Pengaman lain yang sudah ada

- Pratinjau sebelum Simpan.
- Baca foto surat jalan: angka disalin dari foto, sehingga salah ketik
  berkurang.
- Sisa bahan (`sisa_bahan.md`): "selisih lebih" biasanya berarti ada surat
  jalan yang belum dicatat; pemakaian yang terlalu besar bisa berarti ada
  barang masuk yang tercatat lebih.
- Owner diberi tahu setiap data dari Admin dan Karyawan.
- Rekap harian ke Owner (D) dibuat sesudah No 6.
