-- Q1: Service history for one vehicle
EXPLAIN (ANALYZE, BUFFERS)
SELECT sh.service_date, st.service_name, m.full_name AS mechanic, sh.mileage_at_service
FROM service_history sh
JOIN service_types st ON sh.service_type_id = st.service_type_id
JOIN mechanics m ON sh.mechanic_id = m.mechanic_id
WHERE sh.vehicle_id = 42
ORDER BY sh.service_date DESC;

-- Q2: Appointments for a mechanic on a selected day
EXPLAIN (ANALYZE, BUFFERS)
SELECT * FROM appointments
WHERE mechanic_id = 5
  AND start_time >= '2026-11-15 00:00:00'
  AND start_time < '2026-11-16 00:00:00'
  AND status = 'SCHEDULED';

-- Q3: Monthly revenue by service type
EXPLAIN (ANALYZE, BUFFERS)
SELECT DATE_TRUNC('month', p.paid_at) AS month, st.service_name, SUM(p.amount) AS total_revenue
FROM payments p
JOIN service_history sh ON p.history_id = sh.history_id
JOIN service_types st ON sh.service_type_id = st.service_type_id
GROUP BY 1, 2
ORDER BY 1 DESC, 3 DESC;

-- Q4: Customers with overdue service (no service in last 180 days)
EXPLAIN (ANALYZE, BUFFERS)
SELECT DISTINCT c.customer_id, c.full_name, c.email
FROM customers c
JOIN vehicles v ON c.customer_id = v.customer_id
WHERE NOT EXISTS (
    SELECT 1 FROM service_history sh
    WHERE sh.vehicle_id = v.vehicle_id
      AND sh.service_date >= DATE '2026-12-03' - INTERVAL '180 days'
);

-- Q5: Top 10 customers by spending
EXPLAIN (ANALYZE, BUFFERS)
SELECT c.customer_id, c.full_name, SUM(p.amount) AS total_spent
FROM customers c
JOIN vehicles v ON c.customer_id = v.customer_id
JOIN service_history sh ON v.vehicle_id = sh.vehicle_id
JOIN payments p ON sh.history_id = p.history_id
GROUP BY c.customer_id, c.full_name
ORDER BY total_spent DESC, c.customer_id
LIMIT 10;