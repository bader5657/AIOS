# Orkestrator AIOS (rencana R1)

Status: **usulan rancangan**, belum disetujui. Belum ada kode. Dicatat 2026-12-17.

## Apa itu

Orkestrator adalah satu penerima di dalam bot. Setiap kalimat teks, foto,
atau mutasi yang masuk diterima lebih dulu oleh orkestrator. Ia memutuskan
agent mana yang mengerjakannya, lalu menampilkan hasilnya untuk Owner.

Orkestrator tidak melakukan pekerjaan agent sendiri. Ia hanya mengarahkan,
memeriksa, dan menanyakan Owner bila perlu.

## Kenapa di dalam bot

Proyek di Duet tidak bisa saling memanggil secara otomatis. Karena itu
orkestrator harus berjalan di server, di dalam bot, bukan di Duet.

## Agent yang diarahkan

| Agent | Mengerjakan | Status |
|---|---|---|
| Admin usaha | Surat jalan, nota, PO, pesanan, stok, pembelian, penjualan | sudah ada (perintah, Q1 dan Q2 foto) |
| Keuangan | Transfer masuk dan keluar, mutasi bank, dompet, laporan keuangan | sudah ada sebagian (K1 dan K2, impor PDF, kata kunci transfer) |
| Otak | Memahami kalimat teks biasa yang tidak dikenali perintah | sudah ada (O1) |
| Penasihat | Saran usaha, hanya membahas usaha | belum ada |
| Pengarah | Menyusun arahan dan mengatur urutan kerja staf | rancangan (PR #423, belum digabung) |
| Ingatan | Menyimpan pilihan Owner dan contohnya | sebagian (memori kata, M2) |

## Cara memutuskan (aturan)

1. **Foto atau mutasi keuangan** -> Keuangan. Dibaca AI lokal di server.
2. **Foto surat jalan, nota, atau PO** -> Admin usaha (Q1 mengenali jenisnya dulu).
3. **Kalimat teks** -> Otak memilih satu perintah. Bila perintah itu termasuk
   Admin usaha atau Keuangan, orkestrator meneruskannya ke agent itu.
4. **Bila tidak yakin** -> orkestrator bertanya dengan paling banyak 4
   pilihan. Tidak menebak.
5. **Ingatan** dipakai sebelum agent mengusulkan. Bila ingatan ada, usulan
   menyebutnya dan Owner tetap menekan Ya.

## Batas keamanan

- Tidak ada agent yang mengubah data tanpa tombol **Ya / Jalankan** dari
  Owner atau Admin.
- Hanya Owner dan Admin yang bisa memakai orkestrator. Karyawan tetap
  memakai perintah biasa.
- Keuangan tidak pernah dikirim ke Claude (Anthropic). Yang boleh dikirim
  ke Claude hanya kalimat teks biasa, tanpa nominal, rekening, atau alamat.
- Setiap keputusan orkestrator dicatat jenisnya dan agent yang dipilih,
  tanpa isi nominal.

## Tahapan

| Kode | Pekerjaan | Hasil yang diharapkan |
|---|---|---|
| R1a | Dokumen ini disetujui Owner | Keputusan tertulis |
| R1b | Penerima tunggal di bot: meneruskan teks ke Otak dan foto ke Q1 | Semua masukan melewati satu pintu |
| R1c | Aturan keputusan (poin "Cara memutuskan") dengan tes | Tes lulus tanpa data asli |
| R1d | Keuangan ditambahkan sebagai agent kedua, setelah Admin usaha diuji di server | Owner bisa memakai dua agent lewat satu pintu |
| R1e | Agent lain (Penasihat, Pengarah, Ingatan) hanya setelah R1d stabil | Ditentukan kemudian |

## Yang belum diputuskan

1. Apakah orkestrator menampilkan satu jawaban gabungan, atau langsung
   jawaban dari agent yang dipilih?
2. Apakah Pengarah (PR #423) dibuka lagi sebagai bagian dari R1e?
3. Apakah Keuangan boleh menjadi agent kedua sebelum Admin usaha selesai
   diuji di server?
