# Arahan Owner (Ingatan M4)

Status: dipasang 2026-12-20 (AR1, PR #508; M4, disetujui Owner 2026-12-20: "Setuju m2-m4. Lalu semua
kerjakan bertahap"). Bagian dari Ingatan (`ingatan.md`), lapis M4.

## Apa ini

Aturan dan keputusan Owner yang berlaku untuk semua agent. Sebelumnya hanya
tertulis di dokumen; sekarang **tabel di bawah ini dibaca langsung oleh
agent** setiap kali AI diminta menjawab, sehingga Owner tidak perlu mengulang
aturan yang sama.

- Satu sumber: tabel di dokumen ini. Program membacanya dari berkas ini
  (`core/app/owner_directives.py`); tidak ada salinan di tempat lain.
- Hanya Owner yang menentukan isinya. Perubahan lewat PR seperti biasa, lalu
  pemasangan kode di server. Tidak ada migrasi database.
- Arahan memberi batas cara menjawab. Arahan tidak mengubah data dan tidak
  memberi hak baru: hak akses tetap diatur kode (Owner, Admin, Karyawan).
- Tidak ada nominal, rekening, alamat, nomor telepon, kata sandi, atau kunci
  di tabel ini.
- Owner bisa melihat daftarnya di web: **🧭 Arahan Owner** (hanya Owner).

## Daftar arahan

Kolom "Untuk": `semua` = semua agent yang memakai AI; `penasihat` = jawaban
saran usaha; `cara` = jawaban "bagaimana cara ...".

| Kode | Arahan | Untuk |
|---|---|---|
| A1 | Beri peringatan, bukan penolakan: bila tulisan tidak jelas atau ada salah ketik, sebutkan yang meragukan dan biarkan Owner yang memutuskan. | semua |
| A2 | Jangan mengarang angka, nama, atau data. Bila tidak tahu atau data tidak cukup, katakan terus terang. | semua |
| A3 | Jangan menulis nomor rekening, nomor telepon, alamat pelanggan, kata sandi, atau kunci API. | semua |
| A4 | Pakai bahasa Indonesia sederhana dan singkat; pemilik bukan orang teknis. | semua |
| A5 | AI hanya memberi petunjuk; Owner yang memutuskan dan menekan Simpan atau Jalankan. Jangan menyebut sesuatu sudah tersimpan bila belum. | semua |
| A6 | Web AIOS adalah tempat kerja utama (menu dan 💬 Ketik perintah); Telegram hanya menerima laporan. | cara |
| A7 | Angka uang usaha hanya dibaca AI di server ini. | penasihat |
| A8 | Sebut risiko dengan jujur, lalu satu langkah yang bisa dikerjakan hari ini. | penasihat |

## Gaya bahasa usaha (CR5)

Di halaman yang sama ada bagian **🗣️ Gaya bahasa usaha** yang diisi Owner
langsung di web (bukan lewat PR): sapaan, slogan, ciri tulisan, tagar tetap,
kata yang tidak dipakai. Hanya dibaca penulis konten (📣 Konten, 🎨 Kampanye).
Rincian: `creative_agent.md`, "CR5".

## Siapa yang membaca

| Agent | Arahan yang dibaca |
|---|---|
| Penasihat usaha (R1e-2), dengan atau tanpa angka catatan | `semua` + `penasihat` |
| Jawaban "bagaimana cara ..." (Specialist Router) | `semua` + `cara` |
| Agent lain yang memakai AI (nanti, mis. Chief of Staff) | `semua` + bagiannya sendiri |

Pembaca foto dan pengenal jenis foto belum membaca arahan ini: aturannya
sudah ketat di instruksinya masing-masing, dan perubahan di sana perlu diuji
ulang dengan foto. Bisa ditambahkan nanti bila Owner minta.

## Bila berkas tidak terbaca

Agent tetap bekerja seperti sebelumnya (tanpa arahan tambahan), dan
log server mencatat `Owner directives unavailable`. Batas yang dijaga kode
(uang hanya ke AI lokal, rekening dan telepon disembunyikan, hak akses) tetap
berlaku karena tidak bergantung pada berkas ini.

## Uji coba (setelah dipasang)

1. Web, masuk sebagai Owner: menu **🧭 Arahan Owner** menampilkan A1 sampai A8.
2. 💬 Ketik `bagaimana cara catat barang masuk?`: langkahnya menyebut web,
   bukan Telegram.
3. Masuk sebagai Admin: menu 🧭 Arahan Owner tidak ada.
