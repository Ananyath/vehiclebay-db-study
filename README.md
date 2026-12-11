# VehicleBay — revised PostgreSQL study

## Windows setup (VS Code + PowerShell)
Use this extracted folder, not your original project. Install Docker Desktop (start it and wait for the engine) and Python 3.12. Open this folder in VS Code and open Terminal > New Terminal. Run each line separately. These commands create a dedicated synthetic database on port 55432, not the usual 5432. Never point this project at a real database: `--reset` drops the public schema and all its contents.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:VB_ADMIN_PASSWORD = 'choose-local-admin-123'
$env:VB_APP_PASSWORD = 'choose-local-app-456'
docker compose up -d --wait
docker compose ps
```
Passwords are local examples; change both before first startup if desired. Keep them consistent in every terminal. No activation is needed. If Docker reports a port conflict, stop the other container using 55432; do not connect to your original database. If the volume already exists with another password, use that password or, ONLY for disposable revised data, `docker compose down -v` then start again.

## 1. Run a small complete study first
```powershell
.\.venv\Scripts\python.exe run_study.py --scale 10000 --repeats 30 --reset
```
Wait for `Finished 10k`. The script creates the schema, loads seeded data, checks counts, runs five baseline and indexed queries, compares Q3/Q5 materialized views, measures refresh time, compares monthly partitioning and an alternative Q4, installs security and overlap protection. Baseline retains mandatory PK/unique indexes. Q4 uses a fixed reference date for repeatability. One warm-up per query; p95 is nearest rank. Partitioning is a separate analytical copy, not a replacement transactional schema. Full monthly aggregation may not benefit from pruning.

## 2. Larger datasets (optional until small run succeeds)
```powershell
.\.venv\Scripts\python.exe run_study.py --scale 100000 --repeats 30 --reset
.\.venv\Scripts\python.exe run_study.py --scale 1000000 --repeats 30 --reset
```
Each command replaces the database contents but keeps results for other scales. Larger runs can take substantial time and disk space. 5M is optional; use `--scale 5000000` only with sufficient resources. Do not interrupt while loading if possible. If a run fails, fix the error and rerun that scale; do not present partial output as complete.

## 3. Concurrency and security
```powershell
.\.venv\Scripts\python.exe 04_concurrency/test_booking.py --all
.\.venv\Scripts\python.exe 05_security/test_security.py
```
The first runs five strategies at 1, 8, 32, 64 clients on a separate scratch booking table. Each trial resets only that table. It records successful booking TPS, client latency including connection setup, retry/deadlock counts and overlapping pairs. A single hot slot measures contention, not general production throughput. Repeat `--all` for additional trials; JSONL appends. Security tests permissions, invalid data, parameter binding and audit records; audit overhead is UPDATE statement throughput excluding commit, not full transaction throughput. The security test changes one synthetic payment and refreshes views. Run these after performance tests. Do not run concurrency scripts and dashboard concurrency simultaneously.

## 4. Plot and open dashboard
```powershell
.\.venv\Scripts\python.exe 03_performance/plot_results.py
.\.venv\Scripts\python.exe 06_web_demo/app.py
```
Open http://localhost:8000 in your browser. Chart.js needs internet. Query tab uses restricted app credentials; admin connections are retained for setup, audit inspection and experimental operations. The dashboard is local-only and is not a production app. Click concurrency buttons to run actual tests. Stop the server with Ctrl+C. If you open another terminal, set the two password environment variables again. Stop Docker with `docker compose down` (keeps data).

## 5. Read results
- `results/query_metrics_10k.csv` (and other scales): p50/p95 and raw samples; compare stage baseline vs optimized, then materialized/partitioned for Q3 and materialized for Q5.
- `results/plans_10k.json`: actual EXPLAIN JSON plans, including buffers; last measured trial per query.
- `results/environment_10k.json`: actual row counts, version, host and refresh times. Add physical CPU/RAM and Docker Desktop resource settings manually to final report.
- `results/concurrency.jsonl`: actual trial outcomes, not illustrative values. Zero overlap pairs is the safety criterion.
- `results/security.json`: test pass/fail and measured audit overhead.
- `results/query_comparison.png`: median comparison chart.

## Proposal alignment and limitations
Python replaces Node.js to share tooling. The schema keeps historical service attributes and enforces consistency when an appointment is linked; unlinked history represents walk-ins. Audit protection is against the restricted role, not administrators. The original ER diagram and presentation are archived in `legacy/`; they are not updated evidence and must not be submitted unchanged. The original results are also archived because the 10k and appointment benchmarks were questionable. No new benchmark values are supplied: generate them on your own machine. The revised code has been syntax checked but not integration tested against PostgreSQL in the editing environment. A dedicated DBA login, fully automated presentation generation and production-grade security are not included. The existing dashboard remains a demonstration, not a complete service management application.
