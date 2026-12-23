# Changelog

## Unreleased

Everything below is installed in production but not yet released under a new `VERSION` (still 0.2.0; a version
change needs the Owner's approval, Governance Decision 005). Newest first. Plan and test records:
`docs/business/rencana_pengembangan.md`; the map of what is done: `docs/business/peta_aios.md`.

Added (2026-12-16 to 2026-12-22)

- Fill a form field by voice I3-b (installed 2026-12-23, PR #597, test passed, no migration; `docs/business/perintah_suara.md`): a small 🎤
  beside each written field of the web's forms; the heard words only fill that field (Owner and Admin, local
  Whisper, nothing runs or is saved until the form's button). Number fields get none.
- Picture for a draft KT4-d (installed 2026-12-23, PR #595, no migration; `docs/business/pembuat_konten.md`): a photo sent with
  `gambar D-n` makes the picture for content draft D-n (and is kept as the product's photo); 🖼️ under a draft
  without a product photo now says so; the draft footer mentions 📤 Kirim ke Buffer.
- Content table on the web: a Gambar column (the picture 📤 sends) and, right of Dipakai, 📄 Buka and
  📤 Kirim ke Buffer per draft (typed as `kirim konten D-3 ke buffer`, also in the chat).
- AIOS Media plan (docs only, `docs/business/media_youtube.md`): the Owner's YouTube project outside the business
  (2 long-video channels, education and stories, Indonesian; long videos cut into clips for other networks) is
  recorded as a plan MD1–MD7, not yet approved to build.
- Automatic posting KT4 (installed 2026-12-23, PR #593, test passed, no migration; `docs/business/pembuat_konten.md`): with a Buffer key on the
  server, Instagram, Facebook and TikTok drafts get 📤 Kirim ke Buffer, which puts the draft's text and picture in
  the Buffer queue of the connected accounts and marks the draft used.
- Business voice CR5 (installed 2026-12-23, PR #592, no migration; `docs/business/creative_agent.md`): the Owner sets a greeting,
  slogan, writing traits, fixed hashtags and words to avoid on 🧭 Arahan Owner; content drafts and campaign plans
  follow it, and the fixed hashtags are always put in drafts. CR4 (AI scene pictures) postponed by the Owner.
- Catalog AS5 follow-up (installed 2026-12-22, PR #590, no migration): every finished product in 🏷️ Produk is in the catalog at
  once (sheets are left out for now); a general catalog photo sent on the 🗂️ Katalog page is used for products
  without their own photo; website cards and social media pictures are made automatically in the blue style.
- Product catalog AS5 (installed 2026-12-22, PR #589; migration 0044, `docs/business/aset_digital.md`): the web page 🗂️ Katalog
  (Owner and Admin) shows a website card per product (photo, name, size, price) with a PDF to download, and makes
  social media pictures (photo, size P x L x T and supporting lines proposed by the content writers, no name or
  price) through `katalog <produk>` in 💬 Ketik. Web pages may now show their own images (img-src 'self').
- Knowledge summaries DK4 (installed, Owner test passed; migration 0043, `docs/business/baca_dokumen.md`): a Word, PDF or text
  file kept in 📚 Pengetahuan is summarized whole by the local AI in the background (part groups, then together);
  the summary is kept, so `ringkas P-n` answers at once and `pengetahuan P-n` shows it. Excel/CSV and older files
  on `ringkas P-n`. Nothing is sent to Claude.
- Technical questions CT5 (installed, Owner test passed; `docs/business/cto.md`, no migration, no flag): the Owner's questions
  about the server in 💬 Ketik are answered by the local AI from the health check's summary, shown below the
  answer. Nothing is changed and no command is written.
- Security updates CT4 (installed, Owner test passed; `docs/business/cto.md`, no migration, no flag): the health check counts
  the server's pending package updates (security ones apart) from a simulation; 🛠️ Teknis and the Monday report
  show them, and the Owner installs them with the CT4-u box. Nothing is installed from AIOS.
- Business analysis L1-e and L1-f (installed, Owner test passed; `docs/business/analisa_usaha.md`, no migration, no flag): the
  monthly advice also reads the patterns (local AI only); next month's draft PO per factory from the estimate, which
  only fills the chat box: a PO is saved when the Owner presses Simpan on the usual preview.
- Business analysis L1 (installed, Owner test passed; L1-a to L1-d buttons on top, cards side by side, month tables across, empty parts in one card; `docs/business/analisa_usaha.md`, no migration, no flag): an Owner-only web
  page 🔎 Analisa usaha with its Excel file: POs per month and per material, customers (regular / getting quiet)
  and factories, next month's estimate (average of three months), material price changes and business money per
  month. Computed by code from saved data; parts without data are shown empty with the reason.
- Video reader I6 (installed, on, Owner test passed; `docs/business/baca_video.md`, no migration, flag AIOS_VIDEO_ENABLED): a video
  file's spoken words are written on this server (Whisper) and summarized by the local AI only, then ✅ saved to
  📚 Pengetahuan or 🗑️ dropped; in the background, one video at a time, up to 30 minutes / 150 MB. The web reads
  multipart uploads by boundary (no line-by-line parse of large files).
- Nota PDF letterhead N3 done (business name and address typed by the Owner on the server; no code change).
- Decision Engine O10 (installed and tested by the Owner; menu symbol 📜; AIOS map at 90%; `docs/business/aturan_aios.md`, no migration, no flag): one rule book
  for what AIOS does on an AI's suggestion (look at once; a change only for the Owner with Jalankan first;
  never delete, unknown commands, or money and knowledge to an outside AI), used by the Specialist Router and
  the Otak, with the Owner's web page 📜 Aturan AIOS and today's counts. An Admin no longer gets Jalankan
  from the Otak for a change.
- Advisor O12 (Owner test passed; the local AI now reads two shorter knowledge parts, to answer sooner; `docs/business/advisor.md`, no migration, no flag): the Owner's general
  questions are discussed instead of "not available yet", a decision being weighed is answered as choices,
  gains, risks, advice and first step, and advice reads the matching 📚 Pengetahuan parts (local AI only),
  naming them.
- Link reader I5 (Owner test passed; only the knowledge and the link are kept, without sources' names, promotion or
  comments; `docs/business/baca_link.md`, no migration, flags `AIOS_LINK_ENABLED` and
  `AIOS_LINK_CLAUDE_ENABLED`): `baca <link>` reads a public web page or a YouTube video's text on the server,
  Claude summarizes it (the page's text only, never business data) with the local AI as fallback, and the Owner
  keeps it in 📚 Pengetahuan with ✅. Private, keyed, IP and internal links are refused; page text is data.
- Planner O9 (installed; the amount may follow the product name and carry a unit (20kd, 16 ikat), part of the name is enough; `docs/business/perencana.md`, no migration): `rencana`, `rencana P-12` and
  `rencana 500 <product>` give ordered steps computed by code from the records: finished goods to produce,
  materials from the product recipes against stock plus what open POs still bring, what to buy from the usual
  supplier, then production and sending. Read only; Owner and Admin; menu 🧾 Penjualan → 🗺️ Rencana pesanan.
- Voice commands I3 (Owner test passed; `docs/business/perintah_suara.md`, no migration, packages
  `requirements-voice.txt`, flag `AIOS_VOICE_ENABLED=1`): web 🎤 Rekam suara under every typing box, a sound
  file through 📎, or a Telegram voice message from the Owner or an Admin is turned into text on this server
  (Whisper small, CPU, never an outside AI) and runs as the same sentence typed; answers stay written.
- Excel/CSV DK3-c (Owner test passed): a table without a size or sheet column is refused as a product list (a
  delivery note is pointed to 🚚 Barang masuk), and Total/Jumlah rows are never items.
- Photo readers DK3-b: the product-list and sales-note reading instructions no longer hold
  example product or customer names, which the local AI copied when it could not read a photo; it is told to
  return nothing rather than invent rows; a PO, delivery-note or sales-note photo sent as a product list gets
  a pointer to its own page.
- Excel/CSV into records DK3 ( `docs/business/baca_dokumen.md`, no migration): an `.xlsx` or
  `.csv` captioned `baca produk`, `catat po` or `impor bank` (web: 🏷️ Daftar produk, 📝 PO, 🏦 Mutasi bank choices)
  is read by code on this server, never by an AI, into the same preview as a photo or PDF, saved only with
  ✅ Simpan. Columns are recognised by their names; one PO and one month of bank mutation per file; a mutation
  whose balances do not add up is refused like a PDF e-Statement.
- 📚 Pengetahuan DK2-c: `tanya : …`, `tanya ringkas P-1`, `ringkas P-1` and `isi P-1` reach
  Pengetahuan instead of the Penasihat usaha (which answered from business records).
- 📚 Pengetahuan DK2-b: a question about a whole file ("apa isi utama berkas ini?", "ringkas")
  reads the newest file from its start and `tanya: ringkas P-n` reads file P-n, instead of searching for those
  words; Word text inside form fields (content controls) is read; a scanned PDF gets a plain message.
- Read Word/Excel and 📚 Pengetahuan DK1–DK2 (Owner test passed; `docs/business/baca_dokumen.md`, migration 0042,
  grants `scripts/admin/knowledge_runtime_role.sql`): web 📎 Kirim berkas also takes `.docx`, `.xlsx`, `.csv` and
  text with a "📚 Simpan ke Pengetahuan" choice (PDF too); Telegram caption `simpan pengetahuan [judul]`; code reads
  the file without a new package and stores it in parts (P-n) with a word index; `tanya: …` is answered by the
  local AI only from the matching parts, always with sources (search excerpts without local AI); `pengetahuan`,
  `pengetahuan P-n`, `sembunyikan pengetahuan P-n` (hidden, never deleted); web 📚 Pengetahuan; Owner only.
  File content never goes to Claude.
- CTO CT1–CT3 (`docs/business/cto.md`, `docs/operations/monitoring.md`): the health check also
  writes a technical summary without secrets (`/opt/aios/data/status/teknis.json`: service, database, local AI,
  background model, backup, last restore test, disk, memory, uptime, reboot needed, code version, migrations and
  grants not yet applied, error counts and kinds from the bot log, features on/off, advice); web 🛠️ Teknis
  (Owner, read only) and a "⚠️ Teknis" line on the Ringkasan when something is red; a weekly technical report on
  Monday from 07:00; `aios_health_check.py --pasang` answers PASANG OK or lists what is missing after a deploy;
  the restore test records its date and result. No migration, no new package, no extra rights for the bot.
- Creative Agent CR1–CR3 (`docs/business/creative_agent.md`, migration 0041, grants
  `scripts/admin/campaign_plans_runtime_role.sql`): web 🏷️ Produk → 🎨 Kampanye and
  `buat kampanye [bulan ini|bulan depan|minggu ini|minggu depan] [catatan: …]`; code picks the products (as the
  Monday ideas) and the moments (twin dates, Harbolnas, year end, school year, Ramadan and Lebaran by estimate);
  the best Claude model (local AI as fallback) plans per week: product, channel, theme, opening line, visual
  idea; never a name, price or stock figure to the AI; 📣 and 🖼️ buttons per item run Pembuat Konten and
  Pembuat Gambar (white background); `ide video <produk>` (CR2); on Mondays this week's plan replaces the
  content ideas (CR3). Fixes the 🖼️ Buat gambar button under a draft (the draft's product was not read)
- Digital Asset Generator AS4 (no migration): `latar putih` (web: Latar belakang Putih) cuts
  the product out of its background on this server's processor with the ISNet model (checked by SHA-256, two
  threads, about two seconds a photo), puts it on white and trims to its edges; the original photo is kept as
  it came; without the package or model the picture keeps its background and says so. New packages: numpy,
  onnxruntime
- Digital Asset Generator AS1–AS3 (`docs/business/aset_digital.md`, migration 0040, grants
  `scripts/admin/product_images_runtime_role.sql`): web 🏷️ Produk → 🖼️ Gambar and
  `gambar <produk> [polos|bingkai|label] [tulisan: …]` with a product photo make a square (1080×1080) and a tall
  (1080×1920, Story/Reels/TikTok/YouTube Shorts) picture in white and dark blue on this server (Pillow, no AI);
  words from AIOS data ("Kardus ukuran …", "Ready stock"), never a price or the product name; the original
  photo kept first; 🖼️ Buat gambar under each content draft; `gambar` lists, `gambar G-n` sends again. Content
  drafts no longer name the product (Owner: "cukup kardus + ukuran") and YouTube means Shorts
- Pembuat Konten KT3: web 📣 Konten lists the drafts as a searchable table with Excel; a ✅ Tandai sudah dipakai
  button under each draft (`pakai konten D-n`), `cari konten <kata>`; Monday ideas skip products posted in the
  last 14 days; no migration
- Pembuat Konten KT2: on Mondays the morning recap adds up to five content ideas for the week, chosen by code
  (best sellers of 30 days, most stock ready, never drafted; a product drafted in the last 7 days is skipped),
  each with the `buat konten … untuk …` command; no AI, no numbers; no migration
- Pembuat Konten KT1 (`docs/business/pembuat_konten.md`, migration 0039, grants
  `scripts/admin/content_drafts_runtime_role.sql`): web 🏷️ Produk → 📣 Konten and `buat konten <produk> untuk
  <instagram|facebook|tiktok|youtube>`; the best Claude model writes short and long text and hashtags (TikTok
  and YouTube also a title and a video script), the local AI when Claude does not answer; only name, size and
  "ready" go to the AI, never a price; lines with a price, phone or account are cut; drafts kept (`konten`,
  `konten D-n`); Owner and Admin; AIOS never posts
- Blueprint kept as the Owner's own text (BP1, `docs/business/kesesuaian_blueprint.md`): a test pins
  `docs/AIOS_ARCHITECTURE_v1.md` by its SHA-256 fingerprint; differences decided by the Owner (the web as main
  interface) are recorded in the comparison page, not in the Blueprint. Roadmap v1.4, status only
- Chief of Staff (CS1–CS3, `docs/business/peta_aios.md`, no migration, no AI): the map of every Blueprint v1 and
  Roadmap part, read from the document; web 🗺️ Peta AIOS and one line on 🏠 Ringkasan (Owner only) with the
  percent done towards the Owner's 90% mark; status `nanti` shown but not counted; on Mondays the morning recap
  adds the map's lines
- Web forms (`docs/business/web.md`): 🏦 Utang as three fill-in forms (K6b); 👛 Dompet ➕ Tambah as a form
  (K6c); clearer product forms with notes, examples and name lists (S2); Produksi and Beli jadi list every
  product (S1)
- Saran bulanan (K5b, `docs/business/keuangan.md` "K5", migration 0038, grants
  `scripts/admin/advice_reports_runtime_role.sql`): from the 1st, 08:30 WIB, the past month's advice is made by
  the local AI from figures computed by code, stored once, sent to the Owner on Telegram and shown on the web
  📈 Saran bulanan; `buat saran bulanan` makes it now; Owner only; only advice, nothing changes
- Penasihat keuangan (K5a): the Owner's money questions in 💬 Ketik are answered by the local AI only, from
  facts computed by code (three months of profit, largest costs, balance and months of cover, debts, piutang)
- Utang supplier dan pinjaman bank (K6, migration 0037): a loan recorded once, `bayar angsuran` splits principal
  and interest (an estimate); supplier debts with due dates; reminders in Kerja hari ini; the balance sheet
  includes them; web 🏦 Utang (Owner only); the word "bank" replaces the bank's name in app texts
- K2 neraca (harta, utang, modal hari ini) on the web ⚖️ Neraca; K3 cards Saldo dompet and Modal on 🏠 Ringkasan
  (Owner)
- Arahan Owner (Ingatan M4, `docs/business/arahan_owner.md`): the Owner's standing rules, read from the document
  by every agent that asks an AI; web 🧭 Arahan Owner
- Kategori biasa (M3c): the usual category is suggested for uncategorized bank entries
- Pengarah (R1e-3): 📋 Kerja hari ini on 🏠 Ringkasan, from the records
- Penasihat usaha (R1e-2): advice questions answered from the records' figures, local AI only
- Ingatan "biasanya" (R1e-1): the usual supplier per material and payment method per customer
- Web AIOS (W1–W10, `docs/business/web.md`, migration 0036): sign-in with user name and password, side menu,
  summary, tables with search, column forms for every bot form, change and delete with confirmation, photo and
  PDF upload, people and access (Owner), 📊 Grafik, 📥 Unduh Excel, phone layout, 🕘 Riwayat; Telegram now sends
  reports only (Owner 2026-12-18)
- Pengenal jenis foto on the web (Q1d) and a question with buttons for an unreadable file without caption (Q1e)
- Menu Lihat / Tambah / Ubah / Hapus for every menu (M1b, migrations 0033–0035): deleting is a cancellation
  with a trace; finance entries, wallets and order payments can be cancelled; buttons that only pointed to
  another menu are hidden (M1b-5)
- Hapus pelanggan (migration 0032): Owner only, only a customer without orders; Ubah pelanggan picks the
  customer with buttons
- Forms: empty forms for produksi, beli jadi, biaya, batas stok and ubah tanggal; forms filled from the product
  list with similar-name suggestions; one stock form for production and bought-in goods
- Specialist Router (R1b, `docs/business/orkestrator.md`): one door for text, photos and bank files, choosing the
  agent itself; Owner and Admins; business advice answered; amounts shown to the Owner but money sentences stay
  on the local AI; a server test command without Telegram; help per finance command

Added (2026-12-11 to 2026-12-16)

- Bukti transfer: memori pilihan for names (`docs/business/keuangan.md`, the same `choice_memories` table and
  `ingatan` / `lupa` commands, no new migration): a remembered sender (pelanggan) or recipient (supplier) is shown
  first as "Saya ingat: <nama> adalah pelanggan. Pakai ini?" with [Ya] / [Ubah]; after a transfer is recorded as
  an order payment, penjualan or bahan baku, the Owner is asked to remember the name, stored only after Ya; only
  the name is kept, never the amount, account or address
- Memori pilihan M2b–M2d (`docs/business/memori_pilihan_pemasangan.md`, migration 0031, grants
  `scripts/admin/choice_memory_runtime_role.sql`, on with barang masuk): the bot remembers a spelling or name the
  Owner chose ("Batlle EF" read as "Battle EF"; kinds ejaan, supplier, pelanggan, bahan) only after the Owner
  presses Ya, offered after the Owner corrects a photo reading or typed as `ingat <kata> = <arti>`; before a
  surat jalan, nota or PO reading becomes a preview, remembered words are shown with [Ya] / [Ubah]; `ingatan`
  lists (Owner and Admins), `lupa <kata>` removes (Owner); money amounts, account numbers, addresses and phone
  numbers are never kept (refused by the bot and by the database); the runtime role may only add, count and
  remove, and the bot refuses to run with more
- Maksud Anda untuk foto tanpa keterangan (rencana Q2, `docs/business/rekomendasi_tindakan.md`, no migration, with
  the pengenal jenis foto): after Ya or a chosen kind, a surat jalan (`barang masuk`) or PO (`catat po`) is shown
  as "🧠 Maksud Anda" with [Jalankan] / [Batal]; a nota asks Pesanan (`baca nota`) or Nota tunai (`jual
  langsung`) with at most 4 buttons, Batal included; bukti transfer and mutasi bank get no [Jalankan] and keep
  their path; buttons last 10 minutes, are used once, only for the sender, and the role is checked again on
  press; [Jalankan] sends the photo down the existing caption path, so no command changes
- Bukti transfer: captions `pemasukan` / `pengeluaran` fix the direction (Owner 2026-12-14); a possible double
  (same direction, amount and date in finance entries, order payments, or a photo still waiting) is shown as
  "Mungkin dobel" and never gets a one-tap Ya
- Pengenal jenis foto Q1a–Q1c (`docs/business/pengenal_jenis_foto.md`, no migration, off unless
  `AIOS_PHOTO_CLASSIFIER_ENABLED=1`): a photo without a caption from the Owner or an active member is looked at
  by the LOCAL AI only (`qwen3.5:4b` by default, `AIOS_PHOTO_CLASSIFIER_MODEL`); the guess (surat jalan, nota,
  PO, bukti transfer, mutasi bank) comes with [Ya] / [Ubah] / [Batal], unsure answers become a question with
  choices; Ya sends the photo to the existing reader as if captioned; a bank statement photo is never read.
  The Ollama photo reader takes optional `max_side`, `think` and `keep_alive` (defaults unchanged)
- Bukti transfer dari foto (`docs/business/keuangan.md`, no migration, on with keuangan): a photo captioned
  `bukti transfer` (or a reply to a photo) is read by the LOCAL AI only (Ollama; never Claude or AI Router);
  the bot recommends pemasukan (payment of a matched customer's open order) or pengeluaran (bahan baku for a
  matched supplier) with [Ya] / [Ubah] / [Batal], and asks with choices when nothing matches; a press runs the
  existing `masuk` / `keluar` / `bayar P-…` command; nothing is saved before a press; Owner and Admins only;
  optional `AIOS_FINANCE_OWN_NAMES` in runtime.env
- Baca produk (`docs/business/baca_produk.md`, no migration, on with produk and photo reading, Owner 2026-12-14): a
  photo of a handwritten product list captioned `baca produk` (or a reply to a photo) is read by the same photo
  readers; one row becomes one product (name, box size, sheet and out); each sheet is matched by AIOS to one
  sheet in stock (size either way round, category and grammage when written); the preview marks each row ✅ or ⚠️
  with the reason (sheet not in stock, several sheets of that size, size with a comma, no sheet on the row, out
  unreadable, product already there) and sends the ⚠️ rows as forms to complete; [Simpan] / [Batal] (15 minutes,
  once) saves only the ✅ rows, never changes an existing product; Owner and Admins only
- Otak Admin usaha (`docs/business/otak_admin.md`, no migration, off unless `AIOS_BRAIN_ENABLED=1`): a sentence
  no command understood is turned by a local model (Qwen3.5 4B on the existing Ollama container) into one known
  Admin usaha command, checked by AIOS; a command that only reads runs at once and is named, one that changes
  data waits for [Jalankan] / [Batal] (10 minutes, once, the same person); Owner and Admins only; `status` shows
  `Otak`
- Claude through the Anthropic API (Owner 2026-12-11, Claude Haiku 5.5), off unless `AIOS_ANTHROPIC_API_KEY` is
  set: the Otak asks Claude first and the local model when Claude does not answer; photos (delivery notes, POs,
  sales notas) are read by Claude in the place of AI Router, the local AI still the fallback, with the same daily
  cap and Owner alerts; the sentence or photo leaves the server, the database does not. New dependency `anthropic`
  (official SDK) in `requirements.txt`
- Keuangan now business only (Owner 2026-12-11): wallets are usaha or campuran, categories are usaha only;
  personal wallets and categories removed from the code; the personal-finance step K4 is dropped from the plan
- Keuangan K1-a (`docs/business/keuangan.md`, migration 0028, on with goods receipt): wallets (usaha or
  campuran) with an opening balance; `masuk`, `keluar`, `pindah` with amounts such as 850rb / 1,5jt, a category
  read from the note (usaha), `catatan uang` and `batal uang K-<n>` (add-only, cancel only); balances
  worked out when read, sales payments (tunai / transfer) going to the wallet chosen for each method; Owner and
  Admins, Admins business wallets only; `status` shows `Keuangan`. Money talk sent to the Otak goes to the local
  model only, never to Claude
- Keuangan K1-b (`docs/business/keuangan.md`, migration 0029, Owner only): BCA e-Statement PDFs (`impor bca`, then
  the PDFs within 30 minutes, or a PDF captioned `impor bca`) read on the server, never stored or sent to an AI;
  text PDFs read with `pypdf`, scanned PDFs with Tesseract OCR (pages rendered in memory and removed); nothing is
  saved unless the statement adds up (row balances, CR / DB totals and counts, opening + in − out = closing; the
  difference and first wrong row are shown); every line recorded as it is; a preview per month with categories
  (bank fees, listrik, suppliers → bahan baku, customers → penjualan) and [Simpan] / [Batal]; the first one
  creates the mixed wallet BCA from the January opening balance; one live import per wallet and month,
  `daftar impor`, `batal impor 01-2026`. New dependency `pypdf`; optional system packages `tesseract-ocr`,
  `poppler-utils`

## 0.2.0 — 2026-12-11 (AIOS v1 – Admin usaha)

The business admin work in production since 2026-12-05, closed as AIOS v1 – Admin usaha
(`docs/business/rencana_pengembangan.md`); version approved by the Owner. Other specialists, the Brain,
Intelligence, Interfaces and External Integrations are not part of this release.

Added

- Small fixes from the P-0001 test (Owner: before v1 is closed): an unreadable day answers with the whole command
  to send in one message; brackets around a whole customer value (copied from the sample text) are left out; a
  day read from a nota photo more than 30 days from today is warned about
- Material usage report (`docs/business/pemakaian_bahan.md`, no migration): `pemakaian` (this month) or
  `pemakaian 11-2026`, Owner and Admins; per material, what the sisa bahan counts of that month recorded as used;
  counts above the system stock are listed apart to be checked; on with sisa bahan
- Sales nota as a PDF (`docs/business/nota_pdf.md`, no migration): `nota pdf P-1` (also `cetak P-1`, `invoice P-1`)
  sends the Owner or an Admin an A5 nota with the customer's name, town and address, the lines in the units
  written, the total and, once paid, Dibayar and LUNAS or Sisa; tempo and the due day are not printed (Owner
  decision 2026-12-10); an optional letterhead from `AIOS_BUSINESS_NAME` and `AIOS_BUSINESS_ADDRESS`; written with
  the standard library only
- Sales report and receivables (`docs/business/laporan_penjualan.md`, no migration): `laporan penjualan` (this
  month, `11-2026`, `bulan lalu`, or two days) with sales by order day, money in by payment day, goods handed over,
  per customer and per product, the change from the month before and receivables now; for the Owner only,
  profit from the estimated HPP (products without a complete HPP are named, not guessed); `piutang` per customer,
  past due first; the morning recap adds orders and payments recorded and bills past due or due within 3 days
- Changing customer data and sales days (`docs/business/ubah_pelanggan_tanggal.md`, migration 0027): `pelanggan`,
  `ubah pelanggan <nama>` (the data comes back as a form; the form sent changes it, Owner / Admin), a day on
  `nota P-1 kirim 15-06-2026` and `bayar P-1 <jumlah> transfer 15-06-2026`, and `ubah tanggal P-1 / N-1 /
  bayar P-1 <tanggal>`; a note keeps its own day; every change is logged in `sales_changes`; a day after today
  or before the order is warned about
- Reading a photo of a handwritten sales nota (`docs/business/baca_nota_penjualan.md`): caption `baca nota`,
  `pesanan` or `jual langsung` (or reply to a photo with it); the same readers as delivery notes; the reading
  becomes the order form and a preview with Simpan / Batal (15 minutes, once); warnings when a row or the
  total written differs from the computed one, for a product name matched to the closest product, and a
  customer told apart by the town on the nota; nothing saved without Simpan
- Units for finished products (`docs/business/satuan_barang.md`, migration 0026): amounts in pcs, kodi (20
  pieces) or ikat/coli (`16 coli`, using the product's `Isi ikat`, or `16 coli isi 40`) in orders, notes,
  production, ready-made purchases and `update stok`; a price goes with the unit written (`40 kodi; 30.000`), and
  a product's sale or buy price may be per kodi or per ikat; HPP and profit stay per piece
- Sales orders (`docs/business/penjualan.md`, migration 0025): `Pesanan:` and `Jual langsung:` forms for
  registered customers (price from the product, changeable per line), sales notes `nota P-1 ambil|kirim` (whole
  or partial) that take finished-product stock, `bayar P-1 <jumlah>` (Owner / Admin), `pesanan`, `pesanan P-1`,
  `pesanan <pelanggan>`, `batal pesanan P-1`; warnings for the Rp20 juta per-customer limit, a tempo over 60
  days, late bills, stock below zero and overpayment
- Finished-goods stock (`docs/business/stok_barang.md`, migration 0024):
  - `produksi <produk> <jumlah>` and `beli jadi <produk> <jumlah> harga <harga>`
    add stock. A purchase price becomes the product's buy price.
  - `stok barang` lists the stock per product.
  - `update stok` counts products and materials in one form, saved together
    on Simpan.
  - The Owner, Admins and Karyawan record; the Owner is told.
- Estimated HPP for the Owner only (`biaya`, `hpp`, `docs/business/hpp.md`,
  migration 0023): materials at their last PO or delivery-note price, daily
  wages divided by the pieces made a day, monthly costs (electricity) over
  20 working days; products record joining (lem / stitching / langsung), a
  ready-made buy price compared with making it, and the work lines; profit
  is hidden while a material price is missing
- Products and recipes (`produk`, form `Produk:`, `hapus produk`) for the
  Owner / Admin: size, sale price and the materials one piece uses, a sheet
  with its out (1 or 2 pieces per sheet) and anything else per piece;
  everyone with goods receipt sees them, the sale price only the Owner /
  Admin (`docs/business/produk_resep.md`, migration 0022)
- `ekspor` sends one workbook like the Owner's purchase file: Rekap, PO, EF,
  SF, Dokumen DP, Barang masuk, Stok, Riwayat PO and Rekap bulan, with live
  formulas (value, remaining, DP 50%, totals) that carry cached values; one
  sheet alone with `ekspor po`, `ekspor barang masuk`, `ekspor stok` and
  `ekspor harga`
- Customer registration via Telegram form (Owner only)
- Goods received (`barang masuk`) with stock, prices, colly and `stok`
- Delivery-note photo reading on a local Ollama model; images sent as files
  are read too
- Faster delivery-note photo reading through Hostinger AI Router
  (`claude-haiku-5.5`, one attempt, 30 photos a day), falling back
  automatically to the local Ollama model when credit runs out or the router
  fails; the Owner is told once a day
- Form mistakes name the item and the colly arithmetic; the duplicate
  warning checks the delivery-note number across all suppliers; a missing
  number shows as "-"
- Reminders for unclear text in delivery-note photos, and preview warnings
  for a new sheet whose size is written the other way round or whose
  grammage differs from a known sheet of the same size
- Nightly backup of database, documents and runtime config
- Simple Telegram monitoring of the bot, database, photo reader, backup and disk
- Admin / Karyawan registration (`daftar`, `pengguna`), Owner-managed
  (`docs/business/sistem_peran.md`, migration 0010)

- Goods receipt for active Admin / Karyawan, with a notice to the Owner on
  every save (migration 0011)
- Customer registration for active Admin / Karyawan, with a notice to the
  Owner on every save (migration 0012)
- Supplier list (`supplier`): spellings of one supplier count once; new
  names are added by the Owner / Admin, or asked of them with buttons
  (`docs/business/daftar_supplier.md`, migration 0013)
- Supplier rename and merge for the Owner / Admin, with history
  (migration 0014); ✏️ / 🔗 buttons on the supplier list
- Telegram polling connection problems logged as one counted line
- Stock update from counted leftovers (`sisa bahan`): usage and surplus
  recorded, the Owner told of reports by Admin / Karyawan
  (`docs/business/sisa_bahan.md`, migration 0015)
- Warnings in the goods-receipt preview: duplicate delivery note, price more
  than 20% from the last price, quantity over 3× the largest before
- Delivery-note cancelling (`koreksi barang masuk`) for the Owner / Admin:
  stock goes back, the note is kept as history, then recorded again
  (`docs/business/koreksi_stok.md`, migration 0016)
- Daily recap to the Owner at 08:00 WIB: yesterday's goods received with
  what needs checking, cancellations, sisa bahan and new customers
  (`docs/business/rekap_harian.md`, `aios-recap.timer`)
- Purchase report (`laporan pembelian`, `laporan pembelian 11-2026`) for the
  Owner / Admin: a month's delivery notes per supplier and per material,
  reversed sheet sizes counted once, lines without a price named, change
  from last month (`docs/business/laporan_pembelian.md`; no migration)
- Old POs marked as received in full (`scripts/admin/close_old_purchase_orders.py`,
  migration 0020): every live PO up to a date the Owner gives is closed, so
  8d will not match new delivery notes to it; prices and history unchanged
- Goods receipt: a 🔁 Ganti PO button picks another PO, or none, per sheet; a sheet
  without a price on the note takes its PO line's price (preview, price list and
  purchase report follow it); a note price that differs from the PO is a warning
- Review fixes for Ganti PO and uniform names: one sheet written both ways in a
  new note gets one name; long written names no longer make a valid form too
  large; PO buttons use the whole PO number; more sheets than fit on the
  buttons get a "Lembaran berikutnya" button
- The preview shows at most 40 characters of a written sheet name, counted
  after escaping, so 20 long names always fit one Telegram message (the whole
  text is kept)
- Sheets are stored under one name: "Sheet E Flute 700x565 ..." and a size written
  the other way round go to the sheet already in stock, else to "SH EF 700x565 ...";
  the preview shows what was written
- Delivery notes matched to purchase orders: each sheet goes to the oldest open
  PO of the same supplier, size (either way round) and grammage, shown in the
  preview; up to 200 sheets short or any amount over counts as complete; a
  sheet without a PO is saved with a warning; `sisa po` lists POs still
  waiting for goods (`docs/business/laporan_pembelian.md` 8d, migration 0021)
- Import of the Owner's old PO workbook (`scripts/admin/import_purchase_orders_excel.py`):
  one PO per photo with its DP, dry run first, never twice, a PO already
  typed in Telegram skipped; the workbook stays off the repository
- PO correction (`koreksi po`) for the Owner / Admin: a wrong PO is cancelled
  and kept as history; it no longer counts for prices (migration 0019).
  Clearer PO preview, saved reply and price list
- Purchase orders from a photo (`catat po`) for the Owner / Admin: category,
  size, grammage, quantity, price per sheet and the DP asked for; warnings for
  a DP that is not 50%, missing prices, price changes and a second PO that day;
  `harga` lists the prices per supplier (`docs/business/laporan_pembelian.md`
  8b, migration 0018)
- Excel export (`ekspor`, `ekspor 11-2026`) for the Owner / Admin: a month's
  goods received, one row per line, cancelled notes marked, and the stock;
  written with the standard library (`docs/business/ekspor_excel.md`)
- Price history (`harga`, `harga <bahan>`) for the Owner / Admin: last price
  per material, and a material's prices from note to note with the change
  (`docs/business/riwayat_harga.md`; no migration)
- Low-stock warnings (`batas stok`): the Owner / Admin set a minimum per
  material; `stok`, saved sisa bahan and the daily recap name materials at
  or below it (`docs/business/stok_menipis.md`, migration 0017)

## 0.1.0-alpha

Initial Production Alpha

Added

- Telegram Adapter
- Mission Control
- Universal Ingestion
- Storage Engine
- Metadata Engine
- Automatic Document Manifest
- systemd Integration

## Current Capability-Claims Reconciliation — 2026-08-22

The `0.1.0-alpha` entries above are preserved as historical records of
component presence and development status at that time. They are not evidence
that the full AIOS product, every listed component, or all production behavior
was then complete or is currently production-ready.

Accepted Stage 5–9 verification later established the bounded Registry, Event
Engine, AIOS Core, ingestion, lifecycle, failure-preservation, and operational
foundation claims. Component and integration evidence remains distinct from
production verification: Stage 8 lifecycle evidence was primarily bounded
test/integration verification, while Stage 9 accepted the systemd-managed
production process, single Telegram poller, reboot activation, runtime/source
separation, and security/exclusion boundaries.

The authoritative systemd service artifact and production verification were
accepted later under Stage 9; the historical `systemd Integration` entry does
not backdate that evidence to the alpha record.

Brain, Intelligence/LLM, Memory, Specialist routing, autonomous workflows, and
business-management capabilities remain later-stage or unverified unless
separately implemented and accepted.
