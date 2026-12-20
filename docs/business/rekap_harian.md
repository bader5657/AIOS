# Rekap harian ke Owner

Status: **aktif di server** (PR #357, 2026-12-06). Rencana kerja D di
`rencana_pengembangan.md`. Keputusan Owner 2026-12-06: dikirim **pukul 08.00
WIB**, berisi kegiatan **kemarin**.

## Isi

Satu pesan Telegram ke Owner (dibagi beberapa pesan kalau terlalu panjang):

- **Ringkasan**: jumlah barang masuk, surat jalan dibatalkan, laporan sisa
  bahan, pelanggan baru, dan berapa hal yang perlu dicek.
- **📦 Barang masuk**: supplier, nomor surat jalan, jam, siapa yang mencatat,
  dan setiap barang. Tanda ⚠️ bila:
  - **nomor surat jalan yang sama sudah tercatat**, dari supplier **mana
    pun** (lebih luas dari peringatan di pratinjau, supaya nama supplier
    yang terbaca berbeda tetap ketahuan);
  - harga berbeda **lebih dari 20%** dari harga sebelumnya untuk bahan itu;
  - jumlah **lebih dari 3 kali** jumlah terbanyak sebelumnya.
  Surat jalan yang sudah dibatalkan ditandai "(sudah dibatalkan)" dan tidak
  diberi tanda ⚠️.
- **🗑 Surat jalan dibatalkan**: nomor, supplier, kapan dicatat, kapan dan
  oleh siapa dibatalkan.
- **📋 Sisa bahan**: setiap laporan, siapa, dan setiap bahan: terpakai,
  tetap, atau ⚠️ selisih lebih.
- **👤 Pelanggan baru**: nama, kota, siapa yang mencatat.
- **📉 Stok menipis** (bila batas stok aktif, `stok_menipis.md`): setiap
  bahan yang stoknya di bawah atau sama dengan batasnya, saat rekap dibuat.
  Juga dikirim pada hari tanpa kegiatan.
- **🧾 Pesanan dicatat** dan **💰 Pembayaran dicatat** (penjualan aktif,
  `laporan_penjualan.md`): pesanan dan pembayaran yang dicatat kemarin,
  dengan siapa yang mencatat.
- **💳 Tagihan jatuh tempo** (penjualan aktif): pesanan belum lunas yang
  jatuh temponya sudah lewat, hari ini, atau dalam 3 hari. Juga dikirim pada
  hari tanpa kegiatan.
- **💰 Keuangan usaha kemarin** (bila ada catatan): jumlah dan total masuk
  dan keluar usaha yang dicatat kemarin. Transfer antar dompet, modal, dan
  catatan yang sudah dibatalkan tidak dihitung.
- **🏷 Belum dikategorikan** (bila ada): jumlah catatan impor BCA yang masih
  lain-lain. Juga ditampilkan pada hari tanpa kegiatan. Ketik
  `belum dikategorikan` di bot untuk daftarnya.
- **🗺️ Peta AIOS** (hanya hari Senin, Chief of Staff CS2, `peta_aios.md`): pesan
  tambahan berisi persen AIOS menuju 90%, yang sedang dikerjakan, berikutnya,
  dan yang menunggu keputusan Owner.
- **📣 Ide konten minggu ini** (hanya hari Senin, bila penjualan aktif;
  Pembuat Konten KT2, `pembuat_konten.md`): sampai 5 produk yang layak
  diposting minggu ini, dipilih kode (paling laris 30 hari, stok paling banyak,
  belum pernah dibuat konten); produk yang sudah dibuat drafnya 7 hari terakhir
  dilewati. Tanpa angka, tanpa AI; tiap ide dengan perintah `buat konten … untuk …`
  yang tinggal diketik. Bila gagal dibaca, rekap tetap terkirim tanpa bagian ini.
- Hari tanpa kegiatan: "Tidak ada catatan kemarin."

Contoh:

```
🗓️ Rekap AIOS Sabtu 05-12-2026
2 barang masuk, 0 dibatalkan, 1 laporan sisa bahan, 0 pelanggan baru.
⚠️ 2 hal perlu dicek (tanda ⚠️ di bawah).

📦 Barang masuk (2)
1. Suplier Box · SJ-01 · 09:12 oleh Owner
   - Lem Pelangi: 200 kg × Rp31.000
2. Lain Supplier · SJ-01 · 14:05 oleh Budi (Karyawan)
   - Lem Pelangi: 700 kg × Rp40.000
   ⚠️ No. SJ-01 juga tercatat dari Suplier Box (05-12-2026)
   ⚠️ Lem Pelangi: harga Rp40.000, sebelumnya Rp31.000 (naik 29%)

📋 Sisa bahan (1 laporan)
- 16:00 oleh Owner:
   Lem Pelangi: 900 kg → 850 kg (terpakai 50 kg)
```

## Cara kerja

- `scripts/admin/aios_daily_recap.py`, dijalankan oleh `aios-recap.timer`
  setiap hari 08.00 WIB (`deploy/systemd/aios-recap.service` dan `.timer`).
- Membaca database **hanya baca** (`default_transaction_read_only`), seperti
  pemantauan: tidak ada yang diubah, tidak ada migrasi dan tidak ada hak
  akses baru.
- Dikirim ke Owner aktif (dari tabel `business_owner`) dengan token bot dari
  `runtime.env`. Tidak ada ID yang disimpan di konfigurasi.
- Kalau server mati pukul 08.00, rekap dikirim begitu server hidup lagi
  (`Persistent=true`), tetap untuk hari kemarin dari saat dikirim.

## Pemasangan di server (sekali)

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| R1 | Ambil kode terbaru | `KODE OK` |
| R2 | Salin `aios-recap.service` dan `aios-recap.timer` ke `/etc/systemd/system/`, lalu `systemctl daemon-reload` | tidak ada pesan |
| R3 | Jalankan sekali: `systemctl start aios-recap.service`, lalu `journalctl -u aios-recap.service -n 5` | `RECAP OK day=... sent=...`; rekap kemarin muncul di Telegram |
| R4 | Aktifkan jadwal: `systemctl enable --now aios-recap.timer`, lalu `systemctl list-timers aios-recap.timer` | jadwal berikutnya besok 08.00 WIB |

## Mematikan

`systemctl disable --now aios-recap.timer`. Tidak ada data yang berubah.
