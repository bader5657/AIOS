# Kesesuaian dengan Blueprint v1

Status: dibuat 2026-12-20. Project Owner 2026-12-20: "Bagaimana caranya
blueprint tidak berubah, tapi sebagai acuan dan pembanding untuk pengerjaan
apakah sudah sesuai, terarah dan tidak keluar jalur. Agar jika saya tanya kembali
masih ada yang asli buah pikiran saya."

## Aturan

1. **Blueprint tidak diubah.** `docs/AIOS_ARCHITECTURE_v1.md` tetap tulisan asli
   Owner. Isinya dikunci tes otomatis
   (`tests/unit/core_platform/test_blueprint_unchanged.py`): bila satu huruf pun
   berubah, tes gagal dan PR tidak boleh di-merge tanpa keputusan Owner.
2. **Dokumen ini pembandingnya.** Setiap butir Blueprint dibandingkan dengan
   kenyataan di server. Bila pengerjaan berbeda dari Blueprint atas keputusan
   Owner, perbedaan dan alasannya dicatat di sini, bukan di Blueprint.
3. Setiap usulan kerja baru dicek dulu terhadap tabel ini: sesuai Blueprint v1,
   berbeda dengan keputusan Owner yang tercatat, atau di luar v1 (dikerjakan
   setelah v1 100%).
4. Kemajuan dicatat di Roadmap (`docs/AIOS_Roadmap_Frozen.md`) dan Peta AIOS
   (`docs/business/peta_aios.md`).

## Perbandingan

Arti kolom "Sesuai": **ya** = sesuai Blueprint; **berbeda** = berbeda atas
keputusan Owner (alasan dicatat); **belum** = bagian Blueprint yang belum
dikerjakan.

| Butir Blueprint v1 | Kenyataan 2026-12-20 | Sesuai |
|---|---|---|
| Vision: lebih sedikit kerja manual, lebih banyak otomatis | foto surat jalan/nota/PO dibaca otomatis, rekap pagi, Pengarah, saran bulanan | ya |
| Core Principle: satu antarmuka, banyak kemampuan; pengguna tidak memilih agent | Specialist Router memilih agent sendiri; bertanya bila ragu (paling banyak 4 pilihan) | ya |
| Primary interface: Telegram | **Web AIOS** jadi tempat kerja utama; Telegram hanya laporan (Owner 2026-12-18: "semua running di web"). Blueprint tidak diubah (Owner 2026-12-20) | berbeda |
| Future interfaces: Web | sudah ada dan menjadi utama | ya |
| Future interfaces: Mobile | ditunda sampai v1 100% (Owner 2026-12-20) | berbeda (waktu) |
| Future interfaces: API | dibuat hanya bila benar-benar dibutuhkan (Owner 2026-12-20) | belum |
| Future interfaces: Voice | perintah lewat suara, satu arah; jawaban tulisan (Owner 2026-12-20); 🎤 Rekam suara, Whisper lokal (`perintah_suara.md`) | selesai |
| Future interfaces: WhatsApp jika diperlukan | dibuat bila Owner membutuhkan | belum |
| Official Pipeline | Telegram Adapter → Universal Ingestion → Request Context → … → AIOS Core terpasang (Core Platform selesai); web memakai aturan yang sama | ya |
| AIOS Brain: Chief of Staff | 🗺️ Peta AIOS dan laporan Senin | ya |
| AIOS Brain: Advisor | Penasihat usaha dan keuangan (dari data); 💬 Advisor O12: diskusi umum Owner, keputusan berurutan, memakai 📚 Pengetahuan (`advisor.md`) | ya |
| AIOS Brain: Specialist Router | terpasang | ya |
| AIOS Brain: AIOS Memory | Ingatan M2–M4 dan Arahan Owner | ya |
| AIOS Brain: Decision Engine, Knowledge, Planner | Knowledge: 📚 Pengetahuan (DK2, 2026-12-21); Planner: 🗺️ Rencana pesanan (O9, `perencana.md`); Decision Engine: 📜 Aturan AIOS (O10, `aturan_aios.md`) | ya |
| Initial Specialists: Admin, Finance | terpasang | ya |
| Initial Specialists: Content | Pembuat Konten KT1–KT3 terpasang 2026-12-21 | ya |
| Initial Specialists: Creative | Creative Agent CR1–CR3 terpasang 2026-12-21 | ya |
| Initial Specialists: CTO | ya | CT1–CT3 terpasang 2026-12-21 (`cto.md`): halaman 🛠️ Teknis, laporan teknis Senin, cek sesudah pasang; CT4 dan CT5 usulan |
| Universal Ingestion: semua jenis diterima, file asli disimpan dulu | diterima dan disimpan; dipahami: teks, foto, PDF; Word, Excel, CSV, teks dibaca ke 📚 Pengetahuan (DK1–DK2 selesai); Excel/CSV ke Produk, PO, Mutasi bank (DK3 selesai); link web dan YouTube ke 📚 Pengetahuan (I5, `baca_link.md`); berkas video: ucapannya diringkas AI lokal ke 📚 Pengetahuan (I6, `baca_video.md`) | ya, sebagian |
| Storage: file asli di `/opt/aios/data/documents`, PostgreSQL menyimpan metadata | sesuai | ya |
| Source `/opt/aios-src`, runtime `/opt/aios`; rahasia tidak masuk Git | sesuai | ya |
| Service: `aios.service`, aktif setelah reboot, satu polling Telegram | sesuai | ya |
| Current Version: `0.1.0-alpha` | `VERSION` 0.2.0 (Owner 2026-12-11: "Setuju 0.2.0"); Blueprint mencatat versi saat ditulis | berbeda (waktu) |
| Short-Term Priorities: 1 Shoegabox Admin | selesai | ya |
| Short-Term Priorities: 2 Content Production System, 3 Digital Asset Generator | selesai 2026-12-21 (KT1–KT3; AS1–AS4); KT4 posting otomatis lewat Buffer 2026-12-23 | ya |
| Short-Term Priorities: 4 Creative Agent | selesai 2026-12-21 (CR1–CR3) | ya |
| Fitur baru harus mendukung salah satu prioritas, selain itu masuk backlog | Keuangan, web, dan Otak dikerjakan atas keputusan Owner (rencana K1, W1, R1) | berbeda (keputusan Owner) |
| Development Rules: satu tahap satu waktu, diverifikasi sebelum lanjut | satu PR per tahap, uji di server sebelum tahap berikutnya | ya |
| Development Rules: uji melalui Telegram | uji sekarang lewat web (Telegram hanya laporan) | berbeda (ikut antarmuka) |
| Development Rules: rahasia tidak di kode; tidak menambah fondasi tanpa kebutuhan | sesuai | ya |
| Dependency Direction | dijaga tes batas impor | ya |
| Intelligence (Roadmap): AIOS belajar dari data usaha | 🔎 Analisa usaha L1-a–d: pola, pelanggan, perkiraan, harga dan uang dihitung kode dari data tersimpan; AI tidak menebak angka (`analisa_usaha.md`) | ya, sebagian |
| Long-Term Direction (konten otomatis, website, banyak bisnis, banyak specialist) | arah jangka panjang, bukan isi v1 | — |

## Riwayat

| Tanggal | Perubahan |
|---|---|
| 2026-12-20 | Dibuat; Blueprint dikunci tes; perbedaan antarmuka utama (web) dicatat di sini, bukan di Blueprint |
