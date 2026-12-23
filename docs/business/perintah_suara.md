# 🎤 Perintah suara (I3)

Owner 2026-12-20: "saya memberikan perintah lewat voice". Bagian Blueprint: Future interfaces, Voice;
Universal Ingestion, memahami pesan suara. Peta AIOS: **I3**.

## Cara pakai

| Di mana | Caranya | Hasil |
|---|---|---|
| Web (semua halaman yang punya kotak ketik) | Tekan **🎤 Rekam suara**, ucapkan satu perintah, tekan **⏹️ Berhenti dan kirim** | `🎤 Terdengar: «…»`, lalu jawabannya sama seperti perintah itu diketik |
| Web 📎 Kirim berkas | Berkas suara (.ogg, .m4a, .mp3, .webm, .wav), mis. rekaman Voice Memo | Sama |
| Telegram | Pesan suara 🎤 (hanya bila Telegram tidak dalam mode "hanya laporan") | Sama |

Contoh yang diucapkan: "stok", "sisa po", "stok kardus hari ini berapa", "catat pengeluaran 50 ribu bensin".

- **Satu arah**: AIOS mendengar, jawabannya tetap tulisan.
- **Hanya Owner dan Admin.** Karyawan mendapat "Perintah suara hanya untuk Owner dan Admin."
- **Tidak ada yang tersimpan hanya karena suara.** Kalimat yang terdengar berjalan lewat jalur ketik yang
  sama (menu, perintah, Specialist Router, Otak). Perintah yang mencatat tetap memberi pratinjau dengan
  ✅ Simpan. Bila ada kata yang salah dengar, tekan Batal lalu ulangi atau ketik.
- Paling lama **2 menit** per pesan, paling besar 10 MB.

## Cara kerja dan keamanan

- Suara diubah menjadi tulisan **di server sendiri** oleh Whisper (model `small`, faster-whisper, CPU),
  bahasa Indonesia, dengan daftar kata usaha (stok, kardus, catat, po, nota, lembar, …) supaya tidak salah
  tulis. Suara **tidak pernah dikirim ke AI luar**, termasuk Claude.
- Uji di lingkungan uji: pesan 3–4 detik terdengar dalam **±2 detik**. Model dimuat pada pesan suara
  pertama (sekali, beberapa detik) dan memakai ±600 MB memori.
- Satu pesan suara diproses satu per satu (antre), supaya CPU tidak berebut dengan AI lokal lain.
- Pesan suara Telegram tetap diarsipkan seperti sebelumnya (Universal Ingestion). Rekaman web tidak
  disimpan.
- Halaman web memakai satu skrip kecil sendiri (`/rekam.js`) untuk mikrofon. Skrip dari situs lain tetap
  diblokir. Browser akan bertanya izin mikrofon pada pemakaian pertama.

Kode: `core/app/voice.py` (siapa boleh, antre, merapikan kalimat), `core/adapters/whisper_voice.py`
(membuka suara dan Whisper), `core/adapters/telegram/voice.py` (jalur pesan), web
`core/adapters/web/server.py` dan `bridge.py`. Paket tambahan: `requirements-voice.txt`.

## Status

