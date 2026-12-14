# Pengenal jenis foto (rencana Q1)

Status: **disetujui Owner dengan tiga keputusan** (2026-12-15). Q1a selesai
(kode), menunggu dipasang di server. Lihat "Q1a: yang sudah dibuat" di bawah.

## Masalahnya

Sekarang bot memilih cara membaca foto dari **keterangan (caption)**:

| Keterangan | Dibaca sebagai |
|---|---|
| `barang masuk` | Surat jalan |
| `baca nota`, `pesanan` | Nota penjualan (pesanan) |
| `jual langsung` | Nota tunai |
| `catat po` | Form PO |
| tanpa keterangan | Hanya diarsipkan, tidak dibaca |

Bot tidak melihat isi foto untuk menentukan jenisnya. Akibatnya, foto yang
keterangannya salah dibaca dengan cara yang salah. Contoh: kertas yang
bertulisan **SURAT JALAN** dikirim dengan keterangan `baca nota`, sehingga
dibaca sebagai nota pesanan.

## Yang diusulkan

Owner ingin cukup mengirim foto, tanpa menjelaskan panjang. Alurnya:

1. Foto dikirim. Keterangan boleh kosong, atau tetap seperti sekarang.
2. Pengenal jenis membaca judul dan bentuk kertas, lalu memilih salah satu:
   surat jalan, nota penjualan, PO, bukti transfer, mutasi bank, atau
   tidak jelas.
3. Bot menampilkan tebakannya dengan tombol, misalnya:
   "Ini surat jalan. Baca sebagai barang masuk?" dengan tombol **Ya** dan **Ubah**.
4. Setelah **Ya**, foto masuk ke pembaca yang sudah ada. Hasil bacaannya tetap
   lewat pratinjau dengan tombol Simpan dan Batal. Tidak ada yang tersimpan
   hanya karena tebakan.
5. Bila tebakan tidak yakin, atau bot tidak paham maksud Owner, bot bertanya
   dan memberi usulan pilihan (misalnya: update stok, catat barang masuk,
   atau lainnya). Bot tidak menebak sendiri.
6. Bila keterangan (caption) bertentangan dengan tebakan, bot bertanya dulu.

Pengenal hanya memilih jalur. Ia tidak menyimpan apa pun dan tidak mengubah
stok, keuangan, atau pesanan.

## Aturan yang tidak boleh dilanggar

- **Bukti transfer dan mutasi bank hanya dibaca AI lokal di server**
  (Ollama). Tidak boleh dikirim ke Claude (Anthropic). Aturan ini berasal dari
  keputusan Owner: data keuangan tetap di server sendiri.
- Surat jalan, nota, dan PO boleh memakai jalur yang sekarang (AI Router,
  dengan cadangan AI lokal).
- Keterangan (caption) yang sudah dikenal tetap berfungsi. Tidak ada perintah
  yang dihapus.
- Foto yang tidak jelas tetap ditolak dengan pesan biasa. Tidak ada yang
  disimpan.
- Hasil tebakan dan pilihan Owner boleh dicatat (jenis dan hasilnya saja, tanpa
  nama pelanggan, nominal, atau nomor rekening) untuk memperbaiki pengenal.

## Peran Otak

Otak (`otak_admin.md`) hanya mengubah kalimat teks menjadi perintah. Otak
**tidak** membaca foto. Pengenal jenis foto dibuat sebagai langkah sendiri di
depan pembaca foto. Setelah jenisnya diketahui, Otak bisa dipakai untuk
menentukan tujuan, tetapi itu tahap berikutnya dan tidak termasuk Q1.

## Tahapan

| Kode | Pekerjaan | Hasil yang diharapkan |
|---|---|---|
| Q1a | Pengenal jenis foto dengan tombol Ya / Ubah, memakai AI yang sudah ada; belum tersambung ke pembaca | Uji dengan beberapa contoh surat jalan, nota, PO, dan bukti transfer (contoh uji disimpan di luar repo) |
| Q1b | Tebakan tersambung ke pembaca foto yang ada; tanpa keterangan, foto tidak lagi hanya diarsipkan | Foto tanpa keterangan dibaca setelah Ya |
| Q1c | Jalur keuangan: bukti transfer dan mutasi hanya AI lokal, dengan tes yang memastikan tidak ada panggilan ke Claude | Tes otomatis lulus; tidak ada data keuangan keluar server |
| Q1d | Pemasangan di server oleh Owner, dengan langkah uji di Telegram | Owner mengirim empat jenis foto dan semua jalurnya benar |

## Q1a: yang sudah dibuat

Aturan keras dari Owner (brief Q1a): **semua** foto dibaca pengenal hanya
dengan AI lokal di server (Ollama), bukan hanya bukti transfer. Alasannya:
jenis foto belum diketahui sebelum dibaca, jadi bisa saja bukti transfer.
Pengenal tidak pernah memakai Claude atau AI Router, walaupun kuncinya ada di
`runtime.env` (ada tes otomatis untuk ini).

- Hanya foto **tanpa keterangan**, dikirim Owner atau Admin di chat pribadi.
  Foto yang diteruskan (forward) dan foto dengan keterangan tidak ditebak.
  Karyawan tetap seperti sekarang.
- Foto tetap **diarsipkan seperti biasa**. Tebakan datang sesudahnya:
  "🔎 Saya kenali dulu jenis fotonya (AI lokal di server, bisa sampai
  10 menit)."
