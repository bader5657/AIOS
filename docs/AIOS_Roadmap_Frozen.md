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

## Foundation

| Area | Status |
|------|--------|
| Governance | ✅ |
| Engineering | ✅ |
| Infrastructure | ✅ |
| Domain Foundation | 🟡 |
| Repository | ⏳ |
| Storage | ⏳ |
| Validation | ⏳ |

---

## Core Platform

Status : ✅ Completed — Verified — Accepted (Stage 10.6.1 final closure,
`docs/core-platform/stage-10.6.1-final-closure/`)

---

## Intelligence

Status : ⏳ Not Started — next candidate, needs separate evaluation and
Project Owner approval. The local model that reads delivery-note photos is a
bounded business feature, not this phase.
---

## Business Capability

Status : 🟡 In Progress — Admin usaha (AIOS v1: goods received, stock,
suppliers, purchase orders, products and HPP, sales, receivables, reports)
completed and verified in production on 2026-12-11, `VERSION` 0.2.0, by
Project Owner decision ahead of Intelligence. The other business work is
not started; what comes next awaits a Project Owner decision. Record:
`docs/business/rencana_pengembangan.md`.
---

## Interfaces

Status : 🟡 In Progress — Web AIOS (browser) installed and verified in
production on 2026-12-18 and 2026-12-19 (W1 to W10: sign-in with user name
and password, menus, tables with search, column forms, charts, Excel
download, phone layout, history); Telegram now sends reports only. Mobile,
API, Voice and WhatsApp are not started. Record: `docs/business/web.md`,
`docs/business/rencana_pengembangan.md`.
---

## External Integrations

Status : ⏳ Not Started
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
