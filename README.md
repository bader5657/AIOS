# AIOS

Artificial Intelligence Operating System

Version: 0.2.0 (AIOS v1 – Admin usaha)

## Current Verified Foundation

Stage 9 operational alignment has verified the systemd-managed Telegram/Core
Platform runtime foundation, single-poller operation, reboot activation,
source/runtime separation, and security/exclusion boundaries.

Current production-operational evidence covers:

- an enabled and active `aios.service` host process using the approved runtime
  Python virtual environment;
- automatic activation after reboot and exactly one Telegram polling process;
- a loopback-only PostgreSQL production endpoint;
- read-only production source separated from runtime configuration, data,
  rollback artifacts, business originals, Manifests, and generated cache;
- protected runtime configuration and Git exclusion boundaries; and
- `systemctl` and journald as the verified operational observability surfaces.

This operational foundation does not establish Brain, LLM, Memory, Specialist,
autonomous workflow, or completed business-management capability.

## Verified Components and Limits

- **Telegram and Universal Ingestion:** the Telegram transport adapter,
  production single poller, bounded delegation, `RequestContext` lifecycle,
  Storage/Metadata/Manifest flow, and receipt/readiness acknowledgement are
  verified. This is not arbitrary semantic understanding, autonomous response,
  web retrieval, or completed business workflow evidence.
- **Storage, Metadata, and Document Manifest:** original-file storage,
  bounded metadata extraction, and Document Manifest creation after approved
  storage and metadata processing are verified. These components are not a
  generalized storage or document-intelligence platform.
- **PostgreSQL Registry:** bounded persistence, Registry-local transaction
  ownership, commit/rollback behavior, and approved pipeline integration are
  verified. No ORM platform, automatic retry, pooling capability,
  deduplication, or autonomous persistence orchestration is claimed.
- **Event Engine:** async in-process processing of approved `EventEnvelope`
  inputs, bounded handler outcomes, and Registry-before-Event ordering are
  verified. No broker, queue, durable event ledger, retry, or distributed
  dispatch is implemented.
- **AIOS Core:** the async routing boundary is stateless and deterministic,
  accepts an `EventEnvelope`, and returns bounded readiness with
  `AIOS_BRAIN_BOUNDARY` as its sole positive target. It does not invoke Brain,
  execute an LLM, reason, or complete business work.
- **Asset Pipeline:** lifecycle behavior is verified within the approved
  ingestion, storage, metadata, and Manifest scope. This is component evidence,
  not whole-product completion.
- **Mission Control:** verification covers its status/version/environment and
  bounded image/Manifest inventory formatter. Its static `Running` text is not
  service-health, readiness, monitoring-platform, or command-center evidence.

## Business Features in Production

Activated by the Project Owner on `aios-prod-01`, Telegram private chat with
the bot. Owner only unless noted; Admin / Karyawan are registered by the
Owner (`docs/business/sistem_peran.md`):

