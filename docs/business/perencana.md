# 🗺️ Perencana: Rencana pesanan (O9)

Bagian Blueprint: AIOS Brain, **Planner**. Peta AIOS: **O9**. Pengarah (R1e-3) menjawab "apa yang perlu
dikerjakan hari ini". Perencana menjawab "langkah apa saja untuk menyelesaikan tujuan ini": menyiapkan
pesanan, dari barang jadi sampai bahan yang harus dibeli.

## Cara pakai

| Ketik atau ucapkan (🎤) | Hasil |
|---|---|
| `rencana` | Rencana semua pesanan yang belum dikirim |
| `rencana P-12` | Rencana satu pesanan |
| `rencana 500 Produk Uji A`, `rencana Produk Uji A 500`, `rencana 20kd Produk Uji A`, `rencana Produk Uji A 16 ikat` (satuan kodi, ikat, pcs seperti di pesanan) | Bila ada pesanan baru sebanyak itu, dihitung bersama pesanan yang belum dikirim. Nama produk boleh sebagian; bila cocok dengan beberapa produk, pilihannya ditampilkan |
| Kalimat biasa, mis. "apa yang harus disiapkan untuk pesanan minggu ini?" | Otak memilih `rencana` |

Di menu: 🧾 Penjualan → **🗺️ Rencana pesanan** → 📋 Lihat (web dan Telegram).

Hasilnya empat langkah berurutan:

1. **Barang jadi**: sisa pesanan yang belum dikirim dibandingkan stok barang jadi, lalu jumlah yang harus
   diproduksi.
2. **Bahan**: kebutuhan bahan untuk produksi itu dari resep produk (1/out lembar per pcs, atau jumlah per pcs),
   dibandingkan stok bahan **ditambah barang yang masih akan datang dari PO** (sisa po). Hasilnya cukup ✅ atau
   kurang ⚠️, dengan supplier yang biasanya mengirim bahan itu (Ingatan M3).
3. **Beli**: daftar bahan yang kurang dan ke siapa, lalu perintah `catat po`.
4. **Produksi dan kirim**: `produksi`, lalu `nota P-… kirim` dengan nomor pesanan yang sebenarnya.

## Aturan

- **Dihitung kode dari catatan, tanpa AI, dan tidak mengubah apa pun.** Angka tidak pernah dikirim ke AI luar.
- Hanya Owner dan Admin.
- Lembar dibulatkan ke atas. Produk tanpa resep bahan disebut, supaya resepnya diisi di 🏷️ Produk.
- `rencana P-12` memakai seluruh stok untuk pesanan itu, sehingga pesanan lain tidak dikurangkan. Tanda ini
  ditulis di judulnya.
- Tanpa migrasi dan tanpa setelan baru; menyala bersama barang masuk.

Kode: `core/app/order_plan.py`, `core/adapters/telegram/order_plan.py`, adapter `plan_order_lines` dan
`plan_materials` di `core/adapters/postgres_goods_receipt.py`.

## Status

| Kode | Isi | Status |
|---|---|---|
| O9-a | Rencana pesanan: barang jadi, bahan, beli, produksi dan kirim; per pesanan; bila ada pesanan baru | terpasang 2026-12-22 (PR #562; KODE OK, active); uji Owner: `rencana` menjawab "Semua pesanan sudah dikirim" |
| O9-b | Jumlah boleh di belakang nama (Owner menulis "Rencana inner ef batik 500" dan mendapat petunjuk cara tulis); nama produk boleh sebagian | terpasang 2026-12-22 (PR #563) |
| O9-c | Jumlah dengan satuan: "20kd", "20 kodi", "16 ikat", "16 ikat isi 50" (uji Owner: "Rencana 20kd inner ef batik" terbaca sebagai produk "kd inner ef batik") | terpasang 2026-12-22 (PR #564); uji Owner lulus: "Rencana inner ef batik 10 kodi" → 200 pcs, langkah tampil |
| O9-d | Pesanan baru di `rencana 500 <produk>` belum punya nomor: langkah kirim sekarang "catat dulu: catat pesanan, lalu nota P-… kirim" (sebelumnya contoh "nota P-12 kirim" yang membingungkan) | terpasang 2026-12-22 (PR #565) |

## Pasang (Owner, di `aios-prod-01` sebagai `aiosadmin`)

Tidak ada migrasi. Satu kotak:

```bash
cd /opt/aios-src && git fetch origin main && git merge --ff-only origin/main && [ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] && echo "KODE OK" && sudo systemctl restart aios && sleep 15 && systemctl is-active aios && sudo journalctl -u aios -n 80 --no-pager | grep "Order plan"
```

Hasil: `KODE OK`, `active`, `Order plan: enabled`.

Uji O9 (Owner, di web): 🧾 Penjualan → 🗺️ Rencana pesanan → 📋 Lihat. Cukup jawab: muncul langkah 1️⃣ sampai
4️⃣ (atau "Semua pesanan sudah dikirim"), ya atau tidak.

## Usulan berikutnya (perlu persetujuan)

- **O9-b**: tombol di bawah langkah 3 yang langsung membuka form PO, sudah terisi bahan, jumlah, dan supplier.
- **O9-c**: Ringkasan web (Pengarah) menampilkan satu baris "🗺️ n produk perlu diproduksi untuk pesanan".
