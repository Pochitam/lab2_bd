DROP TABLE IF EXISTS tracking_events CASCADE;
DROP TABLE IF EXISTS parcels CASCADE;
DROP TABLE IF EXISTS warehouses CASCADE;
DROP TABLE IF EXISTS customers CASCADE;

CREATE TABLE customers (
    id BIGINT PRIMARY KEY,
    name TEXT NOT NULL
);

CREATE TABLE warehouses (
    id BIGINT PRIMARY KEY,
    name TEXT NOT NULL,
    city TEXT NOT NULL
);

CREATE TABLE parcels (
    id BIGINT PRIMARY KEY,
    customer_id BIGINT NOT NULL REFERENCES customers(id),
    status TEXT NOT NULL CHECK (status IN ('created', 'in_transit', 'delivered')),
    weight_g INTEGER NOT NULL CHECK (weight_g > 0)
);

CREATE TABLE tracking_events (
    id BIGINT PRIMARY KEY,
    parcel_id BIGINT NOT NULL REFERENCES parcels(id),
    warehouse_id BIGINT NOT NULL REFERENCES warehouses(id),
    event_type TEXT NOT NULL,
    event_time TIMESTAMP NOT NULL
);