# AIOS Roadmap (Frozen)

> Status: Frozen
>
> Dokumen ini merupakan roadmap resmi implementasi AIOS.
>
> Roadmap ini mengacu pada Blueprint resmi:
>
> `docs/AIOS_ARCHITECTURE_v1.md`
>
> Blueprint tetap menjadi **Source of Truth** untuk arsitektur dan desain sistem.
>
> Roadmap digunakan untuk mencatat progres implementasi berdasarkan Blueprint dan tidak menggantikan Blueprint.

---

# Roadmap Progress

Status per 2026-12-20, disesuaikan dengan kenyataan di server dan dibandingkan
dengan arah Blueprint v1 (status saja, tanpa lingkup baru; Project Owner
2026-12-20). Rincian per bagian: `docs/business/peta_aios.md` (🗺️ Peta AIOS di
web). Perbandingan Blueprint dengan kenyataan:
`docs/business/kesesuaian_blueprint.md`.

## Foundation

| Area | Status | Kenyataan |
|------|--------|-----------|
| Governance | ✅ | Governance Decision 001–008 |
| Engineering | ✅ | tes unit otomatis, batas impor antar lapisan dijaga tes |
| Infrastructure | ✅ | VPS, Docker PostgreSQL, systemd `aios.service`, backup malam, uji pemulihan, monitoring |
| Domain Foundation | 🟡 | kontrak dasar dan Pelanggan (DF-03, DF-04) terpasang dan dipakai; Conversation dan lainnya belum diterbitkan |
| Repository | 🟡 | repository domain untuk Pelanggan (PostgreSQL); bagian bisnis lain memakai akses database langsung di `core/app` dan adapter |
| Storage | ✅ | Universal Storage: file asli di `/opt/aios/data/documents`, metadata dan lokasi di PostgreSQL (sesuai Blueprint "Storage") |
| Validation | 🟡 | validasi Pelanggan lewat Domain Foundation; data bisnis lain divalidasi di aplikasi dan diuji tes otomatis |

Sesuai arah v1: ya. Perluasan Domain Foundation ke bagian lain hanya bila
dibutuhkan (Project Owner 2026-12-20).

---

## Core Platform

Status : ✅ Completed — Verified — Accepted (Stage 10.6.1 final closure,
`docs/core-platform/stage-10.6.1-final-closure/`)

Sesuai arah v1: ya (Official Pipeline, Universal Ingestion, Registry, Event
Engine, AIOS Core).

---

## Intelligence

Status : 🟡 In Progress — persiapan selesai (`docs/intelligence/`, stage 0.1–0.33:
batas otoritas Brain, kontrak inferensi, adaptor Ollama, pemanggilan Brain) dan
AI sudah dipakai di fitur bisnis (Otak, Specialist Router, Penasihat, saran
bulanan; uang hanya ke AI lokal). Fase Intelligence penuh (AI belajar dari data,
mis. rekomendasi HPP otomatis) belum; perlu evaluasi tersendiri dan persetujuan
Project Owner.

Sesuai arah v1: ya (AIOS Brain: Advisor, Specialist Router, AIOS Memory).

---

## Business Capability

Status : 🟡 In Progress
- Admin usaha (AIOS v1 – Admin usaha, `VERSION` 0.2.0): ✅ selesai dan
  terverifikasi 2026-12-11; tambahan berikutnya juga terpasang.
- Keuangan (Finance specialist): ✅ dompet, impor mutasi bank, laporan, utang,
  penasihat dan saran bulanan, terpasang 2026-12-12 s.d. 2026-12-20.
- AIOS Brain: ✅ Specialist Router, Penasihat usaha, Pengarah, Ingatan dan Arahan
  Owner, Chief of Staff (Peta AIOS), Knowledge (📚 Pengetahuan, 2026-12-21); belum:
  Planner, Decision Engine, Advisor umum.
- Content (Pembuat Konten) dan Digital Asset Generator: ✅ terpasang 2026-12-21.
- Creative Agent: ✅ terpasang 2026-12-21.
- Specialist lain (CTO): ✅ CT1–CT3 terpasang 2026-12-21 (`docs/business/cto.md`).

Sesuai arah v1: ya. Urutan berikutnya mengikuti Blueprint "Short-Term
Priorities": Content Production System, Digital Asset Generator, Creative Agent.
Record: `docs/business/rencana_pengembangan.md`.

---

## Interfaces

Status : 🟡 In Progress — Web AIOS ✅ (W1–W10, terpasang 2026-12-18 dan
2026-12-19) menjadi tempat kerja utama; Telegram ✅ untuk laporan (keputusan
Project Owner 2026-12-18). Voice (perintah lewat suara, satu arah) ⏳ belum.
WhatsApp dan API: dibuat bila dibutuhkan. Mobile: setelah v1 100%.

Sesuai arah v1: ya untuk "satu antarmuka, banyak kemampuan"; berbeda dari
Blueprint "Primary interface: Telegram" atas keputusan Project Owner, dicatat di
`docs/business/kesesuaian_blueprint.md` (Blueprint tidak diubah).

---

## External Integrations

Status : 🟡 In Progress — layanan luar yang dipakai: Telegram Bot API, Anthropic
API (Claude; angka uang tidak dikirim), Hostinger AI Router (cadangan baca
foto). Bank, marketplace, Google: bila dibutuhkan.

Sesuai arah v1: ya (Official Pipeline berakhir di "External Services").

---

# Update Rules

1. Blueprint (`docs/AIOS_ARCHITECTURE_v1.md`) adalah Source of Truth.
2. Roadmap hanya mencatat progres implementasi.
3. Status hanya diperbarui setelah implementasi selesai dan diverifikasi.
4. Tidak menambahkan scope baru ke roadmap selama fase implementasi.
5. Perubahan arsitektur dilakukan melalui Blueprint, bukan melalui Roadmap.

# Revision History

| Version | Date | Description |
|----------|------------|---------------------------|
| v1.0 | 2026-07-21 | Initial frozen roadmap |
| v1.1 | 2026-12-05 | Status update only (rule 3): Core Platform completed; Business Capability in progress. No scope added. |
| v1.2 | 2026-12-11 | Status update only (rule 3): Admin usaha (AIOS v1) completed and verified, `VERSION` 0.2.0. No scope added. |
| v1.3 | 2026-12-19 | Status update only (rule 3): Interfaces in progress, Web AIOS (W1 to W10) installed and verified. No scope added. |
| v1.4 | 2026-12-20 | Status update only (rule 3), Project Owner 2026-12-20: all areas matched to what runs in production and compared with the Blueprint v1 direction; Foundation, Intelligence, External Integrations updated. No scope added. |
