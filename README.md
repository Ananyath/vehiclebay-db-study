# VehicleBay — PostgreSQL 16 Database Engineering & Performance Study

An end-to-end experimental database management system (DBMS) study built on **PostgreSQL 16** and **Python 3**. This project models an automotive service and repair platform (**VehicleBay**) to empirically evaluate schema normalization, query optimization across dataset scales (`10k` $\rightarrow$ `100k` $\rightarrow$ `1M` records), concurrent transaction isolation, and role-based audit security.

---

## Key Highlights & Findings

* **Normalized 3NF Relational Schema:** 7 domain tables (`customers`, `vehicles`, `mechanics`, `service_types`, `appointments`, `service_history`, `payments`) plus an automated `payment_audit_log` table enforced with `PRIMARY KEY`, `FOREIGN KEY`, `UNIQUE`, `CHECK`, and `btree_gist` exclusion constraints.
* **523.8x Query Latency Reduction at 1M Rows:** Adding a composite B-Tree index `(vehicle_id, service_date DESC)` reduced vehicle service history lookups from **132.52 ms** (`Parallel Seq Scan`) down to **0.25 ms** (`Index Scan`) on a 1,000,000-row table.
* **Zero Double-Bookings Under 32-Thread Contention:** Demonstrated race-condition failures under unguarded `READ COMMITTED` transactions and eliminated double-bookings (`0` conflicts across 32 simultaneous clients) using `SELECT ... FOR UPDATE`, `SERIALIZABLE` isolation, and a PostgreSQL GiST `EXCLUDE` constraint.
* **Least-Privilege RBAC & Tamper-Proof Auditing:** Configured a restricted application role (`vehiclebay_app`) with `DELETE` privileges revoked and an automatic `SECURITY DEFINER` trigger logging `session_user` changes to `payment_audit_log`.
* **Interactive Live Web Studio & Presentation Deck:** Includes a local browser dashboard (`http://localhost:8000`) for live SQL/EXPLAIN inspection, concurrency simulation, and security verification, alongside a self-contained HTML/PDF slide deck (`VehicleBay_Presentation.html`).

---

## Repository Structure

```text
vehiclebay-db-study/
├── 01_schema/
│   └── schema.sql                 # 7 normalized 3NF tables, constraints, and btree_gist extension
├── 02_data_gen/
│   └── generate_data.py           # Deterministic synthetic data generator (SEED = 42)
├── 03_performance/
│   ├── queries.sql                # 5 benchmark queries wrapped with EXPLAIN (ANALYZE, BUFFERS)
│   ├── optimizations.sql          # Composite/partial B-Tree indexes & mv_monthly_revenue view
│   └── plot_results.py            # Parses benchmark logs and plots comparison charts
├── 04_concurrency/
│   └── test_booking.py            # Multi-threaded double-booking race condition benchmark
├── 05_security/
│   └── security.sql               # vehiclebay_app role, least-privilege GRANTs, & audit trigger
├── 06_web_demo/
│   └── app.py                     # Interactive browser dashboard (Charts, EXPLAIN, Concurrency, Security)
├── results/
│   ├── baseline_10k.txt           # Unindexed EXPLAIN plans (10,000 rows)
│   ├── optimized_10k.txt          # Indexed EXPLAIN plans (10,000 rows)
│   ├── baseline_100k.txt          # Unindexed EXPLAIN plans (100,000 rows)
│   ├── optimized_100k.txt         # Indexed EXPLAIN plans (100,000 rows)
│   ├── baseline_1m.txt            # Unindexed EXPLAIN plans (1,000,000 rows)
│   ├── optimized_1m.txt           # Indexed EXPLAIN plans (1,000,000 rows)
│   └── query_comparison.png       # Generated multi-scale performance chart
├── build_ppt.py                   # Generates high-DPI diagrams and VehicleBay_Presentation.html
├── VehicleBay_Presentation.html   # Interactive 12-slide presentation deck (Browser / PDF)
└── README.md