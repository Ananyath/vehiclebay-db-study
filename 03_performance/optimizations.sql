-- Speed up Q1 & Q4 (Composite index on vehicle_id + service_date)
CREATE INDEX idx_history_vehicle_date ON service_history (vehicle_id, service_date DESC);

-- Speed up Q2 (Partial composite index only for active scheduled appointments)
CREATE INDEX idx_appt_mech_time_scheduled ON appointments (mechanic_id, start_time)
WHERE status = 'SCHEDULED';

-- Speed up Q5 (Foreign key index on vehicles)
CREATE INDEX idx_vehicles_customer ON vehicles (customer_id);

-- Speed up Q3 (Materialized view for monthly revenue)
CREATE MATERIALIZED VIEW mv_monthly_revenue AS
SELECT DATE_TRUNC('month', p.paid_at) AS month, st.service_name, SUM(p.amount) AS total_revenue
FROM payments p
JOIN service_history sh ON p.history_id = sh.history_id
JOIN service_types st ON sh.service_type_id = st.service_type_id
GROUP BY 1, 2;

CREATE INDEX idx_mv_revenue_month ON mv_monthly_revenue (month DESC);
CREATE MATERIALIZED VIEW mv_customer_spending AS
SELECT c.customer_id, c.full_name, SUM(p.amount) AS total_spent
FROM customers c JOIN vehicles v ON c.customer_id=v.customer_id
JOIN service_history sh ON v.vehicle_id=sh.vehicle_id
JOIN payments p ON sh.history_id=p.history_id
GROUP BY c.customer_id,c.full_name;
CREATE INDEX idx_mv_spending ON mv_customer_spending(total_spent DESC, customer_id);