| Feature | Since | Documentation |
|---|---|---|
| Customer registration (`catat pelanggan`, form, Simpan/Batal) | 2026-12-05 | `docs/business/customer_registration_production_activation_runbook.md` |
| Goods received (`barang masuk`): typed form with stock, prices and colly; `stok` to view stock | 2026-12-05 | `docs/business/goods_receipt_telegram_v1.md` |
| Delivery-note photo reading for goods received, on a local Ollama model (`qwen2.5vl:7b`, no external service) | 2026-12-05 | `docs/business/goods_receipt_photo_activation_runbook.md` |
| Nightly backup of database, documents and runtime config | 2026-12-05 | `docs/operations/daily-backup.md` |
| Simple Telegram monitoring (bot, database, photo reader, backup, disk) | 2026-12-05 | `docs/operations/monitoring.md` |
| Admin / Karyawan registration (`daftar`; Owner: `pengguna`, Izinkan / Tolak / Cabut) | 2026-12-05 | `docs/business/sistem_peran.md` |
| Stock from counted leftovers (`sisa bahan`): usage and surplus recorded; Owner, Admin and Karyawan report | 2026-12-06 | `docs/business/sisa_bahan.md` |
| Stock correction and preview warnings | 2026-12-06 | `docs/business/koreksi_stok.md` |
| Morning recap to the Owner at 08.00 WIB (later with bills due) | 2026-12-06 | `docs/business/rekap_harian.md` |
| Low-stock minimums (`batas stok`), material price history (`harga`), Excel export (`ekspor`) | 2026-12-09 | `docs/business/stok_menipis.md`, `docs/business/riwayat_harga.md`, `docs/business/ekspor_excel.md` |
| Purchase orders (from photo, matched to delivery notes, `sisa po`) and purchase report | 2026-12-09 to 2026-12-10 | `docs/business/laporan_pembelian.md` |
| Products with material recipes, estimated HPP (Owner only) | 2026-12-10 | `docs/business/produk_resep.md`, `docs/business/hpp.md` |
| Finished-goods stock, sales orders, sales notes (incl. handwritten-note photo and PDF note), payments, sales report and receivables | 2026-12-10 | `docs/business/stok_barang.md`, `docs/business/penjualan.md`, `docs/business/laporan_penjualan.md` |
| Material usage report (`pemakaian`) | 2026-12-10 | `docs/business/pemakaian_bahan.md` |
| Plain sentences understood as commands (Claude first, local AI as fallback), `VERSION` 0.2.0 | 2026-12-11 | `docs/business/otak_admin.md` |
| Business wallets and money records; BCA e-Statement PDF import (finance stays on the server, local AI only) | 2026-12-12 | `docs/business/keuangan.md` |
| Web AIOS in a browser (W1 to W10): sign-in with user name and password, menus, tables, forms, charts, Excel download, phone layout, history; Telegram sends reports only | 2026-12-18 to 2026-12-19 | `docs/business/web.md` |
| Photo-kind recognition for uncaptioned photos and files (local AI only) | 2026-12-19 | `docs/business/pengenal_jenis_foto.md` |
| Owner's choice memory (spelling and names, `ingatan`, `lupa`) | 2026-12-19 | `docs/business/memori_pilihan.md` |
| Specialist Router: one entry point for Owner and Admin (Admin usaha and Keuangan) | 2026-12-19 | `docs/business/orkestrator.md` |

Every entry is previewed and saved only after its author presses Simpan.
Goods received and customer registration are open to active Admin /
Karyawan (migrations 0011, 0012); the Owner is told of each of their saves.
The supplier list (`supplier`, migration 0013,
`docs/business/daftar_supplier.md`), with renaming and merging (migration
0014), is active too. The
work plan for the next features is `docs/business/rencana_pengembangan.md`.

## Project Structure

```text
config/         JSON schemas (request context, manifest, events)
core/
    adapters/           Telegram, web, PostgreSQL, AI readers
    aios_core/          AIOS Core (Core Platform)
    app/                business features (one module per feature)
    brain/              Brain boundary
    domain/             domain types
    event/              Event Engine
    ingestion/          universal ingestion
    inventory_posting/
    material_receipts/
    mission/            Mission Control
    pipeline/
    registry/
    storage/
deploy/         systemd service and web (Traefik) files
docker/
docs/           architecture, roadmap, business features, operations
migrations/     PostgreSQL migrations (up and down)
scripts/        admin and operations scripts
tests/          unit tests
```

## Not Yet Verified / Later Stage

The Intelligence roadmap phase (general reasoning, model selection, knowledge
retrieval), Chief of Staff, Advisor beyond short business advice, autonomous
workflows, business-management automation, n8n orchestration,
Hermes/OpenClaw, brokers/queues, and generalized retry, deduplication, or
compensation are not current verified capabilities. The AI used in production (Claude
and a local Ollama model) only reads photos and turns plain sentences into the
existing commands; the Specialist Router and choice memory are bounded
business features listed above, not the Intelligence stage.

Next business work follows `docs/business/rencana_pengembangan.md`.

## Roadmap Status

The Core Platform milestone is `COMPLETED — VERIFIED — ACCEPTED` (Stage
10.6.1 final closure, `docs/core-platform/stage-10.6.1-final-closure/`).
This does not mean the full AIOS product or all roadmap phases are complete.
Intelligence is the next roadmap candidate and is not active; it needs its
own evaluation and Project Owner approval. Business features proceed under
`docs/business/rencana_pengembangan.md`.
