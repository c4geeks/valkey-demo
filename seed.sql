CREATE TABLE IF NOT EXISTS products (id INT PRIMARY KEY, name TEXT, price NUMERIC, stock INT);
INSERT INTO products VALUES
 (1,'Mechanical Keyboard',129.99,42),
 (2,'27-inch Monitor',299.00,17),
 (3,'USB-C Dock',89.50,8)
ON CONFLICT (id) DO NOTHING;
