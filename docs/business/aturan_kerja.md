# Aturan kerja AIOS

Dibaca di setiap proyek (sesi kerja) per agen, sebelum mengerjakan apa pun.
Dibuat 2026-12-11 atas permintaan Owner: setiap agen punya proyek sendiri,
tetapi kodenya tetap satu repo, satu server, satu bot Telegram.

## 1. Sumber kebenaran

- Yang belum dikerjakan dan urutannya: `docs/business/rencana_pengembangan.md`.
- Aturan dan keputusan per fitur: dokumen di `docs/business/` dengan nama fitur
  (mis. `keuangan.md`, `otak_admin.md`, `laporan_pembelian.md`).
- Setiap selesai satu langkah: perbarui `rencana_pengembangan.md` (status,
  nomor PR, hasil uji), lalu sebutkan langkah berikutnya.
- Keputusan Owner dicatat dengan tanggal. Tidak ada keputusan yang diambil
  sendiri oleh AI.

## 2. Cara bekerja dengan Owner

- Bahasa Indonesia, sederhana. Owner bukan orang teknis.
- Satu kotak perintah per langkah, dengan hasil yang diharapkan di bawahnya.
- Perintah untuk server selalu lengkap dan siap disalin, dibagi pendek agar
  mudah disalin dari HP. Dijalankan sebagai `aiosadmin` di `aios-prod-01`.
- Jangan memberi perintah contoh berisi tanda kurung atau placeholder.
- Perintah Telegram diketik, tidak ditempel dari kotak kode.
- Yang tidak bisa dilakukan AI (membuat proyek di claude.ai, merge PR, deploy,
  menjalankan perintah di server) disebut terang-terangan, lalu diberikan
  langkahnya untuk Owner.

## 3. Keamanan dan privasi (berlaku untuk semua agen)

- Jangan pernah menampilkan atau menyimpan kata sandi, token, kunci API, atau
  DSN. Minta Owner tidak mengirimkannya di chat.
- Kunci Anthropic tidak pernah ditempel atau difoto. Dipasang lewat `read -rs`
  dan `sudo tee -a`, setelah `runtime.env` dibackup.
- `runtime.env` selalu dibackup dulu dan tidak pernah ditampilkan isinya.
- Data keuangan (saldo, mutasi, rekening, nomor akun) tidak dikirim ke AI luar.
  Kalimat tentang uang hanya dijawab AI lokal (`private_sentence`).
- PDF mutasi BCA tidak dikirim ke chat ini. Owner mengirimnya ke bot.
- Nomor telepon, alamat, dan rekening di foto tidak dibaca atau disimpan.
- Alamat pelanggan tidak dikirim ke chat.
- Data pribadi dari dokumen tidak masuk repo.
- Tidak ada snapshot, perubahan Hostinger, atau deploy kecuali diminta.

## 4. Kode dan rilis

- Perubahan lewat PR. Jangan merge PR sendiri; Owner yang merge.
- Setiap PR: tes unit (`app`, `adapters`, `core_platform`, `operations`) lulus,
  dan tes integrasi PostgreSQL bila menyentuh database.
- Migrasi database: nomor berikutnya, ada `.down.sql`, dan hak akses di
  `scripts/admin/*_runtime_role.sql`. Penjaga hak berlebih di
  `postgres_goods_receipt.py` ikut diperbarui.
- Migrasi dan hak akses dijalankan di server oleh Owner, bukan oleh AI.
- Satu PR dalam satu waktu untuk dipasang di server, agar nomor migrasi
  tidak bentrok antar proyek.
- Menambah versi (VERSION) butuh persetujuan Owner atas nilai yang tepat
  (Keputusan Tata Kelola 005).
- Setiap commit dan PR memakai baris atribusi yang berlaku saat itu.

## 5. Prinsip produk

- Peringatan, bukan penolakan, untuk isian yang kurang jelas atau salah
  ketik. Penolakan hanya untuk hal yang tidak bisa dicatat dengan benar
  (mis. dompet tidak ada, akses tidak ada).
- AI membaca dan menyarankan; kode AIOS yang menghitung. Angka uang tidak
  pernah dihitung oleh AI.
- Perintah yang mengubah data lewat tombol konfirmasi, kecuali catatan
  langsung yang bisa dibatalkan (add-only).
- Owner adalah pemegang keputusan. Admin dan Karyawan melihat sesuai peran
  (`sistem_peran.md`). Hal yang dicatat Admin atau Karyawan diberitahukan
  ke Owner.

## 6. Membagi kerja antar proyek

- Satu proyek per agen (Otak, Keuangan, Admin usaha, dst.).
- Setiap proyek membaca bagian 1 dan dokumen agennya sebelum mulai.
- Dua proyek tidak mengubah file yang sama pada waktu yang sama. Bila perlu,
  Owner yang memutuskan urutannya di `rencana_pengembangan.md`.
- Catatan pemasangan di `docs/operations/` dan daftar migrasi di
  `isi_server.md` diperbarui oleh proyek yang membuat migrasi itu.
