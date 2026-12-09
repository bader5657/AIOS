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

## Tahap 2 (belum dikerjakan): PO, sisa pesanan dan DP — butuh keputusan Owner

Excel Owner juga berisi pesanan ke pabrik (PO): **dipesan**, **diterima**,
**sisa**, harga per lembar, **out per lembar**, potensi pcs/kodi, dan **DP
50%** (diminta, dibayar, bukti transfer). Bot belum mencatat PO; yang
dicatat baru surat jalan (= diterima). Sebelum dikerjakan, Owner perlu
memutuskan:

1. **Cara mencatat PO**: form ketikan seperti barang masuk, foto PO dibaca
   AI (seperti foto surat jalan), atau impor dari Excel/Google Sheets Owner?
2. **Siapa** yang mencatat PO dan DP: Owner saja, atau juga Admin?
3. **Pencocokan surat jalan ke PO**: otomatis menurut ukuran + gramatur
   (sisa = dipesan − diterima), atau dipilih dengan tombol saat Simpan?
4. **DP**: cukup dicatat dan diberi peringatan bila tidak sama dengan 50%
   (usulan di `sumber_data_pembelian.md`), atau juga pembayaran pelunasan?
5. **Out per lembar** dan potensi pcs/kodi: menunggu resep (No 7), atau
   dicatat di PO dulu seperti di Excel?
