REFRESH MATERIALIZED VIEW mv_monthly_revenue;
REFRESH MATERIALIZED VIEW mv_customer_spending;
ANALYZE mv_monthly_revenue;
ANALYZE mv_customer_spending;
EXPLAIN (ANALYZE, BUFFERS)
SELECT DATE_TRUNC('month', p.paid_at) AS month, st.service_name, SUM(p.amount) AS total_revenue
FROM payments p
JOIN service_history sh ON p.history_id = sh.history_id
JOIN service_types st ON sh.service_type_id = st.service_type_id
GROUP BY 1, 2
ORDER BY 1 DESC, 3 DESC;

EXPLAIN (ANALYZE, BUFFERS) SELECT month, service_name, total_revenue FROM mv_monthly_revenue ORDER BY month DESC,total_revenue DESC;
EXPLAIN (ANALYZE, BUFFERS)
SELECT c.customer_id, c.full_name, SUM(p.amount) AS total_spent
FROM customers c
JOIN vehicles v ON c.customer_id = v.customer_id
JOIN service_history sh ON v.vehicle_id = sh.vehicle_id
JOIN payments p ON sh.history_id = p.history_id
GROUP BY c.customer_id, c.full_name
ORDER BY total_spent DESC, c.customer_id
LIMIT 10;
EXPLAIN (ANALYZE, BUFFERS) SELECT customer_id,full_name,total_spent FROM mv_customer_spending ORDER BY total_spent DESC,customer_id LIMIT 10;