| Kode | Isi | Status |
|---|---|---|
| I3-a | Perintah suara: web 🎤 Rekam suara, berkas suara, pesan suara Telegram; Whisper lokal | selesai 2026-12-22 (PR #560; V1–V4 BACKUP OK, KODE OK, PAKET OK, model OK, active, Voice commands enabled; uji V5 lulus: «sisa po» terdengar dan dijawab) |
| I3-b | 🎤 di samping kolom tulisan isian berkolom: suara hanya mengisi kolom | selesai 2026-12-23 (PR #597; KODE OK, active; uji I3-b-1 lulus: "promo akhir tahun" masuk ke kolom Catatan) |

## I3-b: isi kolom dengan suara (selesai 2026-12-23)

Disetujui Owner dalam daftar U1 2026-12-22 ("Untuk ct4 sampe i3-b saya ok").

- Di web, isian berkolom (➕ Tambah di 💸 Catat uang, 📣 Konten, 🎨 Kampanye, 🖼️ Gambar, ✏️ Ubah formulir,
  🧭 Arahan Owner → 🗣️ Gaya bahasa usaha) punya tombol kecil **🎤** di samping setiap kolom tulisan.
- Tekan 🎤, bicara, tekan ⏹️ (paling lama 1 menit). Kata yang terdengar **ditambahkan ke kolom itu saja**,
  lalu bisa dibetulkan dengan ketik. Tidak ada perintah yang dijalankan dan tidak ada yang tersimpan sampai
  tombol isian (💾 Kirim, 💾 Simpan) ditekan.
- Kolom angka (jumlah, harga) tidak diberi 🎤, supaya angka tidak salah dengar; ketik saja. Di ✏️ Ubah
  (isian dari bot) hanya kolom kata yang diberi 🎤: nama, catatan, keterangan, alamat, pelanggan, supplier.
- 🎤 hanya muncul bila model suara sudah terpasang di server.
- Aturan sama dengan I3-a: hanya Owner dan Admin, didengar Whisper di server sendiri, rekaman tidak disimpan,
  tidak dikirim ke AI luar. Tombol hanya muncul bila Perintah suara menyala (`AIOS_VOICE_ENABLED=1`).

Kode: `core/adapters/web/server.py` (`/dikte`, `/dikte.js`), `core/adapters/telegram/voice.py`
(`dictation`, pemeriksaan yang sama dengan pesan suara).

Pasang: cukup kotak kode biasa (KODE OK, active). Uji I3-b-1: 📣 Konten → ➕ Tambah → tekan 🎤 di samping
Catatan → ucapkan "promo akhir tahun" → ⏹️. Cukup jawab: kata itu masuk ke kolom Catatan, ya atau tidak.

## Pasang (Owner, di `aios-prod-01` sebagai `aiosadmin`)

Tidak ada migrasi database.

V1 (titik kembali):

```bash
sudo systemctl start aios-backup.service && sleep 2 && sudo journalctl -u aios-backup.service -n 5 --no-pager | grep "BACKUP OK"; cd /opt/aios-src && echo "TITIK KEMBALI $(git rev-parse --short HEAD)"
```

Hasil: `BACKUP OK` dan `TITIK KEMBALI …`.

V2 (kode dan paket):

```bash
cd /opt/aios-src && git fetch origin main && git merge --ff-only origin/main && [ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] && echo "KODE OK" && V=/opt/aios/runtime/venv && if [ -w "$V/lib" ]; then "$V/bin/pip" install -q -r requirements-voice.txt; else sudo "$V/bin/pip" install -q -r requirements-voice.txt; fi && "$V/bin/python" -c "import faster_whisper, numpy; print('PAKET OK', faster_whisper.__version__, numpy.__version__)"
```

Hasil: `KODE OK` dan `PAKET OK 1.2.1 2.5.3`.

V3 (model suara, sekitar 460 MB, diperiksa sidiknya):

```bash
sudo install -d -o aiosadmin -g aiosadmin -m 750 /opt/aios/data/models && sudo -u aiosadmin /opt/aios/runtime/venv/bin/python -c "from faster_whisper import download_model; download_model('small', output_dir='/opt/aios/data/models/whisper-small')" && echo "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671  /opt/aios/data/models/whisper-small/model.bin" | sha256sum -c
```

Hasil: `/opt/aios/data/models/whisper-small/model.bin: OK`.

V4 (nyalakan dan jalankan ulang; cadangan runtime.env dibuat dulu):

```bash
F=/opt/aios/runtime/config/runtime.env && sudo cp -p "$F" "$F.bak-suara" && (sudo grep -q "^AIOS_VOICE_ENABLED=" "$F" || echo "AIOS_VOICE_ENABLED=1" | sudo tee -a "$F" >/dev/null) && sudo systemctl restart aios && sleep 15 && systemctl is-active aios && sudo journalctl -u aios -n 80 --no-pager | grep "Voice commands"
```

Hasil: `active` dan `Voice commands: enabled (local AI)`.

V5 (uji, oleh Owner): web → 💬 Ketik → **🎤 Rekam suara** → izinkan mikrofon → ucapkan "sisa po" → tekan
**⏹️ Berhenti dan kirim**. Cukup jawab: muncul `🎤 Terdengar: «Sisa po»` lalu daftar sisa PO, ya atau tidak.

Mematikan lagi (tanpa menghapus apa pun): ubah baris `AIOS_VOICE_ENABLED=1` menjadi `0` di runtime.env,
lalu `sudo systemctl restart aios`.

## Usulan berikutnya (perlu persetujuan)

- Model lebih besar (`medium`) bila banyak kata salah dengar; lebih lambat dan memakai ±1,5 GB memori.
