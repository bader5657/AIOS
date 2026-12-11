# Isi server AIOS

Daftar semua yang terpasang di `aios-prod-01`, per 2026-12-06 (rencana kerja
E). Tujuannya: kalau server dipasang ulang atau dirawat orang lain, semua
ada di satu tempat. Tidak ada password, token, ID Telegram, atau isi
`runtime.env` di dokumen ini; hanya **nama** pengaturannya.

## Tempat

| Apa | Di mana |
|---|---|
| Kode | `/opt/aios-src` (Git, cabang `main`) |
| Pengaturan dan rahasia | `/opt/aios/runtime/config/runtime.env` (hanya root; tulis dengan `sudo tee -a`, jangan ditampilkan) |
| Dokumen dan foto | `/opt/aios/data/documents` |
| Backup | `/opt/aios/backups/daily` |
| Database | container Docker `aios-postgres` (PostgreSQL 17), database `aios`; dipasang dari `docker/postgres/compose.yml` dengan `scripts/deploy-postgres.sh` |
| Pengaturan database | `/opt/aios/docker/postgres/.env` (rahasia; ikut backup malam sebagai `postgres.env` sejak 2026-12-09; salinan juga di komputer Owner) |
| AI baca foto | container Docker `aios-ollama`, hanya `127.0.0.1:11434`, model `qwen2.5vl:7b` (cadangan); Otak Admin usaha memakai model `qwen3.5:4b` di container yang sama |
| AI baca foto cepat | Hostinger AI Router (`router.hostinger.com`), model `claude-haiku-5.5`, kunci `AIOS_AI_ROUTER_API_KEY` di `runtime.env`; kredit diisi di hPanel. Tidak dipakai bila ada kunci Anthropic |
| Claude (Otak dan baca foto) | API Anthropic, model `claude-haiku-5-5`, kunci `AIOS_ANTHROPIC_API_KEY` di `runtime.env` (sejak 2026-12-11); kredit diisi di Claude Console (platform.claude.com); pustaka `anthropic` di venv dari `requirements.txt` |
| Bot | `aios.service` (systemd) |

## Fitur dan pengaturannya

Setiap fitur hidup kalau barisnya ada di `runtime.env`, lalu `aios`
di-restart. Di journal (`journalctl -u aios`) muncul `...: enabled`, dan di
Telegram `status` menampilkan `aktif`.

| Fitur | Pengaturan di `runtime.env` | Baris di journal | Baris di `status` | Dokumen |
|---|---|---|---|---|
| Pelanggan | `AIOS_CUSTOMER_REGISTRATION_ENABLED=1`, `AIOS_CUSTOMER_REGISTRATION_DATABASE_URL` | `Customer registration: enabled` | `Pelanggan   : aktif` | `2026-12-05-customer-registration-production-activation.md` |
| Barang masuk | `AIOS_GOODS_RECEIPT_ENABLED=1`, `AIOS_GOODS_RECEIPT_DATABASE_URL` | `Goods receipt: enabled` | `Barang masuk: aktif` | `2026-12-05-goods-receipt-production-activation.md` |
| Baca foto | `AIOS_GOODS_RECEIPT_PHOTO_ENABLED=1`; cepat lewat Claude bila ada `AIOS_ANTHROPIC_API_KEY` (opsional `AIOS_ANTHROPIC_MODEL`, `AIOS_ANTHROPIC_DAILY_LIMIT`), kalau tidak lewat AI Router bila ada `AIOS_AI_ROUTER_API_KEY` (opsional `AIOS_AI_ROUTER_MODEL`, `AIOS_AI_ROUTER_DAILY_LIMIT`) | `Goods photo reading: enabled (Claude first, local fallback)`, `(AI Router first, local fallback)` atau `(local AI only)` | `Baca foto   : aktif (Claude, cadangan AI lokal)`, `aktif (AI Router, cadangan AI lokal)` atau `aktif` | sama, dan `docs/business/goods_receipt_telegram_v1.md` |
| Admin / Karyawan | `AIOS_BUSINESS_MEMBERS_ENABLED=1` | `Business members: enabled` | `Pendaftaran : aktif` | `docs/business/sistem_peran.md` |
| Daftar supplier | `AIOS_SUPPLIERS_ENABLED=1` | `Suppliers: enabled` | `Supplier    : aktif` | `docs/business/daftar_supplier.md` |
| Sisa bahan | `AIOS_STOCK_COUNT_ENABLED=1` | `Stock count: enabled` | `Sisa bahan  : aktif` | `docs/business/sisa_bahan.md` |
| Koreksi barang masuk | `AIOS_RECEIPT_CORRECTION_ENABLED=1` | `Receipt correction: enabled` | `Koreksi     : aktif` | `docs/business/koreksi_stok.md` |
| Batas stok (stok menipis) | `AIOS_STOCK_MINIMUMS_ENABLED=1` (juga dibaca rekap pagi, bila barang masuk aktif) | `Stock minimums: enabled` | `Batas stok  : aktif` | `docs/business/stok_menipis.md` |
| PO pembelian (foto PO, daftar harga per supplier) | `AIOS_PURCHASE_ORDERS_ENABLED=1` (bila barang masuk aktif; baca foto memakai pengaturan Baca foto) | `Purchase orders: enabled` | `PO          : aktif` | `docs/business/laporan_pembelian.md` (8b) |
| Produk dan resep bahan | `AIOS_PRODUCTS_ENABLED=1` (bila barang masuk aktif) | `Products: enabled` | `Produk      : aktif` | `docs/business/produk_resep.md` |
| Otak Admin usaha (kalimat biasa) | `AIOS_BRAIN_ENABLED=1` (bila barang masuk aktif; opsional `AIOS_BRAIN_MODEL`, bawaan `qwen3.5:4b`, dan `AIOS_BRAIN_OLLAMA_URL`); Claude lebih dulu bila ada `AIOS_ANTHROPIC_API_KEY` | `Admin brain: enabled` | `Otak        : aktif (AI lokal)` atau `aktif (Claude, cadangan AI lokal)` | `docs/business/otak_admin.md` |

