-- Generated from the SQLAlchemy metadata by scripts/generate_schema.py.
-- Do not edit by hand; run the script and commit the result.
--
-- This is the bootstrap schema: docker compose applies it on first start, and the
-- integration tests apply it to a throwaway Postgres container. Alembic owns
-- migrations from the first change after go-live.

CREATE TABLE customers (
	id VARCHAR(36) NOT NULL, 
	email VARCHAR(320) NOT NULL, 
	display_name VARCHAR(200) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	version INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_customers_email UNIQUE (email)
);

CREATE INDEX ix_customers_keyset ON customers (created_at, id);

CREATE TABLE products (
	id VARCHAR(36) NOT NULL, 
	sku VARCHAR(64) NOT NULL, 
	name VARCHAR(200) NOT NULL, 
	unit_price NUMERIC(12, 2) NOT NULL, 
	active BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	version INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_products_sku UNIQUE (sku)
);

CREATE INDEX ix_products_active ON products (active);

CREATE INDEX ix_products_keyset ON products (created_at, id);

CREATE TABLE orders (
	id VARCHAR(36) NOT NULL, 
	customer_id VARCHAR(36) NOT NULL, 
	status VARCHAR(16) NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	placed_at TIMESTAMP WITH TIME ZONE, 
	version INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(customer_id) REFERENCES customers (id) ON DELETE RESTRICT
);

CREATE INDEX ix_orders_customer ON orders (customer_id, created_at);

CREATE INDEX ix_orders_keyset ON orders (created_at, id);

CREATE INDEX ix_orders_status ON orders (status, created_at);

CREATE TABLE order_lines (
	id VARCHAR(36) NOT NULL, 
	order_id VARCHAR(36) NOT NULL, 
	product_id VARCHAR(36) NOT NULL, 
	sku VARCHAR(64) NOT NULL, 
	quantity INTEGER NOT NULL, 
	unit_price NUMERIC(12, 2) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(order_id) REFERENCES orders (id) ON DELETE CASCADE, 
	FOREIGN KEY(product_id) REFERENCES products (id) ON DELETE RESTRICT
);

CREATE INDEX ix_order_lines_order_id ON order_lines (order_id);
