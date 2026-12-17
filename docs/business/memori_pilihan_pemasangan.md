# Memori pilihan: kode, pemasangan, dan uji (rencana M2b–M2d)

Rencana dan keputusan Owner 2026-12-16 ada di `docs/business/memori_pilihan.md`.
Dokumen ini menjelaskan yang sudah dibuat di kode.

## Yang bisa dilakukan

| Perintah / kejadian | Siapa | Hasil |
|---|---|---|
| `ingatan` (juga tombol 📋 Menu → ⚙️ Lainnya → 🧠 Ingatan) | Owner, Admin | Daftar ingatan: kata, arti, jenis, tanggal dibuat, berapa kali dipakai |
| `lupa <kata>` | Owner | Menghapus satu ingatan. Bila kata itu ada di beberapa jenis: `lupa supplier <kata>` |
| `ingat <kata> = <arti>` | Owner | Bot bertanya "... Ingat ini?" dengan [✅ Ya, ingat] [❌ Tidak]. Disimpan hanya setelah Ya. Jenis bisa ditulis di depan: `ingat supplier ...`, `ingat pelanggan ...`, `ingat bahan ...` (tanpa jenis: ejaan) |
| Owner memperbaiki hasil baca foto lalu mengirimnya | Owner | Setelah pratinjau, bot bertanya sekali untuk tiap kata yang diganti: "Anda memperbaiki hasil baca: 'Batlle' dibaca sebagai 'Battle' (bahan). Ingat ini?" [Ya] [Tidak] |
| Foto surat jalan, nota, atau PO dibaca | Siapa saja yang boleh mengirim foto itu | Bila ada kata yang diingat: "Saya ingat: 'Batlle EF' dibaca sebagai 'Battle EF'. Pakai ini?" [✅ Ya] [✏️ Ubah] sebelum pratinjau. Ya: kata diganti, jumlah pemakaian bertambah. Ubah: hasil baca tetap seperti terbaca |

Berlaku juga untuk foto yang jenisnya dikenali otomatis (Q1) lalu direkomendasikan (Q2).

## Aturan yang dijaga

- Bot tidak mengingat sendiri. Ingatan baru hanya setelah Owner menekan Ya.
- Tidak pernah disimpan: nominal uang, nomor rekening, alamat, nomor telepon.
  Bot menolak teks seperti itu, dan database juga menolak angka 5 digit atau
  lebih (juga bila ditulis `1.000.000` atau `0812-3456`).
- Dari perbaikan hasil baca, yang ditawarkan hanya kata tanpa angka (ukuran,
  jumlah, harga, tanggal tidak pernah ditawarkan), dan hanya perubahan ejaan
  yang mirip; untuk baris Supplier dan Pelanggan seluruh nama.
- Ingatan jenis supplier hanya mengganti baris `Supplier:`, jenis pelanggan
  hanya baris `Pelanggan:`, jenis bahan hanya baris barang; ejaan berlaku di
  ketiganya. Baris lain (Tanggal, No. PO, No. Surat Jalan) tidak pernah diubah.
- Satu kata punya satu arti per jenis. Arti baru menggantikan yang lama.
- Hasil baca terakhir per chat disimpan sementara di memori bot (2 jam, tidak
  di database) hanya untuk membandingkan dengan perbaikan Owner.
- Keuangan memakai tabel yang sama (`choice_memories`), tidak ada tabel kedua:
  nama pengirim transfer masuk (pelanggan) dan penerima transfer keluar
  (supplier). Rinciannya di `keuangan.md`, bagian "Ingat nama pengirim dan
  penerima". Di `ingatan`, nama yang disimpan apa adanya tampil sebagai
  `"NAMA" adalah pelanggan`.

## Database

- Migrasi `migrations/postgres/0031_choice_memories.up.sql` (batal: `.down.sql`).
- Hak akses `scripts/admin/choice_memory_runtime_role.sql`: SELECT, INSERT,
  DELETE, dan UPDATE hanya kolom `use_count` dan `last_used_at`.
