# Laporan pembelian (rencana No 8)

Disetujui Owner 2026-12-09 ("ok lakukan semua"). Bentuknya boleh meniru
Excel rekap pembelian Owner (`sumber_data_pembelian.md`).

## Tahap 1 (dikerjakan 2026-12-09): dari surat jalan yang dicatat bot

Rincian di bawah adalah **usulan awal**; Owner bisa minta diubah.

| Ketik di Telegram | Hasil |
|---|---|
| `laporan pembelian` | Pembelian **bulan ini** (WIB) |
| `laporan pembelian 11-2026` | Pembelian November 2026 (juga `11/2026`) |

Isi laporan:

- Ringkasan: jumlah surat jalan, jumlah supplier, total rupiah, dan
  naik/turun dibanding bulan lalu.
- **🏭 Per supplier**: jumlah surat jalan dan nilai. Bila daftar supplier
  (No 4) aktif, ejaan berbeda untuk satu supplier dihitung sekali.
- **📦 Per bahan**: jumlah, nilai, harga rata-rata, harga terendah–tertinggi.
  Ukuran yang ditulis terbalik (920x510 = 510x920) dihitung **satu bahan**
  (aturan Owner 2026-12-09); gramatur berbeda tetap bahan berbeda.
- **⚠️ Tanpa harga**: barang yang harganya tidak diisi disebutkan, tidak
  ditebak, dan tidak ikut total (permintaan Owner: peringatan saja).

Aturan:

- Bulan dihitung dari **waktu dicatat** di bot (sama dengan rekap pagi dan
  `ekspor`).
- Surat jalan yang dibatalkan tidak ikut.
- **Hanya Owner dan Admin.**
- Hanya membaca; tidak ada migrasi dan pengaturan baru. Aktif bersama
  barang masuk (journal `Purchase report: enabled`).

Contoh:

```
🧾 Laporan pembelian Desember 2026
3 surat jalan dari 2 supplier, total Rp8.116.000 (naik 35% dari bulan lalu Rp6.000.000).
⚠️ 1 barang tanpa harga, tidak ikut total (lihat di bawah).

🏭 Per supplier
- PT. A: 2 surat jalan, Rp7.366.000
- CV. B: 1 surat jalan, Rp750.000

📦 Per bahan
- SH EF 920x510: 4.000 lembar, Rp7.366.000, rata-rata Rp1.842/lembar (Rp1.829–Rp1.879) (termasuk ditulis SH EF 510x920)
- SH SF 600x1000: 500 lembar, Rp750.000, rata-rata Rp1.500/lembar
- Lem: 2,5 kg, harga belum ada
```

### Pemasangan di server

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| P1 | Ambil kode terbaru, restart `aios` | `KODE OK`; `Purchase report: enabled` di journal |
| P2 | Telegram: `laporan pembelian` | Laporan bulan ini |

Mematikan: kembali ke kode sebelumnya. Tidak ada data yang berubah.

## Tahap 2: PO, harga, sisa pesanan dan DP (disetujui Owner 2026-12-09)

Harapan Owner: **sekali kirim foto**, bot sudah tahu bahannya, harganya dan
kategorinya. Tidak ada daftar pilihan ukuran yang panjang (di Excel Owner
ada 27 ukuran dan 9 gramatur). Harga ada di **PO, nota dan DO**; surat jalan
hanya bukti barang masuk. Bentuk dan rumus mengikuti Excel rekap pembelian
Owner (`sumber_data_pembelian.md`), yang menurut Owner "sudah mendekati yang
diharapkan".

Keputusan Owner 2026-12-09:

1. **Cara mencatat PO**: foto PO atau DO dibaca AI, pratinjau, lalu Simpan
   (sama seperti foto surat jalan). Keterangan foto: `catat po` atau
   `catat do`; keduanya jalan yang sama, karena harga bisa ada di salah
   satunya saja. Nota menyusul nanti (keputusan Owner: PO dan DO untuk
   sementara).
2. **Siapa**: Owner dan Admin.
3. **Harga dibedakan per supplier**, dan harga **sudah termasuk PPN**.
4. **DP**: cukup dicatat dan diberi peringatan bila tidak sama dengan 50%.
   Pembayaran dan bukti transfer tidak dicatat.
5. **Data lama** dari Excel (88 foto PO, Juli 2025 sampai Oktober 2026) boleh
   dimasukkan ke bot sebagai data awal. Data yang janggal tetap hanya
   peringatan, bukan acuan (keputusan sebelumnya).
6. **Ekspor**: `ekspor` mengirim satu file, susunan dan rumus seperti Excel
   Owner. Bisa juga **hanya data yang diperlukan**, mis. `ekspor stok`
   mengirim Excel berisi stok bahan saja. Lembar barang masuk tanpa kolom
   Harga, Total dan Status (surat jalan yang dibatalkan tidak dimasukkan).
7. Di Telegram cukup **data seperlunya** (mis. `harga 600x1000`); data
   lengkap ada di file Excel.

Bahan dikenali dari **kategori** (EF / SF), **ukuran** (ditulis terbalik =
sama) dan **gramatur**; tidak perlu dipilih dari daftar.

Langkah (satu PR per langkah, urut):

| Kode | Isi |
|---|---|
| 8b | Catat PO dari foto PO atau DO (`catat po`, `catat do`): baris PO (kategori, ukuran, gramatur, dipesan, harga/lbr), supplier, tanggal; peringatan tulisan kurang jelas dan harga beda jauh. Harga terakhir per supplier dan bahan menjadi **daftar harga** otomatis; `harga` memakainya. |
| 8c | Masukkan data lama dari Excel Owner (skrip di server; file tidak masuk repo). |
| 8d | Surat jalan dicocokkan ke PO (kategori + ukuran + gramatur, supplier): diterima, sisa, status (Lengkap / Sebagian / Belum diterima). Bila ada beberapa PO yang masih terbuka untuk bahan yang sama, yang dipakai **PO terlama dulu**; pratinjau menyebut PO mana, dan Owner/Admin bisa memilih PO lain dengan tombol. Nilai surat jalan dari harga PO; `laporan pembelian` memakainya. |
| 8e | DP: DP diminta (dari foto) dicatat, peringatan bila tidak 50%. |
| 8f | `ekspor` menjadi satu file terpadu dengan rumus: Riwayat, EF, SF, Rekap, PO, Dokumen (DP), Rekap bulan, Stok. Ekspor sebagian: `ekspor stok`, `ekspor barang masuk`, `ekspor po`, `ekspor harga` (masing-masing satu lembar). |

Out per lembar dan potensi pcs/kodi ikut tercatat bila ada di data lama;
resep lengkap tetap No 7.
