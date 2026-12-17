# Stok menipis (rencana F1)

Disetujui Owner 2026-12-09 ("ok lakukan semua"). Tujuannya: bot
mengingatkan bila stok suatu bahan sudah sedikit, supaya bahan bisa dipesan
ke pabrik tepat waktu.

Rincian di bawah adalah **usulan awal**. Owner bisa minta diubah, misalnya
siapa yang boleh mengatur batas, atau kapan peringatan dikirim.

## Cara pakai

Form kosong (Owner 2026-12-17): Owner atau Admin ketik `atur batas`. Bot mengirim dua pesan: cara mengisi, lalu
form saja. Satu bahan per baris; bila ada satu baris salah, tidak ada yang disimpan:

```
Batas stok:
SH EF 600x1000: 500
```

Perintah satu baris di bawah tetap bisa dipakai.

| Ketik di Telegram | Hasil | Siapa |
|---|---|---|
| `batas stok` (atau `batas`) | Daftar batas minimum dan stok sekarang; yang menipis diberi ⚠️ | Owner, Admin, Karyawan |
| `batas SH EF 600x1000: 500` | Batas bahan itu menjadi 500 lembar | Owner, Admin |
| `batas Lem: 50 kg` | Satuan ditulis bila nama yang sama ada dalam dua satuan | Owner, Admin |
| `batas SH EF 600x1000: 0` | Batas bahan itu dihapus | Owner, Admin |

- Nama bahan ditulis persis seperti di daftar `stok` (huruf besar/kecil dan
  spasi ganda tidak masalah).
- Jumlah lembar harus bulat; penulisan angka sama dengan form barang masuk
  (`1.500`, `2,5`).
- Bila Admin mengubah batas, Owner mendapat pemberitahuan.
- Karyawan hanya bisa melihat daftar.

## Kapan bot mengingatkan

"Menipis" berarti stok **di bawah atau sama dengan** batasnya. Hanya
peringatan; tidak ada yang ditolak.

1. **`stok`**: di bagian atas ada daftar "⚠️ Stok menipis".
2. **Setelah `sisa bahan` disimpan**: bahan yang baru dihitung dan sekarang
   menipis disebutkan. Bila yang melapor Admin/Karyawan, pemberitahuan ke
   Owner juga menyebutkannya.
3. **Rekap pagi (08.00 WIB)**: bagian "📉 Stok menipis" berisi semua bahan
   yang menipis, juga pada hari tanpa catatan.
4. Saat mengatur batas: bila stok sudah di bawah batas baru, langsung
   diberi tahu.

Barang masuk menambah stok, jadi tidak perlu peringatan di situ.

## Database

- Migrasi `0017_material_minimums`: tabel `material_minimums` (satu batas
  per bahan, lebih dari 0, siapa dan kapan terakhir diubah).
- `scripts/admin/material_minimums_runtime_role.sql`: bot boleh membaca,
  menambah, mengubah dan menghapus batas (batas hanya pengaturan, bukan
  catatan riwayat). Bot menolak berjalan bila role-nya bisa mengosongkan
  tabel ini sekaligus (TRUNCATE).
- Stok, surat jalan dan gerakan stok tidak berubah sama sekali.

## Pemasangan di server

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| M1 | Backup | `BACKUP OK` |
| M2 | Ambil kode terbaru | `KODE OK` |
| M3 | Migrasi 0017 (`docker exec -i aios-postgres psql -U aios -d aios -v ON_ERROR_STOP=1 --single-transaction < /opt/aios-src/migrations/postgres/0017_material_minimums.up.sql`) | `CREATE TABLE`, `REVOKE` |
| M4 | Hak akses: perintah yang sama dengan `scripts/admin/material_minimums_runtime_role.sql` | `GRANT` |
| M5 | Tambah `AIOS_STOCK_MINIMUMS_ENABLED=1` ke `runtime.env` (`sudo tee -a`), restart `aios` | `Stock minimums: enabled` di journal |
| M6 | Telegram: `status`, lalu `batas stok` | `Batas stok  : aktif`; "Belum ada batas stok." |
| M7 | Telegram: atur satu batas yang benar, lalu `stok` | Batas tersimpan; `stok` menampilkan ⚠️ bila menipis |

Rekap pagi membaca pengaturan yang sama dari `runtime.env`; tidak perlu
langkah lain.

## Kembali ke kondisi semula

- Hapus baris `AIOS_STOCK_MINIMUMS_ENABLED=1`, restart `aios`. `batas`
  dijawab "Batas stok belum diaktifkan."; `stok`, sisa bahan dan rekap
  kembali seperti sebelumnya.
- `0017_material_minimums.down.sql` menghapus tabel batas (hanya
  pengaturan; stok tidak berubah). Matikan pengaturannya dulu.
