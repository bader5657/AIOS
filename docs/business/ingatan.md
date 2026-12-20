# Ingatan (AIOS Memory)

Status: disetujui Owner 2026-12-20 ("Setuju m2-m4. Lalu semua kerjakan bertahap"): tiga lapis M2, M3, M4; dikerjakan bertahap (M3c setelah R1e-2 dan R1e-3, lalu M4). Menjawab celah di dokumen: "M3"
disebut di keputusan Router (`orkestrator.md`, nomor 9) tetapi belum
dijelaskan. Dokumen ini menjelaskan arah, tujuan, bentuk, dan cara kerja
Ingatan, dan hubungannya dengan semua agent lain.

## Dasarnya di repo

- `AIOS_ARCHITECTURE_v1.md`: AIOS Brain terdiri dari Chief of Staff, Advisor,
  Decision Engine, Specialist Router, **AIOS Memory**, Knowledge, dan Planner.
  Brain boleh memakai Request Context, Manifest, Registry, **Memory**, dan
  Knowledge. Prinsipnya: satu antarmuka, banyak kemampuan; pengguna tidak
  memilih agent.
- `AIOS_CANONICAL_MODEL.md`: AIOS Memory sudah resmi bernama, tetapi bentuk,
  cara kerja, dan penyimpanannya belum ditentukan (UNRESOLVED).
- Universal Ingestion: setiap file asli disimpan, diberi manifest, dan
  dicatat di registry. Itu bahan mentah yang bisa ditunjuk Ingatan.
- M2 (`memori_pilihan.md`, sudah aktif): ejaan dan nama yang dipilih Owner,
  hanya setelah Owner menekan Ya, tanpa nominal, rekening, alamat, atau
  nomor telepon, hanya di server.
- R1b (`orkestrator.md`, sudah aktif): Router membaca Ingatan dulu sebelum
  mengusulkan.

## Tujuan

Owner tidak perlu mengulang hal yang sama. Setiap agent (Admin usaha,
Keuangan, Router, Penasihat, Pengarah, dan nanti Chief of Staff) memakai
**satu ingatan bersama**, sehingga apa yang diketahui satu agent juga
diketahui agent lain. Ingatan tidak mengubah data dan tidak memutuskan apa
pun: Ingatan memberi petunjuk, Owner tetap yang memutuskan.

## Bentuknya: tiga lapis, satu tempat

| Lapis | Isi | Dari mana | Disimpan? | Status |
|---|---|---|---|---|
| M2 Ingatan pilihan | Ejaan dan nama yang dipilih Owner ("Batlle EF" = "Battle EF"; nama pengirim transfer = pelanggan X) | Owner menekan Ya | Ya, tabel `choice_memories` (migrasi 0031) | aktif |
| M3 Ingatan kebiasaan | Pilihan yang sering diulang: supplier biasa per bahan, cara bayar biasa per pelanggan. Bisa ditambah: harga biasa per bahan, produk biasa per pelanggan, kategori biasa untuk keterangan mutasi bank | Dihitung dari catatan yang sudah disimpan (paling sedikit 2 kali, yang batal tidak dihitung) | Tidak; dihitung setiap kali dibutuhkan, jadi selalu sesuai data terbaru | aktif (M3a, M3b, M3c) |
| M4 Ingatan arahan Owner | Aturan dan keputusan Owner yang berlaku untuk semua agent (mis. "peringatan, bukan penolakan", "keuangan hanya AI lokal", "Admin tidak melihat HPP") | Keputusan Owner yang tercatat di dokumen repo | Tabel di `arahan_owner.md`, dibaca agent setiap kali AI menjawab | aktif |

Batas yang sama untuk semua lapis: tidak ada nominal, nomor rekening,
alamat, atau nomor telepon di dalam ingatan; semua tetap di server; ke
Claude hanya boleh kata dan arti, tanpa angka uang.

## Cara kerja dengan agent lain

