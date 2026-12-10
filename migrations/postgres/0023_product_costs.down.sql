-- Undo 0023. Costs are settings only; no stock depends on them.
DROP TABLE product_work;
DROP TABLE cost_rates;
ALTER TABLE products DROP COLUMN buy_price, DROP COLUMN joining;
