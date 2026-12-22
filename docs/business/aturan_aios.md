# 📜 Aturan AIOS: Decision Engine (O10)

Bagian Blueprint: AIOS Brain, **Decision Engine**. Peta AIOS: **O10**. Disetujui Owner 2026-12-22
("Setuju O10, lanjut").

Satu buku aturan tentang apa yang boleh dilakukan AIOS **atas usulan AI** (Specialist Router dan Otak).
Perintah yang diketik Owner sendiri bukan usulan AI: tetap langsung dijalankan seperti biasa, dengan
pemeriksaan hak di tiap bagian.

| Tingkat | Isi | Contoh |
|---|---|---|
| 🟢 Boleh sendiri | Hanya melihat, tidak mengubah data | stok, piutang, laporan, rekap pagi, saran, jawaban Advisor |
| 🟡 Tanya dulu ke Owner | Mengubah data: "Maksud Anda" dengan ✅ Jalankan / ❌ Batal (10 menit, sekali pakai) | catat pesanan, catat uang, ubah tanggal, batal pesanan |
| 🔴 Dilarang | Tidak pernah atas usulan AI | menghapus data usaha (hapus, buang, lupa, kosongkan, reset); perintah yang tidak dikenal AIOS; perubahan data yang diminta selain Owner; angka uang, rekening, dan 📚 Pengetahuan ke AI luar (hanya AI lokal) |

## Cara kerja

- Modul `core/app/decision_engine.py`. Specialist Router dan Otak wajib bertanya ke modul ini sebelum
  menjalankan atau menawarkan perintah; tes unit mengunci tiap tingkat.
- Admin yang meminta perubahan lewat kalimat melihat perintahnya tanpa tombol Jalankan (di Router seperti
  sebelumnya; di Otak kini sama). Admin tetap bisa mengetik sendiri perintahnya bila berhak.
- Halaman web **📜 Aturan AIOS** (khusus Owner, menu Akun): tabel aturan dan hitungan hari ini (berapa kali
  bertindak sendiri, bertanya, dan menolak sejak AIOS terakhir dinyalakan). Hanya dibaca.
- Tanpa migrasi dan tanpa setelan baru.

## Status

| Kode | Isi | Status |
|---|---|---|
| O10-a | Buku aturan tiga tingkat, dipakai Router dan Otak, halaman web 📜 Aturan AIOS | terpasang 2026-12-22 (PR #571; KODE OK, active) |
| O10-b | Simbol menu diganti ⚖️ → 📜 agar tidak sama dengan ⚖️ Neraca (pilihan Owner) | terpasang 2026-12-22 (PR #572) |

**O10 selesai** 2026-12-22: uji Owner D2 lulus ("Ya sesuai"). Peta AIOS mencapai 90%.

## Pasang (Owner, di `aios-prod-01` sebagai `aiosadmin`)

D1 (ambil kode dan jalankan ulang):

```bash
cd /opt/aios-src && git fetch origin main && git merge --ff-only origin/main && [ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] && echo "KODE OK" && sudo systemctl restart aios && sleep 15 && systemctl is-active aios
```

Hasil: `KODE OK` dan `active`.

D2 (uji di web): buka menu **📜 Aturan AIOS**: tampil tiga tingkat. Lalu di 💬 Ketik tulis
`stok bahan sekarang berapa` (langsung dijawab) dan `tanggal pesanan P-1 harusnya 3 Desember` (muncul
Jalankan / Batal; tekan Batal). Buka lagi 📜 Aturan AIOS: hitungan Boleh sendiri dan Tanya dulu bertambah.
