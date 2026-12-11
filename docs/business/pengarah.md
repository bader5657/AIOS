# Pengarah ke staf ahli (rancangan)

Status: **rancangan disetujui Owner 2026-12-11**. Belum ada kode.

Pengarah adalah bagian dari Otak. Tugasnya: membaca pesan dari Owner atau
Admin, lalu menentukan **staf ahli mana** yang menanganinya. Setelah itu
staf ahli tersebut yang menjawab dengan perintah dan aturannya sendiri.

## Jawaban Owner (2026-12-11)

| No | Pertanyaan | Jawaban Owner | Artinya |
|---|---|---|---|
| 1 | Apa yang diarahkan? | "semua admin"; dijelaskan: "owner plus admin" | Semua pesan dari Owner dan Admin: kalimat, foto, dan file |
| 2 | Ke staf ahli mana? | "usaha dan keuangan" | Admin usaha dan Keuangan |
| 3 | Kalau ragu? | "Buat keduanya" | Bila yakin, memilih sendiri dan menyebutkan pilihannya; bila ragu, bertanya balik dengan tombol |
| 4 | Siapa yang boleh? | "Admin dan owner" | Owner dan Admin; Karyawan tidak |
| 5 | Kapan bekerja? | "Setiap hari ketika dibutuhkan" | Hanya saat ada pesan, tanpa jadwal tetap; rekap pagi 08.00 tetap seperti sekarang |

## Cara kerja

1. **Perintah yang sudah dikenal tetap jalan seperti biasa.** Contoh: `stok`,
   `piutang`, `keluar 850rb listrik dari Kas Toko`. Pengarah tidak ikut campur.
2. **Foto dan file** diarahkan seperti sekarang: surat jalan, PO, dan nota
   penjualan ke Admin usaha. PDF e-Statement BCA (K1-b) ke Keuangan, **hanya
   dari Owner**: rekening BCA itu dompet campuran, yang hanya untuk Owner
   (`keuangan.md`). Bila Admin mengirimnya, Pengarah menolak dan tidak
   membaca isinya.
3. **Kalimat biasa** yang tidak dikenali diperiksa Pengarah:
   - **Langkah A, di server, tanpa AI.** Bila kalimat menyebut uang
     (saldo, dompet, rekening, BCA, gaji, listrik, keluar/masuk, ...), kalimat
     itu **tidak dikirim ke Claude**, sesuai aturan Keuangan
     (`keuangan.md`): data keuangan tidak boleh keluar dari server.
   - **Langkah B, memilih staf ahli.** Kalimat uang dijawab AI lokal (Qwen);
     kalimat lain dijawab Claude seperti Otak sekarang (`otak_admin.md`).
     AI menjawab: staf ahli (`usaha` / `keuangan` / `ragu`) dan perintahnya.
4. **Bila yakin**, Pengarah menyebut pilihannya, lalu staf ahli bekerja:
   ```
   🧭 Ke Keuangan: dompet
   ```
5. **Bila ragu**, Pengarah bertanya dengan tombol:
   ```
   🧭 Pesan ini untuk siapa?
   "uang dari pesanan kemarin masuk ke dompet mana?"
   [📦 Admin usaha] [💰 Keuangan] [❌ Batal]
   ```
   Tombol berlaku 10 menit, sekali pakai, hanya untuk orang yang menulis
   kalimatnya (sama dengan tombol Jalankan di Otak).
6. **Perintah yang mengubah data** tetap menunggu tombol **[✅ Jalankan]**,
   seperti di Otak sekarang.

## Hak akses

- Owner: Admin usaha dan Keuangan (semua dompet).
- Admin: Admin usaha, dan Keuangan **dompet usaha saja**. PDF e-Statement
  BCA dari Admin ditolak.
- Karyawan: tidak memakai Pengarah. Perintah dan form biasa tetap jalan.
- Hak akses diperiksa lagi oleh staf ahli tujuan, jadi Pengarah tidak bisa
  membuka sesuatu yang biasanya tertutup.

## Contoh (fiktif)

| Kalimat | Arah | Perintah |
|---|---|---|
| "stok SH EF tinggal berapa?" | Admin usaha (Claude) | `stok` |
| "tadi bayar listrik 500 ribu pakai kas" | Keuangan (AI lokal) | `keluar 500rb listrik dari Kas Toko` + tombol Jalankan |
| "berapa utang Irfan?" | Admin usaha (AI lokal) | `piutang` |
| "uang dari pesanan kemarin masuk ke dompet mana?" | ragu | tombol pilihan |
| "saldo semua dompet" | Keuangan (AI lokal) | `dompet` |

## Belum termasuk

- Staf ahli lain (mis. Konten).
- Ingatan, Perencana, Penasihat (K5).
- Pesan terjadwal baru.
- Form panjang (pesanan baru, barang masuk) lewat kalimat.

## Keputusan tambahan Owner (2026-12-11)

- Utang pelanggan (piutang) langsung ke **Admin usaha**, tanpa tombol
  pilihan. Contoh: "berapa utang Irfan?" → `piutang`. Kalimat ini tetap
  dijawab AI lokal karena menyebut utang.