- Bot menolak jalan (semua fitur barang masuk) bila role runtime punya hak
  lebih: TRUNCATE, atau UPDATE kolom lain.
- Tidak ada perubahan `runtime.env`: ikut aktif bersama barang masuk, dan
  menjawab "Memori pilihan belum dipasang di server (migrasi 0031)." sampai
  migrasi dijalankan. Sebelum migrasi, foto tetap dibaca seperti biasa.

## Pemasangan di server (Owner)

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| I1 | Backup | `BACKUP OK` |
| I2 | Ambil kode terbaru | `KODE OK` |
| I3 | Migrasi 0031 (`docker exec -i aios-postgres psql -U aios -d aios -v ON_ERROR_STOP=1 --single-transaction < /opt/aios-src/migrations/postgres/0031_choice_memories.up.sql`) | `CREATE TABLE`, `CREATE INDEX`, `REVOKE` |
| I4 | Hak akses: perintah yang sama dengan `scripts/admin/choice_memory_runtime_role.sql` | `GRANT`, `GRANT` |
| I5 | Restart `aios` (`sudo systemctl restart aios`, lalu `systemctl is-active aios`) | `active`; di journal `Choice memory: enabled` |

## Uji di server (U1–U6)

1. U1: Owner ketik `ingatan`. Hasil: "Belum ada ingatan..." dengan cara menambah.
2. U2: Owner ketik `ingat Batlle EF = Battle EF`, tekan ✅ Ya, ingat. Hasil:
   "✅ Diingat: "Batlle EF" dibaca sebagai "Battle EF" (ejaan)".
3. U3: kirim foto surat jalan, nota, atau PO yang memuat tulisan itu. Hasil:
   sebelum pratinjau muncul "Saya ingat: ... Pakai ini?" [Ya] [Ubah]. Tekan Ya:
   pratinjau memakai "Battle EF". Tidak ada yang tersimpan sebelum Simpan.
4. U4: ketik `ingatan`. Hasil: "dipakai 1x".
5. U5: Admin ketik `ingatan` (bisa lihat) lalu `lupa Batlle EF`. Hasil: "Hanya
   Owner yang bisa menambah atau menghapus ingatan."
6. U6: Owner ketik `lupa Batlle EF`. Hasil: "✅ Dilupakan ...". Lalu `ingatan`
   kosong lagi.

## Uji Keuangan di server (N1–N5, setelah I1–I5)

Pakai bukti transfer asli hanya di bot Telegram; jangan kirim ke chat Claude.

1. N1: kirim foto bukti transfer masuk dari pengirim yang belum terdaftar,
   keterangan `pemasukan`. Pilih ⬇️ Penjualan. Hasil: tercatat, lalu "Ingat
   nama ini? "NAMA" adalah pelanggan." Tekan ✅ Ya, ingat. Hasil: "✅ Diingat".
2. N2: ketik `ingatan`. Hasil: `"NAMA" adalah pelanggan`, tanpa nominal atau
   rekening.
3. N3: kirim foto transfer lain dari pengirim yang sama. Hasil: "Saya ingat:
   "NAMA" adalah pelanggan. Pakai ini?" [Ya] [Ubah]. Tekan Ya: usulan
   penjualan dengan baris 🧠 Diingat. Tekan Batal bila tidak ingin dicatat.
4. N4: ulangi N3 tetapi tekan Ubah. Hasil: "ingatan tidak dipakai", usulan
   seperti biasa.
5. N5: `lupa NAMA`. Hasil: "✅ Dilupakan". Foto berikutnya tidak bertanya lagi.

## Kembali ke kondisi semula

Jalankan `0031_choice_memories.down.sql` dengan perintah yang sama seperti I3,
lalu restart `aios`. Semua ingatan hilang; foto tetap dibaca seperti sebelum M2.
