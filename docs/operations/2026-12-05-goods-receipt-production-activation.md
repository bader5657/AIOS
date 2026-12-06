# Aktivasi barang masuk dan baca foto di produksi — 2026-12-05

Catatan operasional, ditulis 2026-12-06 (rencana kerja E). Dikerjakan oleh
Owner di server `aios-prod-01`, dipandu langkah demi langkah. Tidak ada
password, ID numerik Telegram, atau nilai `runtime.env` yang dicatat di sini.

Hasil keluaran setiap langkah tidak disimpan pada hari itu; catatan ini
menyusun ulang dari runbook yang dipakai, `docs/engineering-journal.md`, dan
keadaan server yang terlihat sesudahnya.

## Kondisi awal

- Pencatatan pelanggan sudah aktif (Owner aktif di `business_owner`), lihat
  `2026-12-05-customer-registration-production-activation.md`.
- Backup malam sudah terpasang (`daily-backup.md`).
- Tabel 0002–0007 sudah ada; `material_stock` dan `material_receipts` kosong.

## Langkah yang dilakukan

1. Barang masuk dengan form ketikan (PR #336), mengikuti
   `docs/business/goods_receipt_production_activation_runbook.md` G0–G8:
   backup, ambil kode, migrasi `0009_goods_receipt_telegram` dalam satu
   transaksi, role `aios_goods_receipt_runtime` dengan password acak (tidak
   ditampilkan) dan `scripts/admin/goods_receipt_runtime_role.sql`, lalu
   `AIOS_GOODS_RECEIPT_DATABASE_URL` dan `AIOS_GOODS_RECEIPT_ENABLED=1` di
   `runtime.env`, restart. Journal: `Goods receipt: enabled`.
2. Uji nyata: surat jalan asli dicatat lewat form, `stok` sesuai surat jalan.
   Data ini tetap tersimpan (surat jalan asli).
3. Baca foto dengan AI lokal (PR #338, menggantikan layanan berbayar di
   PR #337), mengikuti `docs/business/goods_receipt_photo_activation_runbook.md`
   F0–F6: container `aios-ollama` (hanya `127.0.0.1:11434`, batas 10 GB RAM dan
   3 CPU, model `qwen2.5vl:7b`), backup, ambil kode,
   `AIOS_GOODS_RECEIPT_PHOTO_ENABLED=1`, restart. Journal:
   `Goods photo reading: enabled`.
4. Uji nyata: foto surat jalan asli dibaca dan mengisi form; Simpan hanya
   setelah isinya dicek.

## Yang teramati sesudahnya

- Satu foto dibaca 6 sampai 8 menit (server tanpa GPU). Bot memberi tahu
  "bisa sampai 10 menit". Pilihan mempercepat ada di rencana kerja 6c.
- AI kadang salah membaca angka coli atau nama supplier (contoh 2026-12-06:
  "PT. UNIVERSAL JASA" untuk "PT. UNIVERSAL JASA KEMAS"). Form selalu lewat
  pratinjau; jumlah coli yang tidak cocok ditolak bot.

## Kembali ke kondisi semula

- Baca foto: hapus baris `AIOS_GOODS_RECEIPT_PHOTO_ENABLED=1`, restart. Form
  ketikan tetap jalan. Bebaskan RAM: `docker rm -f aios-ollama`.
- Barang masuk: hapus baris `AIOS_GOODS_RECEIPT_ENABLED=1`, restart. Data
  tetap tersimpan.
- Database: pulihkan dari backup malam **hanya bila terpaksa** dan dipandu.
  Memulihkan backup lama **menghapus semua catatan sesudah backup itu**
  (barang masuk, sisa bahan, pelanggan, termasuk surat jalan asli dari uji
  hari itu). Sebelumnya buat backup baru dan catat data yang lebih baru supaya
  bisa dimasukkan lagi. Untuk satu surat jalan yang salah, pakai
  `koreksi barang masuk` (`docs/business/koreksi_stok.md`), bukan pemulihan.

## Pembaruan setelah aktivasi

| Tanggal | PR | Isi | Migrasi / hak akses |
|---|---|---|---|
| 2026-12-05 | #344 | Barang masuk untuk Admin / Karyawan, Owner diberi tahu | 0011 |
| 2026-12-05 | #347, #349, #351 | Daftar supplier, ganti nama dan gabung, tombol | 0013, 0014; `suppliers_runtime_role.sql`, `supplier_changes_runtime_role.sql` |
| 2026-12-06 | #352 | Sisa bahan | 0015; `stock_counts_runtime_role.sql` |
| 2026-12-06 | #354, #355 | Peringatan di pratinjau; pembatalan surat jalan | 0016; `receipt_cancellations_runtime_role.sql` |

Rincian setiap pembaruan ada di dokumen fiturnya (`docs/business/`); daftar
lengkap ada di `isi_server.md`.
