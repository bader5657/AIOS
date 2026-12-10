# Sisa bahan (update stok dari hitungan sisa)

Status: **aktif di server** (PR #352, 2026-12-06). Rencana kerja no 5 di
`rencana_pengembangan.md`. Keputusan Owner 2026-12-05.

## Tujuan

Stok bertambah dari surat jalan (barang masuk). Pemakaian **tidak** dicatat
setiap kali bahan dipakai. Sebagai gantinya, sisa bahan dihitung, lalu
dilaporkan ke bot. Selisih dengan stok di sistem menjadi pemakaian.

## Siapa boleh apa

| | Owner | Admin | Karyawan |
|---|---|---|---|
| Melaporkan sisa bahan (`sisa bahan`) | ✅ | ✅ | ✅ |
| Diberi tahu setiap laporan dari Admin / Karyawan | ✅ | | |

Laporan langsung tersimpan setelah **Simpan**; tidak perlu persetujuan.

## Cara pakai

1. Kirim `sisa bahan`. Bot mengirim petunjuk dan sebuah form berisi semua
   bahan aktif dengan stok di sistem, misalnya:

   ```
   Sisa bahan:
   Lem Pelangi: 200 kg
   SH EF 1200x1020: 3.138 lembar
   ```

2. Salin form itu, ganti angkanya dengan **hasil hitung**, lalu kirim.
   Bahan yang tidak dihitung: hapus angkanya atau hapus barisnya; stoknya
   tidak berubah. Satuan boleh ditulis atau tidak. Jumlah lembar harus
   bulat. `0` berarti habis.
3. Bot menampilkan pratinjau untuk setiap bahan:
   - hitungan **lebih kecil** dari sistem: `(terpakai X)`;
   - hitungan **lebih besar** dari sistem: `(selisih lebih X, mohon dicek)`;
   - sama: `(tetap)`.
4. Tekan **✅ Simpan** (berlaku 10 menit) atau **❌ Batal**. `batal sisa`
   juga membatalkan.

Setelah Simpan, stok setiap bahan yang dilaporkan **menjadi angka hasil
hitung**.

## Selisih lebih

Kalau hitungan lebih besar dari stok di sistem (keputusan Owner): laporan
**diterima**, stok mengikuti hitungan, dan kelebihannya dicatat sebagai
**selisih lebih** (bukan pemakaian). Biasanya artinya ada surat jalan yang
belum dicatat. Owner diberi tahu supaya bisa mengecek.

## Pengaman

- Kalau stok berubah antara pratinjau dan Simpan (misalnya ada barang masuk
  yang baru disimpan), Simpan ditolak dan tidak ada yang tersimpan. Kirim
  `sisa bahan` lagi untuk form baru. Jadi laporan sisa tidak pernah
  menghapus barang masuk.
- Tombol Simpan hanya berlaku untuk orang yang mengirim form itu.
- Form lama (dikirim sebelum form terakhir) tidak berlaku.
- Kalau pesan form diedit setelah pratinjau, pratinjaunya dibatalkan; kirim
  form baru. Tombol ❌ di pratinjau lama hanya membatalkan pratinjau itu.
- Form yang dikirim bot dan pratinjaunya selalu muat dalam satu pesan
  Telegram; bahan yang tidak muat dilaporkan di form berikutnya.

## Data

Migrasi `0015_stock_counts`:

- `stock_counts`: satu baris per laporan (kapan, oleh siapa).
- `stock_count_lines`: setiap bahan yang dihitung, dengan stok di sistem
  dan hasil hitung.
- `inventory_movements` sekarang punya tiga jenis: `RECEIPT` (barang masuk),
  `USAGE` (pemakaian, jumlahnya negatif) dan `COUNT_SURPLUS` (selisih lebih).
  Pemakaian dan selisih lebih menunjuk ke baris hitungannya; database
  menolak jenis dan tanda jumlah yang tidak cocok.
- `stock_count_confirmations`: pratinjau yang menunggu Simpan.

`stock_counts_runtime_role.sql`: bot boleh membaca dan menambah laporan.
**Tidak** ada hak mengubah atau menghapus laporan yang sudah tersimpan. Bot
memakai role dan koneksi barang masuk.

## Pemasangan di server (sekali)

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| H1 | Backup | `BACKUP OK` |
| H2 | Ambil kode terbaru | `KODE OK` |
| H3 | Migrasi 0015 (`docker exec -i aios-postgres psql -U aios -d aios -v ON_ERROR_STOP=1 --single-transaction < /opt/aios-src/migrations/postgres/0015_stock_counts.up.sql`) | `CREATE TABLE` ×2, `CREATE INDEX`, `ALTER TABLE`, `CREATE TABLE`, `COMMENT`, `CREATE INDEX`, `REVOKE` |
| H4 | Hak akses: perintah yang sama dengan `scripts/admin/stock_counts_runtime_role.sql` | `GRANT` ×3 |
| H5 | Tambah `AIOS_STOCK_COUNT_ENABLED=1` ke `runtime.env` (`sudo tee -a`), restart `aios` | `Stock count: enabled` di journal |
| H6 | Telegram: `status`, lalu `sisa bahan` | `Sisa bahan  : aktif`; petunjuk dan form berisi bahan dengan stoknya |

## Kembali ke kondisi semula

- Matikan: hapus baris `AIOS_STOCK_COUNT_ENABLED=1`, restart. `sisa bahan`
  dijawab "Laporan sisa bahan belum diaktifkan." Stok tetap seperti terakhir.
- `0015_stock_counts.down.sql` hanya bisa dijalankan **sebelum** ada laporan
  yang tersimpan; setelah itu berhenti dengan error dan tidak ada yang
  berubah.

Sejak No 10a, `update stok` mengirim satu form untuk barang jadi dan bahan
sekaligus; lihat `stok_barang.md`. `sisa bahan` tidak berubah.
