# Koreksi stok dan peringatan input

Rencana kerja no 6 di `rencana_pengembangan.md`. Keputusan Owner
2026-12-06.

- **6a, peringatan di pratinjau barang masuk:** dibuat, belum aktif di
  server.
- **6b, pembatalan surat jalan lalu dicatat ulang:** belum dibuat.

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
| A | Surat jalan ganda | Nomor surat jalan dan supplier sama dengan surat jalan yang sudah tersimpan. Huruf besar/kecil dan spasi tidak dihitung. Kalau daftar supplier aktif, semua tulisan nama supplier yang sama ikut dihitung. Tanpa nomor surat jalan, tidak ada pemeriksaan. |
| B | Harga berbeda | Harga per satuan berbeda **lebih dari 20%** dari harga terakhir bahan itu, naik maupun turun. Kenaikan biasa (sampai 20%) lolos tanpa catatan. Setelah Simpan, harga baru menjadi patokan berikutnya. |
| C | Jumlah tidak biasa | Jumlah **lebih dari 3 kali** jumlah terbanyak bahan itu di satu surat jalan sebelumnya. Bahan baru tidak diperiksa. |

Contoh di pratinjau:

```
Perhatian, periksa lagi (kalau memang benar, tetap tekan Simpan):
⚠️ Surat jalan ganda? No. SJ-01 dari supplier ini sudah tercatat (tanggal 01-09-2025).
⚠️ "Kertas": harga Rp25.000, terakhir Rp2.500 (naik 900%).
⚠️ "Kertas": 15.000 lembar, paling banyak sebelumnya 1.500 lembar.
```

Batas 20% dan 3 kali bisa diubah kalau nanti terasa terlalu sering atau
terlalu jarang.

Tidak ada perubahan database: peringatan dibaca dari surat jalan yang sudah
tersimpan.

## Pemasangan 6a di server

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| P1 | Backup | `BACKUP OK` |
| P2 | Ambil kode terbaru | `KODE OK` |
| P3 | Restart `aios` | `Goods receipt: enabled` |
| P4 | Telegram: kirim form barang masuk dengan nomor surat jalan yang sudah pernah dicatat, **jangan tekan Simpan**, lalu `batal barang` | Pratinjau menampilkan "⚠️ Surat jalan ganda?" |

Kembali: kode sebelumnya, lalu restart. Tidak ada data yang berubah.

## Pengaman lain yang sudah ada

- Pratinjau sebelum Simpan.
- Baca foto surat jalan: angka disalin dari foto, sehingga salah ketik
  berkurang.
- Sisa bahan (`sisa_bahan.md`): "selisih lebih" biasanya berarti ada surat
  jalan yang belum dicatat; pemakaian yang terlalu besar bisa berarti ada
  barang masuk yang tercatat lebih.
- Owner diberi tahu setiap data dari Admin dan Karyawan.
- Rekap harian ke Owner (D) dibuat sesudah No 6.
