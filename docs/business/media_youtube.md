# AIOS Media: YouTube dan media sosial di luar usaha (rancangan)

Status: **rancangan, belum disetujui untuk dibuat** (dicatat 2026-12-23).

## Asal

Owner 2026-12-23, saat KT4 (Buffer) dibahas:

- "Coba cari yang bisa YouTube panjang"; "Maksud saya saya tidak upload sendiri".
- "Saya memiliki project YouTube yang lain selain bisnis saya. Jadi nanti
  AIOS konten itu kita selesaikan secara utuh dan penuh. Kemarin kan hanya V1
  yang di bisnis."
- "nanti kita bikin lagi project untuk YouTube atau sosial media".
- Jawaban pertanyaan: isi kanal **edukasi** dan **hiburan/cerita**; untuk
  sementara **2 kanal** video panjang; **"dari video panjang kita potong-potong
  lalu kita upload ke sosial media yang lain"**; bahasa **Indonesia**.

Dasar di Blueprint (`docs/AIOS_ARCHITECTURE_v1.md`, Long-Term Direction):
"menghasilkan konten otomatis", "mendukung banyak bisnis"; Advisor juga untuk
"topik di luar bisnis jika diperlukan".

## Usulan bentuk

Bagian baru di AIOS yang sama (satu web, satu server, satu Otak), bukan
aplikasi terpisah, supaya memakai ulang yang sudah ada: Pembuat Konten (KT),
Creative Agent (CR), gaya bahasa (CR5), Buffer (KT4), pembaca video (I6), dan
pengenal suara (I3). Setiap kanal punya profil sendiri (tema, gaya bahasa,
jadwal), terpisah dari data usaha.

Tahap usulan (urutan bisa diubah Owner):

| Kode | Pekerjaan |
|---|---|
| MD1 | Profil kanal (2 kanal): tema, gaya bahasa, jadwal, akun tujuan |
| MD2 | Ide dan naskah video panjang per kanal oleh AI terbaik; Owner menyetujui |
| MD3 | Suara narasi bahasa Indonesia (AI suara) |
| MD4 | Gambar/klip pendukung dan penyusunan video (di server) |
| MD5 | Judul, deskripsi, tagar, thumbnail |
| MD6 | Unggah dan jadwal otomatis ke YouTube (API resmi Google, banyak kanal) |
| MD7 | Potong video panjang jadi klip tegak, kirim ke Buffer (TikTok, Reels, Shorts) |

## Yang perlu diputuskan saat dirancang

- Cara membuat video: AI penuh (suara + gambar), rekaman Owner, atau campuran
  (Owner 2026-12-23: "rencananya sih project di AIOS, cuma dengan proses yang
  V1 saja ... nanti kita bikin lagi project").
- Layanan suara dan gambar AI (biaya per video).
- Sambungan YouTube: API resmi Google (gratis, perlu proyek Google Cloud;
  menurut sebagian dokumen Google, unggahan dari aplikasi yang belum diperiksa
  bisa terkunci privat sampai lolos pemeriksaan) atau layanan berbayar.
- Server: menyusun video butuh tenaga dan ruang disk lebih besar.
