# Baca foto surat jalan (AI lokal): runbook aktivasi produksi

Prosedur, bukan catatan eksekusi. Dijalankan Owner di `aios-prod-01` sebagai
`aiosadmin`, dengan screenshot hasil setiap langkah. Tidak ada kunci API atau
akun yang diperlukan.

Prasyarat: barang masuk sudah aktif (`Barang masuk: aktif` di `status`); PR
baca foto AI lokal sudah di-merge.

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| F0 | Container Ollama berjalan dan hanya terbuka untuk server sendiri: `docker run -d --name aios-ollama --restart unless-stopped -p 127.0.0.1:11434:11434 -v aios-ollama:/root/.ollama --memory 10g --cpus 3 ollama/ollama`, lalu `docker exec aios-ollama ollama pull qwen2.5vl:7b` | `ollama list` memuat `qwen2.5vl:7b` |
| F1 | `systemctl start aios-backup.service`, cek journal | `BACKUP OK` |
| F2 | `git merge --ff-only origin/main`, cek `KODE OK` | `KODE OK` |
| F3 | `sudo tee -a` ke `runtime.env`: `AIOS_GOODS_RECEIPT_PHOTO_ENABLED=1` | `SAKLAR DISIMPAN` |
| F4 | `systemctl restart aios`, journal | `Goods photo reading: enabled` |
| F5 | Telegram: `status` | `Baca foto   : aktif` |
| F6 | Kirim foto surat jalan asli dengan keterangan `barang masuk` → tunggu hingga 10 menit (di server tanpa GPU 6 sampai 8 menit) → periksa form dan pratinjau, terutama tanggal dan jumlah → Simpan hanya jika benar | Form terisi sesuai surat jalan |

Library Python tidak berubah: bot memakai `httpx` yang sudah terpasang.

## Kembali ke kondisi semula

- Matikan baca foto: hapus baris `AIOS_GOODS_RECEIPT_PHOTO_ENABLED=1` dari
  `runtime.env`, restart. Form ketikan tetap berjalan.
- Bebaskan RAM dan disk: `docker rm -f aios-ollama` lalu
  `docker volume rm aios-ollama` (model terhapus; unduh ulang bila perlu).
