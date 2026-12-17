-- Ubah nama dan hapus dompet (migration 0034, rencana M1b-4) for the goods-receipt runtime role:
-- a wallet's name changes and a wallet is closed; each change is added to finance_wallet_changes.
GRANT UPDATE (name, closed_at, closed_by_actor_reference) ON finance_wallets TO aios_goods_receipt_runtime;
GRANT SELECT, INSERT ON finance_wallet_changes TO aios_goods_receipt_runtime;
