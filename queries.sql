-- Wiremit Transfers Service - Reporting Queries

-- (a) List PENDING transfers older than 1 hour, with customer and recipient names
SELECT
    t.id,
    c.full_name AS customer_name,
    r.full_name AS recipient_name,
    t.amount,
    t.fee,
    t.total,
    t.status,
    t.created_at
FROM transfers t
JOIN customers c ON c.id = t.customer_id
JOIN recipients r ON r.id = t.recipient_id
WHERE t.status = 'PENDING'
  AND t.created_at < NOW() - INTERVAL '1 hour'
ORDER BY t.created_at ASC;

-- (b) Show the total amount and total fees per customer for this month, highest first
SELECT
    c.id AS customer_id,
    c.full_name AS customer_name,
    COUNT(t.id) AS transfer_count,
    COALESCE(SUM(t.amount), 0.00) AS total_amount,
    COALESCE(SUM(t.fee), 0.00) AS total_fees
FROM customers c
JOIN transfers t ON t.customer_id = c.id
WHERE t.created_at >= DATE_TRUNC('month', NOW())
  AND t.created_at < DATE_TRUNC('month', NOW()) + INTERVAL '1 month'
GROUP BY c.id, c.full_name
ORDER BY total_amount DESC, total_fees DESC;

-- (c) List customers who have never sent a transfer
SELECT
    c.id,
    c.full_name,
    c.email,
    c.created_at
FROM customers c
LEFT JOIN transfers t ON t.customer_id = c.id
WHERE t.id IS NULL
ORDER BY c.id ASC;
