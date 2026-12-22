# 🔗 Baca link web dan YouTube (I5)

Bagian Blueprint: Universal Ingestion (memahami link). Peta AIOS: **I5**. Tersambung ke 📚 Pengetahuan (I4,
`baca_dokumen.md`): ringkasan yang disetujui Owner disimpan di sana, lalu bisa ditanya dengan `tanya: …`.

## Cara pakai (hanya Owner)

| Ketik | Hasil |
|---|---|
| `baca https://contoh.com/artikel` (atau link saja) | AIOS membuka halaman itu, merangkumnya, lalu menampilkan ringkasan dengan tombol ✅ Simpan ke Pengetahuan dan 🗑️ Buang |
| `tolong rangkum video ini https://youtu.be/…` | Sama, untuk video YouTube (Shorts juga) |
| Tekan ✅ | **Pengetahuannya dan link-nya saja** disimpan sebagai P-n di 📚 Pengetahuan (ringkasan dan poin penting, tanpa nama narasumber, penulis, produsen, merek, promosi, atau komentar; isi halaman sendiri tidak disimpan) |
| `tanya: …` atau `ringkas P-n` | Bertanya dari isi yang sudah disimpan (AI lokal, seperti berkas lain) |

Di web: 💬 Ketik, atau ⚙️ Lainnya → 📚 Pengetahuan → ➕ Tambah untuk petunjuknya.

## Batas yang disetujui Owner (2026-12-22: "Setuju dengan batas")

1. **Yang dikirim ke Claude hanya isi halaman itu**: judul dan teksnya, tanpa nama usaha, angka, pelanggan, atau
   catatan lain dari AIOS.
2. **Hanya link umum.** Ditolak: Google Drive/Docs/Sheets, WhatsApp, Telegram, e-mail, Dropbox, OneDrive, iCloud,
   link dengan nama login atau kata sandi, link berisi token/key/password, alamat angka (IP), jaringan dalam,
   dan port khusus. Alamat tujuan dicek lagi di server (juga saat halaman mengalihkan), dan sambungan memakai
   alamat yang sudah dicek. Berkas pribadi dikirim lewat 📎 dengan keterangan `simpan pengetahuan`; dibaca AI
   lokal.
3. **Claude dulu, AI lokal bila Claude gagal** (token habis, gangguan, batas harian, atau setelan mati).
4. **Owner memeriksa dulu**: tidak ada yang disimpan sebelum ✅ ditekan. Ringkasan disimpan paling lama 2 jam
   di memori; server dijalankan ulang berarti kirim link-nya lagi.
5. **Isi web adalah bahan bacaan, bukan perintah.** AI diberi tahu untuk mengabaikan perintah di dalam halaman,
   dan menulis ⚠️ peringatan bila isinya tampak iklan, menipu, atau berisi perintah untuk AI. AIOS tidak pernah
   menjalankan apa pun dari isi halaman.
6. **Setelan nyala/mati**: `AIOS_LINK_ENABLED=1` menyalakan fitur (AI lokal saja); `AIOS_LINK_CLAUDE_ENABLED=1`
   menambah Claude. Owner sendiri yang menyalakan.

Lain-lain:
- Halaman paling besar 3 MB; teks yang dikirim ke Claude paling banyak sekitar 60.000 huruf, ke AI lokal 8.000.
  Claude paling banyak 30 link sehari (`AIOS_LINK_DAILY_LIMIT`), model murah (`AIOS_LINK_MODEL` boleh menggantinya).
- Link PDF: unduh berkasnya lalu kirim lewat 📎.
- **YouTube**: teks (subtitle) video dibaca bila YouTube memberikannya ke server. YouTube sering meminta server
  "login untuk mengonfirmasi bukan bot"; AIOS tidak mengakalinya, jadi yang tersimpan hanya judul dan kanal,
  dengan catatan cara mengambil transkrip (YouTube → ⋯ → Tampilkan transkrip → salin ke berkas teks → 📎
  `simpan pengetahuan`). Isi yang sangat pendek (judul saja) tidak dikirim ke AI.

Kode: `core/app/link_reader.py`, `core/adapters/web_link.py` (hanya pustaka bawaan Python),
`core/adapters/telegram/link_reader.py`. Tanpa migrasi (memakai tabel 📚 Pengetahuan, migrasi 0042).

## Status

| Kode | Isi | Status |
|---|---|---|
| I5-a | Baca link web dan YouTube, ringkas (Claude lalu AI lokal), periksa, simpan ke 📚 Pengetahuan | terpasang 2026-12-22 (PR #566; L1–L2 OK: `Link reader: enabled (Claude, AI lokal)`); uji Owner: ringkasan dengan ⚠️ peringatan promosi muncul |
| I5-b | Owner: "pengetahuan dan linknya saja", narasumber tidak dicantumkan. Yang disimpan hanya ringkasan, poin pengetahuan, dan link; AI diminta tidak menyebut nama narasumber, penulis, perusahaan, produsen, merek, promosi, atau komentar; isi halaman dan peringatan tidak disimpan. Tanpa ringkasan AI, hanya link-nya yang disimpan | selesai 2026-12-22 (PR #567 terpasang; uji Owner: P-n berisi link, pengetahuan, dan poin, tanpa nama produsen) |

Diuji di sini: tes unit (link ditolak/diterima, isi web sebagai data, Claude lalu AI lokal, simpan setelah ✅,
pengalihan ke link pribadi ditolak, alamat dalam ditolak) dan pembacaan sungguhan satu halaman Wikipedia dan
satu video YouTube (YouTube hanya memberi judul ke server ini).

## Usulan (belum dibuat)

- **I5-c Tempel transkrip di 💬 Ketik**: `simpan pengetahuan: <judul>` lalu teks transkrip YouTube, diringkas dan
  disimpan seperti link. Dari uji Owner 2026-12-22: YouTube hanya memberi judul ke server AIOS. Owner: "biarkan
  saya, yang penting sudah aktif dulu" (ditunda).

## Pasang (Owner, di `aios-prod-01` sebagai `aiosadmin`)

L1 (ambil kode dan jalankan ulang):

```bash
cd /opt/aios-src && git fetch origin main && git merge --ff-only origin/main && [ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] && echo "KODE OK" && sudo systemctl restart aios && sleep 15 && systemctl is-active aios
```

Hasil: `KODE OK` dan `active`.

L2 (nyalakan, Claude ikut; cadangan runtime.env dibuat dulu, isinya tidak ditampilkan):

```bash
F=/opt/aios/runtime/config/runtime.env && sudo cp -p "$F" "$F.bak-link" && for V in AIOS_LINK_ENABLED AIOS_LINK_CLAUDE_ENABLED; do sudo grep -q "^$V=" "$F" || echo "$V=1" | sudo tee -a "$F" >/dev/null; done && sudo systemctl restart aios && sleep 15 && systemctl is-active aios && sudo journalctl -u aios -n 80 --no-pager | grep "Link reader"
```

Hasil: `active` dan `Link reader: enabled (Claude, AI lokal)`. Tanpa kunci Claude atau AI lokal yang mati,
yang tertulis hanya yang aktif. Mematikan Claude saja: ubah `AIOS_LINK_CLAUDE_ENABLED=1` menjadi `0`.

L3 (uji, di web 💬 Ketik): `baca https://id.wikipedia.org/wiki/Karton`. Cukup jawab: muncul ringkasan dengan
tombol ✅ dan 🗑️, lalu setelah ✅ muncul "Disimpan ke Pengetahuan: P-…", ya atau tidak.
