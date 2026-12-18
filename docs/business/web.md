# Web AIOS (rencana W1)

Owner 2026-12-18: "Sudah sekarang buat lewat web saja", dibuka di browser
biasa (laptop dan HP). Menggantikan rencana Mini App di dalam Telegram
(`mini_app.md`); isi menu dan aturan Tambah/Ubah/Hapus tetap sama.

## W1a: halaman percakapan (tahap ini)

- Alamat: `https://aios.<domain Owner>` (subdomain di Hostinger, mengarah ke
  server `aios-prod-01`). HTTPS diurus Traefik yang sudah ada untuk n8n.
- Masuk tanpa kata sandi baru: ketik `web` di chat pribadi dengan bot. Bot
  mengirim tautan sekali pakai, berlaku 10 menit, tanpa pratinjau. Buka di
  browser, tekan Masuk. Sesi berlaku 12 jam; tombol Keluar mengakhiri.
- Hanya Owner dan Admin. Setiap permintaan memeriksa peran lagi, jadi Admin
  yang dikeluarkan langsung tidak bisa memakai web.
- Isinya sama dengan chat: 📋 Menu, semua tombol Lihat/Tambah/Ubah/Hapus,
  dan semua perintah ketik (form produksi, pesanan, dan lain-lain). Web
  memakai kode, pemeriksaan, dan database yang sama dengan bot, di proses
  yang sama (`core/adapters/web/`). Pemberitahuan ke orang lain (mis. Owner
  diberi tahu perubahan Admin) tetap lewat Telegram.
- Berkas (Excel, nota PDF) muncul sebagai tautan Unduh.
- Foto (surat jalan, nota, bukti transfer, e-Statement) tetap lewat Telegram.
- Keamanan: tidak ada JavaScript dan tidak ada yang dimuat dari situs lain;
  cookie sesi HttpOnly dan Secure; setiap tombol membawa token halaman;
  tautan masuk dan sesi hanya di memori (restart = masuk lagi).
- Web hanya mendengar di alamat jaringan dalam server (`AIOS_WEB_BIND`);
  wadah kecil `deploy/web/docker-compose.yml` meneruskan dari Traefik.

Tahap berikutnya (setelah W1a dicoba): layar tabel dan isian untuk
Stok, Produk, Pesanan, Keuangan, menggantikan form ketik satu per satu.

## Pemasangan di server (Owner)

Dijalankan di `aios-prod-01` sebagai `aiosadmin`, satu langkah sekali.
Nilai `<domain>` dan alamat gateway diberikan di chat saat pemasangan.

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| WB1 | Backup | `BACKUP OK` |
| WB2 | Ambil kode terbaru (tanpa restart) | `KODE OK` |
| WB3 | Cek firewall | `Status: inactive`, atau aturan untuk pintu 8090 ditambahkan |
| WB4 | Tambah 3 baris ke `runtime.env` (backup dulu, `sudo tee -a`): `AIOS_WEB_ENABLED=1`, `AIOS_WEB_URL`, `AIOS_WEB_BIND` | tidak ada error |
| WB5 | Restart `aios`, lihat journal | `Web: enabled on ...` |
| WB6 | Buat `web.env` (alamat web dan tujuan terusan, bukan rahasia) | dua baris |
| WB7 | Jalankan wadah penerus | `Started` |
| WB8 | Cek alamat dari server | `HTTP/2 200` |
| WB9 | Telegram: ketik `web`, buka tautan di Chrome, tekan Masuk, lalu 📋 Menu | menu AIOS di browser |

Kembali ke semula: `docker compose -p aios-web ... down`, hapus tiga baris
`AIOS_WEB_*` dari `runtime.env`, restart `aios`. Bot Telegram tidak
terpengaruh.
