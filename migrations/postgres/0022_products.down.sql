-- Undo 0022. Products and recipes are settings only; no stock depends on them.
DROP TABLE product_materials;
DROP TABLE products;
