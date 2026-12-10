-- Wiremit Transfers Service - Database Schema (PostgreSQL)
-- Cleanly drops and recreates tables when re-run in local dev.
DROP TABLE IF EXISTS transfers;
DROP TABLE IF EXISTS recipients;
DROP TABLE IF EXISTS customers;

CREATE TABLE customers (
    id SERIAL PRIMARY KEY,
    full_name VARCHAR(150) NOT NULL,
    email VARCHAR(255) NOT NULL UNIQUE,
    phone VARCHAR(30),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE recipients (
    id SERIAL PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
    full_name VARCHAR(150) NOT NULL,
    phone VARCHAR(30),
    account_number VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE transfers (
    id SERIAL PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE RESTRICT,
    recipient_id INTEGER NOT NULL REFERENCES recipients(id) ON DELETE RESTRICT,
    amount NUMERIC(10, 2) NOT NULL CHECK (amount >= 10.00 AND amount <= 1000.00),
    fee NUMERIC(10, 2) NOT NULL CHECK (fee >= 2.00),
    total NUMERIC(10, 2) NOT NULL CHECK (total = amount + fee),
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING', 'PAID', 'FAILED', 'CANCELLED')),
    idempotency_key VARCHAR(128) UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_recipients_customer_id ON recipients(customer_id);
CREATE INDEX idx_transfers_customer_created ON transfers(customer_id, created_at DESC);
CREATE INDEX idx_transfers_status ON transfers(status);

-- ============================================================================
-- Sample Data: 4 customers (1 with no transfers), 5 recipients, 12 transfers
-- ============================================================================

INSERT INTO customers (full_name, email, phone) VALUES
    ('Tendai Moyo', 'tendai.moyo@example.com', '+263771000001'),
    ('Rumbi Chikwanda', 'rumbi.chikwanda@example.com', '+263771000002'),
    ('Farai Ncube', 'farai.ncube@example.com', '+263771000003'),
    ('Chipo Mutasa', 'chipo.mutasa@example.com', '+263771000004');

INSERT INTO recipients (customer_id, full_name, phone, account_number) VALUES
    (1, 'Nyasha Moyo', '+263772000001', 'ACC-1001'),
    (1, 'Kudzai Dube', '+263772000002', 'ACC-1002'),
    (2, 'Tinashe Chikwanda', '+263772000003', 'ACC-2001'),
    (2, 'Blessing Sibanda', '+263772000004', 'ACC-2002'),
    (3, 'Tatenda Ncube', '+263772000005', 'ACC-3001');

INSERT INTO transfers (customer_id, recipient_id, amount, fee, total, status, created_at) VALUES
    -- Customer 1 transfers (mix of statuses, including PENDING > 1h and < 1h, and last month)
    (1, 1, 100.00, 3.00, 103.00, 'PAID',      DATE_TRUNC('month', NOW()) + INTERVAL '2 hours'),
    (1, 2, 50.00,  2.00, 52.00,  'PENDING',   NOW() - INTERVAL '3 hours'),
    (1, 1, 250.00, 7.50, 257.50, 'PAID',      DATE_TRUNC('month', NOW()) + INTERVAL '1 day'),
    (1, 2, 10.00,  2.00, 12.00,  'CANCELLED', DATE_TRUNC('month', NOW()) + INTERVAL '3 hours'),
    (1, 1, 400.00, 12.00, 412.00, 'PAID',     NOW() - INTERVAL '35 days'),

    -- Customer 2 transfers
    (2, 3, 1000.00, 30.00, 1030.00, 'PAID',    DATE_TRUNC('month', NOW()) + INTERVAL '4 hours'),
    (2, 4, 66.67,   2.00,  68.67,   'PENDING', NOW() - INTERVAL '2 hours'),
    (2, 3, 200.00,  6.00,  206.00,  'FAILED',  DATE_TRUNC('month', NOW()) + INTERVAL '5 hours'),
    (2, 4, 75.00,   2.25,  77.25,   'PENDING', NOW() - INTERVAL '15 minutes'),

    -- Customer 3 transfers
    (3, 5, 500.00, 15.00, 515.00, 'PAID',      DATE_TRUNC('month', NOW()) + INTERVAL '6 hours'),
    (3, 5, 150.00, 4.50,  154.50, 'PENDING',   NOW() - INTERVAL '2 days'),
    (3, 5, 80.00,  2.40,  82.40,  'PAID',      NOW() - INTERVAL '40 days');
