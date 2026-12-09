-- Undo 0018. POs never changed stock; nothing else depends on them.
DROP TABLE purchase_order_confirmations;
DROP TABLE purchase_order_lines;
DROP TABLE purchase_orders;
