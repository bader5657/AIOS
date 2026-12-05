# Rencana pengembangan: pencatatan pelanggan oleh karyawan dan foto KTP

Status: **ditunda (backlog)** — dicatat 2026-12-05 atas permintaan Owner;
diperbarui 2026-12-05 setelah keputusan Owner tentang KTP.
Dikerjakan setelah pekerjaan yang sedang berjalan selesai. Dokumen ini adalah
catatan arah, bukan persetujuan implementasi.

## Keputusan saat ini

Untuk sementara hanya Owner yang mencatat pelanggan, lewat chat pribadi
dengan bot: `catat pelanggan` → isi form → tombol **Simpan** / **Batal**.
Alur dibuat sesederhana mungkin agar proses tidak lama.

Keputusan Owner (2026-12-05): pencatatan cukup **manual lewat form**; foto
KTP **tidak** dipakai. Gagasan jangka panjang: e-KTP ditempel ke pembaca
(seperti kartu e-toll) lalu data muncul otomatis. Membaca chip e-KTP
memerlukan pembaca bersertifikat dan kerja sama Dukcapil, jadi belum
praktis sekarang. Bagian "foto KTP" di bawah disimpan sebagai arsip
pemikiran dan **tidak** direncanakan.

## Arah pengembangan

Karyawan boleh mengirim data pelanggan dengan **salah satu** cara:

1. **Mengisi form teks** (Nama, Alamat, Kota, No. Telp, Ket), atau
2. **Mengirim foto KTP saja** — bot membaca foto dan mengisi form otomatis.

Data dari karyawan **tidak langsung tersimpan**. Bot meneruskan ringkasan ke
Admin, Admin memeriksa kebenarannya, lalu menekan **Simpan** atau **Batal**.

```
Karyawan                  Bot AIOS                      Admin
Form teks / foto KTP ──►  baca dan rapikan data  ──►   ringkasan + Simpan/Batal
                          simpan ke database     ◄──   setelah dicek benar
```

## Yang perlu dibangun

| Bagian | Keterangan |
|---|---|
| Peran pengguna | Karyawan (boleh mengirim, tidak boleh menyimpan) dan Admin (memeriksa dan menyimpan). Sekarang hanya ada satu Owner (`business_owner` singleton). |
| Alur persetujuan | Draft milik karyawan diteruskan ke Admin dengan tombol; konfirmasi tidak lagi harus dari orang dan chat yang sama dengan pengirim draft. Audit mencatat pengirim dan penyetuju. |
| Pembaca foto KTP | Mengubah foto menjadi Nama, Alamat, Kota. Bagian Brain/LLM di repositori masih berstatus belum diverifikasi. |

Saran urutan: **Fase 1** peran dan alur persetujuan dengan form teks.
~~Fase 2 pembacaan foto KTP~~ — dibatalkan (lihat keputusan di atas);
diganti gagasan jangka panjang pembaca e-KTP.

## Keputusan yang masih terbuka

Diputuskan Owner 2026-12-05 (lihat `sistem_peran.md`): Admin dan Karyawan
didaftarkan Owner lewat `daftar` + tombol Izinkan; data dari Karyawan
**langsung tersimpan** dan Owner diberi tahu, jadi alur "Admin memeriksa
lalu Simpan" di atas tidak dipakai. Poin 1 dan 2 di bawah sudah terjawab.

1. ~~Siapa saja Admin (hanya Owner atau beberapa orang).~~
2. ~~Jumlah karyawan dan cara mendaftarkan akun Telegram mereka.~~
3. Data KTP yang disimpan: cukup Nama/Alamat/Kota, atau juga NIK dan/atau foto KTP.
4. Pembaca KTP: layanan AI luar (OpenAI/Gemini) atau model di server sendiri (mis. Ollama).
5. Jalur kirim: chat pribadi ke bot atau grup Telegram khusus.

## Catatan perlindungan data

Foto KTP dan NIK adalah data pribadi yang dilindungi UU No. 27/2022 tentang
Pelindungan Data Pribadi. Sebelum Fase 2 perlu ditetapkan: data apa yang
disimpan dan berapa lama, siapa yang boleh melihat, apakah foto boleh dikirim
ke penyedia AI di luar server, dan bagaimana menghapus data bila diminta.
