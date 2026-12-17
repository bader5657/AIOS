# Specialist Router di AIOS Brain (rencana R1)

Status: **usulan**, belum disetujui. Belum ada kode. Dicatat 2026-12-17; diubah 2026-12-17.

Konsep ini sudah ada di `docs/AIOS_ARCHITECTURE_v1.md` sebagai **Specialist Router**, bagian dari
**AIOS Brain** (bersama Chief of Staff, Advisor, Decision Engine). Perilaku Brain di
`docs/architecture/AIOS_LAYER_ARCHITECTURE.md` masih UNRESOLVED. Dokumen ini mengusulkan cara mengisinya,
bukan konsep baru.

## Apa itu

Specialist Router adalah satu penerima di dalam bot. Setiap kalimat teks, foto,
atau mutasi yang masuk diterima lebih dulu oleh Specialist Router. Ia memutuskan
agent mana yang mengerjakannya, lalu menampilkan hasilnya untuk Owner.

Specialist Router tidak melakukan pekerjaan agent sendiri. Ia hanya mengarahkan,
memeriksa, dan menanyakan Owner bila perlu.

## Kenapa di dalam bot

Proyek di Duet tidak bisa saling memanggil secara otomatis. Karena itu
Specialist Router harus berjalan di server, di dalam bot, bukan di Duet.
Proyek "AIOS – Otak" di Duet tidak dipakai sebagai router; itu tetap tempat rancangan dan prompt.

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
   Admin usaha atau Keuangan, Specialist Router meneruskannya ke agent itu.
4. **Bila tidak yakin** -> Specialist Router bertanya dengan paling banyak 4
   pilihan. Tidak menebak.
5. **Ingatan** (M2 dan M3) dipakai sebelum agent mengusulkan. Bila ingatan ada, usulan
   menyebutnya dan Owner tetap menekan Ya.

## Batas keamanan

- Tidak ada agent yang mengubah data tanpa tombol **Ya / Jalankan** dari
  Owner atau Admin.
- Hanya Owner dan Admin yang bisa memakai Specialist Router. Karyawan tetap
  memakai perintah biasa.
- Keuangan tidak pernah dikirim ke Claude (Anthropic). Yang boleh dikirim
  ke Claude hanya kalimat teks biasa, tanpa nominal, rekening, atau alamat.
- Setiap keputusan Specialist Router dicatat jenisnya dan agent yang dipilih,
  tanpa isi nominal.

## Tahapan

| Kode | Pekerjaan | Hasil yang diharapkan |
|---|---|---|
| R1a | Dokumen ini disetujui Owner, termasuk pengisian Specialist Router yang sudah ada | Keputusan tertulis |
| R1b | Specialist Router di bot: meneruskan teks ke Otak dan foto ke Q1 | Semua masukan melewati satu pintu |
| R1c | Aturan keputusan (poin "Cara memutuskan") dengan tes | Tes lulus tanpa data asli |
| R1d | Keuangan ditambahkan sebagai agent kedua, setelah Admin usaha diuji di server | Owner bisa memakai dua agent lewat satu pintu |
| R1e | Agent lain (Penasihat, Pengarah, Ingatan) hanya setelah R1d stabil | Ditentukan kemudian |

## Yang belum diputuskan

0. Perilaku Brain sudah diputuskan untuk R1b (lihat "Keputusan Owner 2026-12-17"), kecuali Chief of Staff (nomor 6).

1. Apakah Specialist Router menampilkan satu jawaban gabungan, atau langsung
   jawaban dari agent yang dipilih?
2. Apakah Pengarah (PR #423) dibuka lagi sebagai bagian dari R1e?
3. Apakah Keuangan boleh menjadi agent kedua sebelum Admin usaha selesai
   diuji di server?

## Keputusan Owner (2026-12-17) untuk R1b

1. **Jawaban gabungan.** Bila pertanyaan menyentuh dua bagian (misalnya stok dan keuangan), satu jawaban gabungan yang ditampilkan.
2. **Hanya Owner** yang boleh mengubah data lewat Specialist Router. Admin tidak. Bisa dibahas lagi nanti.
3. **Setuju: paling banyak 4 pilihan** bila Router tidak yakin.
4. **Teks: Claude dulu**, lalu AI lokal sebagai cadangan (sama seperti Otak sekarang).
5. **Saran usaha dulu.** Pertanyaan umum bisa ditambahkan nanti.
6. **Chief of Staff: belum diputuskan.** Owner belum memahami fungsinya; akan dijelaskan lebih dulu sebelum diputuskan.
7. **Jawaban hanya ke Owner** untuk sekarang. Bisa dibahas lagi setelah sistem dinilai sudah baik.
8. **Catatan keputusan:** jenis dan agent yang dipilih, tanpa nominal. Disetujui.
9. **Ingatan (M2 dan M3) dibaca dulu** sebelum Router mengusulkan tindakan. Disetujui.