```text
           Owner / Admin (web)
                  │
           Specialist Router ──── membaca Ingatan dulu (M2, M3)
          ┌───────┼──────────┬──────────┬───────────┐
     Admin usaha  Keuangan   Penasihat  Pengarah   (nanti: Chief of Staff)
          │          │          │          │
          └──────────┴────┬─────┴──────────┘
                       Ingatan
            M2 pilihan · M3 kebiasaan · M4 arahan
                          │
         catatan usaha di database + file asli (Ingestion)
```

| Agent | Memakai Ingatan untuk | Memberi ke Ingatan |
|---|---|---|
| Specialist Router | "Saya ingat …" dan "biasanya …" di usulan sebelum Jalankan | — |
| Admin usaha | Ejaan bahan dan supplier saat baca foto (M2); supplier biasa saat stok menipis (M3) | Pilihan Owner setelah membetulkan hasil baca (M2, dengan Ya) |
| Keuangan | Nama pengirim dan penerima transfer (M2); kategori biasa untuk mutasi (M3, usulan) | Nama yang dipilih Owner (M2, dengan Ya); catatan uang yang menjadi bahan M3 |
| Penasihat usaha (R1e-2) | Kebiasaan pelanggan dan supplier sebagai bahan jawaban ("pelanggan ini biasanya bayar transfer") | — |
| Pengarah, urutan kerja (R1e-3) | "Beli bahan X, biasanya dari Supplier Y"; "tagih pelanggan Z, biasanya transfer" | — |
| Chief of Staff (nanti) | Arahan Owner (M4) untuk menjaga rencana dan prioritas | — |

Aturannya:

1. **Satu ingatan bersama.** Tidak ada ingatan terpisah per agent.
2. **Hanya Owner yang menulis** ingatan pilihan (M2), dengan Ya. Kebiasaan
   (M3) tidak ditulis siapa pun; dihitung dari catatan.
3. **Petunjuk, bukan keputusan.** Agent menyebut "Saya ingat …" atau
   "biasanya …", lalu Owner tetap memilih dan menekan Simpan atau Jalankan.
4. **Bisa dilihat dan dihapus.** `ingatan` menampilkan M2; `lupa <kata>`
   menghapusnya. M3 hilang sendiri bila kebiasaannya berubah.

## Tahapan

| Kode | Pekerjaan | Status |
|---|---|---|
| M2 | Ingatan pilihan (ejaan dan nama) | aktif 2026-12-19 |
| M3a | Supplier biasa per bahan, cara bayar biasa per pelanggan di web | dipasang 2026-12-20 (IB2) |
| M3b | "Biasanya" ikut di jawaban Penasihat (R1e-2) dan di daftar kerja Pengarah (R1e-3) | dipasang 2026-12-20 |
| M3c | Kategori biasa untuk keterangan mutasi bank (Keuangan): di `belum dikategorikan` tiap catatan diberi "↳ biasanya <kategori>: ubah kategori K-n <kategori>". Harga biasa per bahan sudah ada sebelumnya: peringatan harga beda lebih dari 20% di pratinjau barang masuk (6a) dan `harga <bahan>` (F3), jadi tidak dibuat dua kali | dipasang 2026-12-20 (KB1, PR #507) |
| M4 | Arahan Owner dibaca agent dari dokumen (`arahan_owner.md`): Penasihat usaha dan jawaban "bagaimana cara" membaca aturan Owner lebih dulu; Owner melihatnya di web 🧭 Arahan Owner | dipasang 2026-12-20 (AR1, PR #508) |

## Jawaban Owner

Owner 2026-12-20: "Setuju m2-m4. Lalu semua kerjakan bertahap". Jadi satu
ingatan bersama dengan tiga lapis; M3c dikerjakan setelah R1e-2 dan R1e-3;
M4 tidak ditunda sampai Chief of Staff, dan Chief of Staff nanti ikut membaca
arahan yang sama.