Peringatan di pratinjau barang masuk (6a), riwayat harga (`harga`,
`docs/business/riwayat_harga.md`; journal `Price history: enabled`),
ekspor Excel (`ekspor`, `docs/business/ekspor_excel.md`; journal
`Goods export: enabled`) dan laporan pembelian (`laporan pembelian`,
`docs/business/laporan_pembelian.md`; journal `Purchase report: enabled`)
tidak punya pengaturan sendiri; selalu aktif
bersama barang masuk. Laporan pemakaian bahan (`pemakaian`,
`docs/business/pemakaian_bahan.md`; journal `Material usage: enabled`)
aktif bersama sisa bahan.

Ketergantungan: **supplier, sisa bahan, koreksi dan batas stok** hanya jalan bila barang
masuk juga aktif. **Baca foto** tetap tertulis `aktif` di `status`, tetapi
foto ditolak bila barang masuk mati. Admin / Karyawan memakai koneksi
database barang masuk (`AIOS_GOODS_RECEIPT_DATABASE_URL`).

Mematikan satu fitur: hapus barisnya dari `runtime.env`, restart `aios`.
Data yang sudah tersimpan tidak berubah. Mematikan barang masuk ikut
mematikan fitur-fitur yang bergantung padanya.

## Migrasi database (urutan)

Dijalankan sekali, masing-masing dalam satu transaksi:
`docker exec -i aios-postgres psql -U aios -d aios -v ON_ERROR_STOP=1 --single-transaction < /opt/aios-src/migrations/postgres/<file>.up.sql`.

| Migrasi | Isi | Hak akses bot (`scripts/admin/`) |
|---|---|---|
| 0001 | Registry file/foto | — |
| 0002–0005 | Stok bahan, surat jalan, gerakan stok | — (hak akses diberi di 0009) |
| 0006–0008 | Pelanggan, Owner, konfirmasi, audit, nomor telepon | `customer_registration_runtime_role.sql` |
| 0009 | Barang masuk lewat Telegram | `goods_receipt_runtime_role.sql` |
| 0010 | Admin / Karyawan | `business_members_runtime_role.sql` |
| 0011 | Barang masuk untuk Admin / Karyawan | — |
| 0012 | Pelanggan untuk Admin / Karyawan | `customer_members_runtime_role.sql` |
| 0013 | Daftar supplier | `suppliers_runtime_role.sql` |
| 0014 | Ganti nama dan gabung supplier | `supplier_changes_runtime_role.sql` |
| 0015 | Sisa bahan | `stock_counts_runtime_role.sql` |
| 0016 | Pembatalan surat jalan | `receipt_cancellations_runtime_role.sql` |
| 0017 | Batas stok minimum | `material_minimums_runtime_role.sql` |
| 0018 | PO pembelian | `purchase_orders_runtime_role.sql` |
| 0019 | Koreksi PO | `purchase_order_cancellations_runtime_role.sql` |
| 0020–0027 | PO, produk, HPP, stok barang jadi, penjualan (lihat dokumen bisnis masing-masing) | file `*_runtime_role.sql` sesuai dokumennya |
| 0028 | Keuangan: dompet dan catatan uang (`docs/business/keuangan.md`) | `finance_runtime_role.sql` |
| 0029 | Keuangan: impor rekening koran BCA, pratinjau lalu simpan atau batal (`docs/business/keuangan.md`, K1-b) | `finance_import_runtime_role.sql` |

