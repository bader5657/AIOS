# Barang masuk: runbook aktivasi produksi

Prosedur, bukan catatan eksekusi. Dijalankan Owner di `aios-prod-01` sebagai
`aiosadmin`, satu langkah sekali, dengan screenshot hasil setiap langkah.
Tidak ada password yang ditampilkan atau dicatat.

Prasyarat: PR barang masuk sudah di-merge; fitur pelanggan aktif
(`business_owner` berisi Owner aktif).

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| G0 | Snapshot VPS di hPanel | Snapshot baru terlihat |
| G1 | `systemctl start aios-backup.service`, cek journal | `BACKUP OK` |
| G2 | Cek prasyarat database: tabel 0002–0007 ada, `material_stock`/`material_receipts` kosong, `goods_receipt_confirmations` belum ada, role `aios_material_receipt_candidate_writer` ada | Semua `OK` |
| G3 | `git merge --ff-only origin/main`, cek `KODE OK` | `KODE OK` |
| G4 | Migrasi 0009 dalam satu transaksi: `psql -v ON_ERROR_STOP=1 --single-transaction` | `ALTER TABLE`, `CREATE INDEX`, `CREATE TABLE` … tanpa error |
| G5 | Buat role `aios_goods_receipt_runtime` (password acak dari `openssl rand -hex 24`, tidak ditampilkan), jalankan `scripts/admin/goods_receipt_runtime_role.sql`, tambahkan `AIOS_GOODS_RECEIPT_DATABASE_URL` dan `AIOS_GOODS_RECEIPT_ENABLED=1` ke `runtime.env` dengan `sudo tee -a` | `GRANT` ×8; dua baris baru di `runtime.env` (nilai tidak ditampilkan) |
| G6 | `systemctl restart aios`, journal | `Goods receipt: enabled` |
| G7 | Telegram: `status` | `Barang masuk: aktif` |
| G8 | Telegram: `catat barang masuk` → isi dengan **surat jalan asli** → periksa pratinjau → Simpan → `stok` | Stok sesuai surat jalan |

G8 memakai data asli karena stok yang sudah disimpan belum bisa dikoreksi
lewat bot (lihat `goods_receipt_telegram_v1.md`).

## Kembali ke kondisi semula

- Matikan fitur: hapus baris `AIOS_GOODS_RECEIPT_ENABLED=1` dari `runtime.env`,
  restart. Bot membalas "Fungsi barang masuk belum diaktifkan."
- Jika G4/G5 gagal sebelum ada data: `0009_goods_receipt_telegram.down.sql`,
  lalu `DROP ROLE aios_goods_receipt_runtime` setelah mencabut grant.
- Darurat: pulihkan dari backup G1 atau snapshot G0 (dipandu).
