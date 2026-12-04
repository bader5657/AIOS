# Baca foto surat jalan: runbook aktivasi produksi

Prosedur, bukan catatan eksekusi. Dijalankan Owner di `aios-prod-01` sebagai
`aiosadmin`, dengan screenshot hasil setiap langkah. Kunci API tidak pernah
ditampilkan, dikirim lewat chat, atau dicatat di repository.

Prasyarat: barang masuk sudah aktif (`Barang masuk: aktif` di `status`); PR
baca foto sudah di-merge.

| Kode | Langkah | Hasil yang benar |
|---|---|---|
| F0 | Buat kunci API di Anthropic Console (platform.claude.com): akun Console terpisah dari claude.ai, isi saldo (Billing), lalu API Keys → Create Key. Disarankan memasang batas belanja bulanan di Console. | Kunci tersalin di clipboard, tidak dikirim ke siapa pun |
| F1 | `systemctl start aios-backup.service`, cek journal | `BACKUP OK` |
| F2 | `git merge --ff-only origin/main`, cek `KODE OK` | `KODE OK` |
| F3 | Pasang library: `/opt/aios/runtime/venv/bin/pip install -r /opt/aios-src/requirements.txt` | `Successfully installed anthropic-2.17.0 ...`, lalu uji import `IMPORT OK` |
| F4 | Simpan kunci dengan `read -rs` (tidak tampil di layar) lalu `sudo tee -a` ke `runtime.env`, bersama `AIOS_GOODS_RECEIPT_PHOTO_ENABLED=1` | `KUNCI DISIMPAN` |
| F5 | `systemctl restart aios`, journal | `Goods photo reading: enabled` |
| F6 | Telegram: `status` | `Baca foto   : aktif` |
| F7 | Kirim foto surat jalan asli dengan keterangan `barang masuk` → periksa form dan pratinjau → Simpan hanya jika benar | Form terisi sesuai surat jalan |

## Kembali ke kondisi semula

- Matikan baca foto: hapus baris `AIOS_GOODS_RECEIPT_PHOTO_ENABLED=1` dari
  `runtime.env`, restart. Form ketikan tetap berjalan.
- Kunci bocor atau tidak dipakai lagi: hapus kunci di Anthropic Console
  (API Keys), lalu hapus baris `ANTHROPIC_API_KEY` dari `runtime.env`.