Setiap migrasi punya file `.down.sql`. Jangan dijalankan tanpa dipandu:
sebagian ikut menghapus data. `0015` dan `0016` menolak berjalan bila sudah
ada laporan sisa bahan atau pembatalan surat jalan.

Bot memakai dua role database: `aios_customer_runtime` (pelanggan) dan
`aios_goods_receipt_runtime` (barang masuk, Admin / Karyawan, supplier, sisa
bahan, koreksi, batas stok). Hak aksesnya dibatasi per tabel: catatan riwayat (surat
jalan, gerakan stok, laporan sisa, pembatalan, audit) hanya bisa ditambah,
tidak bisa diubah atau dihapus lewat bot. Batas stok hanya pengaturan, jadi
boleh diubah dan dihapus.

## Jadwal otomatis

| Jadwal | Unit systemd | Kapan | Dokumen |
|---|---|---|---|
| Backup malam | `aios-backup.timer` | 02.17 WIB, disimpan 14 hari | `daily-backup.md` |
| Pemantauan | `aios-health.timer` | setiap 10 menit; laporan pagi 07.00 WIB | `monitoring.md` |
| Rekap harian ke Owner | `aios-recap.timer` | 08.00 WIB, kegiatan kemarin | `docs/business/rekap_harian.md` |

File unit ada di `deploy/systemd/`. Pasang: salin ke `/etc/systemd/system/`,
`systemctl daemon-reload`, `systemctl enable --now <nama>.timer`. Cek:
`systemctl list-timers`. Matikan: `systemctl disable --now <nama>.timer`.

## Memasang ulang dari nol (urutan)

1. Docker, kode di `/opt/aios-src`, `runtime.env` (dari backup; isinya
   rahasia), dan `/opt/aios/docker/postgres/.env` (dari `postgres.env` di backup atau
   salinan di komputer Owner). Lalu container `aios-postgres` dengan
   `scripts/deploy-postgres.sh`.
2. Pulihkan database dari backup terakhir (cara di `daily-backup.md`;
   `aios-roles.sql` dulu, supaya role bot ikut kembali), atau untuk database
   kosong: buat role `aios_customer_runtime` dan `aios_goods_receipt_runtime`
   dengan password acak (cara di runbook aktivasi pelanggan dan barang
   masuk), cocokkan dengan alamat database di `runtime.env`, lalu migrasi
   0001–0019 berurutan beserta hak aksesnya, lalu daftarkan Owner
   (`scripts/bootstrap_business_owner.py`, dipandu).
3. `aios.service`, lalu ketiga timer di atas.
4. Bila baca foto dipakai: container `aios-ollama` dan model (lihat
   `docs/business/goods_receipt_photo_activation_runbook.md` F0).
5. Cek: `status` di Telegram menampilkan semua fitur `aktif`.

Setiap langkah dijalankan dengan dipandu, satu per satu, dengan backup lebih
dulu.

## Tesseract dan pembaca PDF untuk impor rekening (K1-b)

Dipasang sekali oleh Owner di server (`aiosadmin@aios-prod-01`). Pemasangan ini tidak mengubah apa pun sampai migrasi 0029 dijalankan.

1. Perbarui daftar paket: `sudo apt-get update`. Hasil: tidak ada baris yang diawali `E:`.
2. Pasang Tesseract dan alat PDF: `sudo apt-get install -y tesseract-ocr tesseract-ocr-eng poppler-utils`. Hasil: selesai tanpa `E:`.
3. Pasang pustaka Python ke venv bot: `/opt/aios/runtime/venv/bin/pip install -q pdfplumber==0.11.11 pdf2image==1.17.1 pytesseract==0.3.13`. Hasil: selesai tanpa pesan error.
4. Cek: `tesseract --version`. Hasil: baris pertama berisi `tesseract 5.`.

Versi yang sama tercantum di `requirements.txt`.