- Yakin: "🔎 Ini surat jalan. Benar? Dari tebakan ini tidak ada yang
  disimpan." dengan tombol **✅ Ya** dan **✏️ Ubah**. **Ubah** menampilkan
  daftar enam jenis.
- Tidak yakin (AI bilang ragu, jawabannya tidak jelas, atau judul yang
  tercetak menunjuk jenis lain): bot langsung bertanya "Saya belum yakin ini
  foto apa. Pilih jenisnya:" dengan daftar enam jenis. Bot tidak menebak.
- Setelah **Ya** atau memilih jenis, bot memberi rekomendasi (Q2, di bawah).
  Bukti transfer dan mutasi: pembacanya belum ada, tidak ada yang dicatat.
- Tombol berlaku 10 menit, sekali pakai, hanya untuk orang yang mengirim
  foto. Peran diperiksa lagi saat tombol ditekan.
- AI hanya diminta judul kertas dan jenisnya, tidak menyalin angka, nama atau
  nomor rekening. Tebakan tidak dicatat di mana pun; journal hanya
  `Photo kind: answered in N s` atau `Photo kind: local AI failed (...)`.
- Satu foto dikenali satu per satu, antre bersama baca foto AI lokal (satu
  pekerjaan CPU sekaligus).

### Q2: rekomendasi setelah jenis diketahui

Setelah **Ya** atau memilih jenis dari daftar, bot memberi rekomendasi,
seperti "Maksud Anda" di Otak (`otak_admin.md`):

- **Maksud jelas** (satu perintah cocok): surat jalan → `barang masuk`,
  PO → `catat po`.
  ```
  🧠 Maksud Anda:
  barang masuk : baca foto ini sebagai surat jalan (barang masuk)
  Hasil bacaan tetap lewat pratinjau dengan tombol Simpan / Batal.
  [✅ Jalankan] [❌ Batal]
  ```
- **Maksud tidak jelas** (lebih dari satu perintah bisa dimaksud): bot
  bertanya dengan **paling banyak 4 tombol**, termasuk Batal. Nota →
  Pesanan (baca nota) / Nota tunai (jual langsung) / Batal. Tidak jelas →
  Surat jalan / Nota pesanan / PO / Batal. Bot tidak menebak.
- **Bukti transfer dan mutasi**: tidak ada tombol Jalankan, karena
  pembacanya belum ada. Foto tidak dikirim ke AI luar dari sini.
- **Jalankan** sama persis dengan membalas (reply) foto itu dengan
  perintahnya. Pembaca yang sudah ada yang bekerja, dengan aturan dan
  pratinjau Simpan / Batal miliknya. Perintah yang sudah ada tidak berubah.
  Catatan: pembaca surat jalan, nota, dan PO boleh memakai Claude (aturan
  lama). Jadi foto baru keluar server setelah Owner menekan Ya **dan**
  Jalankan untuk jenis itu.
- **Batal**: tidak ada yang dicatat. Tombol berlaku 10 menit, sekali pakai,
  hanya untuk pengirim foto.

Pengaturan di `runtime.env`:

- `AIOS_PHOTO_KIND_ENABLED=1` (perlu barang masuk aktif, untuk peran)
- opsional `AIOS_PHOTO_KIND_MODEL` (bawaan sama dengan baca foto,
  `qwen2.5vl:7b`) dan `AIOS_PHOTO_KIND_OLLAMA_URL` (bawaan sama dengan baca
  foto, `http://127.0.0.1:11434`; alamat yang bukan lokal/privat ditolak)

Journal saat start: `Photo kind: enabled (local AI only)`. Telegram `status`:
`Jenis foto  : aktif (AI lokal saja)`. Mematikan: hapus baris
`AIOS_PHOTO_KIND_ENABLED=1`, lalu restart `aios`.

Belum diuji di server: kecepatan dan ketepatan model lokal untuk menebak
jenis (di CPU server, satu foto dengan `qwen2.5vl:7b` bisa beberapa menit),
dan tombol Jalankan sampai pratinjau pembaca di Telegram sungguhan.

## Keputusan Owner (2026-12-15)

1. **Ya.** Tebakan selalu ditampilkan dulu dengan tombol **Ya / Ubah**.
2. **Ya, harus di server.** Bukti transfer dan mutasi bank hanya dibaca AI
   lokal di server, tidak pernah ke Claude.
3. **Bot bertanya dulu bila tidak paham maksud Owner.** Bot tidak menebak
   sendiri. Ia menanyakan maksudnya, lalu memberi usulan pilihan yang bisa
   dipilih Owner. Contoh: "Maksud Anda: update stok, catat barang masuk, atau
   lainnya?" Pilihan Owner menjadi tindakan berikutnya.

Dengan keputusan 3, bot tidak mencatat hasil tebakan untuk memperbaiki diri
sendiri. Pilihan Owner yang diambil tetap dicatat seperti catatan biasa.
Pencatatan hasil tebakan untuk perbaikan belum disetujui dan tidak dikerjakan.

## Catatan

- Contoh uji tidak disimpan di repo, karena berisi nama pelanggan dan nominal.
- Dokumen ini dibuat sebelum kode. Pengerjaan Q1a mulai setelah Owner menjawab
  tiga pertanyaan di atas.
