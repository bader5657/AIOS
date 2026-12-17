# Menu tombol (rencana M1)

Owner 2026-12-15: "buatkan menunya biar saya tinggal klik". Perintah Admin
usaha yang sudah ada sekarang bisa dipilih lewat tombol. Tanpa migrasi, tanpa
pengaturan baru di `runtime.env`.

## Cara membuka

- Ketik `/start` atau `/menu`, atau ketik `menu`.
- Setelah `/start`, di chat pribadi muncul tombol **📋 Menu** di bawah kotak
  ketik. Tombol itu tetap ada; tekan kapan saja untuk membuka menu.
- Tombol **Menu** bawaan Telegram (di kiri kotak ketik) juga berisi `/menu`.

## Isi menu

| Bagian | Tombol → perintah yang dijalankan |
|---|---|
| 📦 Stok | Stok bahan `stok`, Stok barang jadi `stok barang`, Catat stok masuk `catat stok`, Update stok `update stok`, Catat produksi `produksi`, Catat beli jadi `beli jadi`, Pemakaian bahan `pemakaian` |
| 🧾 Penjualan | Pesanan `pesanan`, Piutang `piutang`, Daftar pelanggan `pelanggan`, Tambah pelanggan `catat pelanggan`, Laporan penjualan `laporan penjualan` |
| 🏷️ Produk | Daftar dan tambah produk `produk`, Baca produk dari foto (penjelasan saja), HPP `hpp` |
| 🛒 Pembelian | Catat barang masuk `catat barang masuk`, Catat PO `catat po`, Sisa PO `sisa po`, Laporan pembelian `laporan pembelian`, Harga bahan `harga`, Daftar supplier `supplier` |
| 💰 Keuangan | Saldo dompet `dompet`, Cara pakai keuangan `keuangan` |
| ⚙️ Lainnya | Ekspor Excel `ekspor`, Status bot `status`, Ingatan ejaan dan nama `ingatan` (memori pilihan, M2) |

## Aturan

- Tombol menjalankan perintah **persis seperti bila diketik** oleh orang yang
  menekan tombol. Hak akses (Owner / Admin / Karyawan) dan langkah
  Simpan / Batal tidak berubah. Menu sendiri tidak menyimpan apa pun.
- Perintah yang perlu diisi (form produk, pesanan, barang masuk, update stok)
  tetap mengirim form atau cara pengisiannya; isinya tetap diketik lalu dikirim.
- Bila fiturnya belum aktif di server, bot menjawab "Fitur ini belum aktif di
  server."
- Data tombol hanya berisi kunci tetap dari kode (`mn:` bagian, `mr:` perintah),
  bukan teks bebas.

## Uji di server (M1–M5)

1. M1: ketik `/start`. Hasil: `Version : 0.2.0`, lalu tombol 📋 Menu di bawah
   kotak ketik dan pesan "Menu AIOS" dengan 6 tombol bagian.
2. M2: tekan 📦 Stok. Hasil: pesan yang sama berganti menjadi 5 tombol stok dan
   ⬅️ Kembali. Tekan ⬅️ Kembali: kembali ke 6 bagian.
3. M3: tekan 📦 Stok → Stok bahan. Hasil: sama dengan mengetik `stok`.
4. M4: tekan 🏷️ Produk → Baca produk dari foto. Hasil: penjelasan cara kirim
   foto dengan keterangan `baca produk`; tidak ada yang disimpan.
5. M5: tekan tombol 📋 Menu di bawah kotak ketik. Hasil: menu terbuka lagi.
