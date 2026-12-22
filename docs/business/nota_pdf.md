# Nota PDF (rencana No 10b-4)

Keputusan Owner 2026-12-10 (No 10):

- Nota/invoice untuk sementara dikirim ke **Owner dan Admin saja**, tidak
  langsung ke pelanggan. Ke depan bisa langsung ke pelanggan.
- **Tempo dan jatuh tempo tidak dicetak** di nota untuk pelanggan; keduanya
  tetap terlihat di bot.

Dikerjakan sebagai usulan 3 dari 3 sesudah uji pesanan sungguhan pertama
(P-0001).

## Cara pakai

| Ketik di Telegram | Hasil | Siapa |
|---|---|---|
| `nota pdf P-1` (juga `cetak P-1`, `invoice P-1`) | File `Nota-P-0001.pdf` dikirim ke yang meminta | Owner, Admin |

Bila perlu, PDF diteruskan sendiri ke pelanggan, misalnya lewat WhatsApp.

Isi nota (satu halaman A5; lebih dari 28 baris lanjut ke halaman berikutnya):

- kop usaha (nama dan alamat), bila sudah diisi di server (lihat di bawah);
- **NOTA**, nomor pesanan dan tanggal pesanan;
- **Kepada**: nama, kota dan alamat pelanggan (alamat bila migrasi 0027
  sudah dipasang);
- tabel: No, Banyaknya, Nama Barang, Harga, Jumlah. Banyaknya dan harga
  ditulis dengan satuan yang dipakai, misalnya `40 kodi` dan
  `Rp30.000/kodi`;
- **TOTAL**. Bila sudah ada pembayaran: Dibayar, lalu **LUNAS** atau
  **Sisa**;
- tempat tanda tangan Penerima dan Hormat kami;
- tanggal cetak.

Pesanan yang dibatalkan tidak bisa dicetak.

PDF dibuat tanpa pustaka tambahan, dengan huruf standar PDF, jadi server
tidak perlu memasang apa pun. Huruf di luar Latin (misalnya emoji) diganti
tanda `?`.

## Kop usaha (pilihan)

Nama dan alamat usaha dibaca dari `runtime.env`:

- `AIOS_BUSINESS_NAME`, misalnya nama toko;
- `AIOS_BUSINESS_ADDRESS`, misalnya alamat dan nomor telepon.

Keduanya paling banyak 80 huruf. Bila tidak diisi, nota dimulai dengan
tulisan **NOTA** saja. Setelah diisi, layanan perlu di-restart.

## Database

Tidak ada migrasi.

## Pemasangan di server

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| N1 | Ambil kode terbaru dan restart | `KODE OK`, `active` |
| N2 | Telegram: `nota pdf P-1` | File `Nota-P-0001.pdf` untuk Irfan, Rp3.550.000, LUNAS, tanpa tempo |
| N3 | (dikerjakan 2026-12-22 setelah Peta AIOS 90%, Owner: "lanjut N3") Kotak N3a di bawah: backup `runtime.env`, Owner mengetik nama dan alamat usaha di server (tidak lewat chat), restart | `KOP OK` dan `active` |
| N3b | Web 💬 Ketik: `nota pdf P-1` | Nama dan alamat usaha tercetak di atas NOTA |

N3 selesai 2026-12-22: N3a `KOP OK` dan `active`; N3b lulus (Owner: "Ya", kop tercetak).

N3a (sebagai `aiosadmin` di `aios-prod-01`; berhenti tanpa mengubah apa pun bila kop sudah pernah diisi):

```bash
F=/opt/aios/runtime/config/runtime.env && if sudo grep -q "^AIOS_BUSINESS_NAME=" "$F"; then echo "KOP SUDAH ADA"; else sudo cp -p "$F" "$F.bak-n3" && read -rp "Nama usaha: " N && read -rp "Alamat dan telepon: " A && printf 'AIOS_BUSINESS_NAME=%s\nAIOS_BUSINESS_ADDRESS=%s\n' "$N" "$A" | sudo tee -a "$F" >/dev/null && echo "KOP OK" && sudo systemctl restart aios && sleep 15 && systemctl is-active aios; fi
```

Ketik tanpa tanda kutip; paling banyak 80 huruf masing-masing.
