import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse
import psycopg2

DB_ADMIN = dict(dbname="vehiclebay", user="postgres", password="adminpassword", host="localhost", port="5432")
DB_APP = dict(dbname="vehiclebay", user="vehiclebay_app", password="app_secret_pass", host="localhost", port="5432")

def parse_benchmark_files():
    scales = [
        ("10k", "baseline_10k.txt", "optimized_10k.txt"),
        ("100k", "baseline_100k.txt", "optimized_100k.txt"),
        ("1M", "baseline_1m.txt", "optimized_1m.txt"),
    ]
    out = {}
    for label, bf, of in scales:
        b_path = os.path.join("results", bf)
        o_path = os.path.join("results", of)
        if os.path.exists(b_path) and os.path.exists(o_path):
            with open(b_path, "r", encoding="utf-8", errors="ignore") as f:
                b_times = [float(x) for x in re.findall(r"Execution Time:\s*([0-9.]+)\s*ms", f.read())[:5]]
            with open(o_path, "r", encoding="utf-8", errors="ignore") as f:
                o_times = [float(x) for x in re.findall(r"Execution Time:\s*([0-9.]+)\s*ms", f.read())[:5]]
            if len(b_times) == 5 and len(o_times) == 5:
                out[label] = {"baseline": b_times, "optimized": o_times}
    return out

HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>VehicleBay — PostgreSQL Performance & Concurrency Studio</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<style>
  :root {
    --bg: #070b14;
    --panel: rgba(17, 25, 40, 0.78);
    --border: rgba(56, 189, 248, 0.18);
    --accent: #38bdf8;
    --accent2: #818cf8;
    --success: #10b981;
    --danger: #ef4444;
    --warn: #f59e0b;
    --text: #f1f5f9;
    --muted: #94a3b8;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
    background: radial-gradient(circle at 15% 15%, #111d38 0%, var(--bg) 55%),
                radial-gradient(circle at 85% 85%, #1e1b4b 0%, var(--bg) 50%);
    color: var(--text); min-height: 100vh;
  }
  header {
    display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 16px;
    padding: 20px 32px; border-bottom: 1px solid var(--border);
    background: rgba(7, 11, 20, 0.85); backdrop-filter: blur(12px); position: sticky; top: 0; z-index: 10;
  }
  .brand { display: flex; align-items: center; gap: 12px; }
  .logo {
    width: 40px; height: 40px; border-radius: 10px;
    background: linear-gradient(135deg, var(--accent), var(--accent2));
    display: grid; place-items: center; font-weight: 800; color: #070b14; font-size: 1.1rem;
  }
  .brand h1 { margin: 0; font-size: 1.25rem; letter-spacing: 0.3px; }
  .brand p { margin: 2px 0 0; font-size: 0.8rem; color: var(--muted); }
  .badge {
    display: inline-flex; align-items: center; gap: 8px; padding: 6px 14px;
    border-radius: 999px; background: rgba(16, 185, 129, 0.12); border: 1px solid rgba(16, 185, 129, 0.35);
    color: #6ee7b7; font-size: 0.82rem; font-weight: 600;
  }
  .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--success); box-shadow: 0 0 8px var(--success); }

  .container { max-width: 1380px; margin: 0 auto; padding: 24px 32px 48px; }

  /* KPI Ribbon */
  .kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 16px; margin-bottom: 24px; }
  .kpi {
    background: var(--panel); border: 1px solid var(--border); border-radius: 14px;
    padding: 16px 20px; backdrop-filter: blur(10px); transition: transform 0.18s ease, border-color 0.18s ease;
  }
  .kpi:hover { transform: translateY(-3px); border-color: var(--accent); }
  .kpi-label { font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.8px; color: var(--muted); }
  .kpi-val { font-size: 1.75rem; font-weight: 800; margin-top: 6px; background: linear-gradient(90deg, #fff, var(--accent)); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
  .kpi-sub { font-size: 0.78rem; color: #64748b; margin-top: 4px; }

  /* Navigation Tabs */
  .tabs { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 22px; }
  .tab-btn {
    background: rgba(30, 41, 59, 0.6); color: var(--muted); border: 1px solid var(--border);
    padding: 10px 18px; border-radius: 10px; font-weight: 600; cursor: pointer; transition: all 0.15s;
  }
  .tab-btn:hover { color: #fff; border-color: var(--accent); }
  .tab-btn.active {
    background: linear-gradient(135deg, rgba(56, 189, 248, 0.2), rgba(129, 140, 248, 0.2));
    color: #fff; border-color: var(--accent); box-shadow: 0 0 18px rgba(56, 189, 248, 0.18);
  }
  .tab-panel { display: none; animation: fadeIn 0.25s ease; }
  .tab-panel.active { display: block; }
  @keyframes fadeIn { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: translateY(0); } }

  /* Cards & Controls */
  .grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(520px, 1fr)); gap: 20px; }
  .card {
    background: var(--panel); border: 1px solid var(--border); border-radius: 16px;
    padding: 22px; backdrop-filter: blur(12px);
  }
  .card-header { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 16px; }
  .card h2 { margin: 0; font-size: 1.1rem; color: #fff; }
  .controls { display: flex; gap: 10px; flex-wrap: wrap; align-items: center; margin-bottom: 14px; }
  input, select {
    background: #0f172a; border: 1px solid #334155; color: #fff; padding: 8px 12px;
    border-radius: 8px; font-size: 0.9rem; outline: none;
  }
  input:focus, select:focus { border-color: var(--accent); }
  button.btn {
    background: linear-gradient(135deg, #0284c7, #2563eb); color: #fff; border: none;
    padding: 9px 16px; border-radius: 8px; font-weight: 600; cursor: pointer; transition: opacity 0.15s, transform 0.1s;
  }
  button.btn:hover { opacity: 0.92; }
  button.btn:active { transform: scale(0.98); }
  button.btn-danger { background: linear-gradient(135deg, #dc2626, #b91c1c); }
  button.btn-success { background: linear-gradient(135deg, #059669, #047857); }
  button.btn-warn { background: linear-gradient(135deg, #d97706, #b45309); }

  /* Tables & Plan Box */
  .table-wrap { overflow-x: auto; border-radius: 10px; border: 1px solid #1e293b; max-height: 330px; }
  table { width: 100%; border-collapse: collapse; font-size: 0.86rem; }
  th, td { padding: 10px 12px; text-align: left; border-bottom: 1px solid #1e293b; }
  th { background: #0b1120; color: var(--accent); position: sticky; top: 0; font-weight: 600; }
  tr:hover td { background: rgba(56, 189, 248, 0.05); }

  .plan-box {
    background: #060a12; border: 1px solid #1e293b; border-radius: 10px; padding: 14px;
    font-family: 'Cascadia Code', Consolas, monospace; font-size: 0.82rem; color: #7dd3fc;
    max-height: 290px; overflow: auto; white-space: pre-wrap; line-height: 1.45;
  }

  /* Concurrency Visualizer */
  .thread-grid { display: grid; grid-template-columns: repeat(16, 1fr); gap: 6px; margin: 16px 0; }
  .thread-cell {
    height: 28px; border-radius: 6px; display: grid; place-items: center;
    font-size: 0.72rem; font-weight: 700; background: #1e293b; color: #94a3b8; transition: all 0.2s;
  }
  .t-booked { background: rgba(16, 185, 129, 0.25); border: 1px solid var(--success); color: #6ee7b7; }
  .t-double { background: rgba(239, 68, 68, 0.3); border: 1px solid var(--danger); color: #fca5a5; }
  .t-rejected { background: rgba(148, 163, 184, 0.14); border: 1px solid #475569; color: #cbd5e1; }
  .t-error { background: rgba(245, 158, 11, 0.22); border: 1px solid var(--warn); color: #fcd34d; }

  .alert { padding: 12px 16px; border-radius: 10px; font-weight: 600; font-size: 0.9rem; margin-top: 12px; }
  .alert-ok { background: rgba(16, 185, 129, 0.15); border: 1px solid rgba(16, 185, 129, 0.4); color: #6ee7b7; }
  .alert-bad { background: rgba(239, 68, 68, 0.15); border: 1px solid rgba(239, 68, 68, 0.4); color: #fca5a5; }
</style>
</head>
<body>

<header>
  <div class="brand">
    <div class="logo">VB</div>
    <div>
      <h1>VehicleBay Database Engineering Studio</h1>
      <p>PostgreSQL 16 &bull; Indexing, Concurrency Control &amp; Role-Based Security Study</p>
    </div>
  </div>
  <div class="badge"><span class="dot"></span> Connected to PostgreSQL (vehiclebay)</div>
</header>

<div class="container">
  <!-- KPI Strip -->
  <div class="kpis" id="kpiStrip">
    <div class="kpi"><div class="kpi-label">Customers</div><div class="kpi-val" id="k_customers">—</div><div class="kpi-sub">Normalized 3NF entity</div></div>
    <div class="kpi"><div class="kpi-label">Vehicles</div><div class="kpi-val" id="k_vehicles">—</div><div class="kpi-sub">Unique 17-char VINs</div></div>
    <div class="kpi"><div class="kpi-label">Mechanics</div><div class="kpi-val" id="k_mechanics">—</div><div class="kpi-sub">4 service specialties</div></div>
    <div class="kpi"><div class="kpi-label">Service Records</div><div class="kpi-val" id="k_service_history">—</div><div class="kpi-sub">Composite B-Tree indexed</div></div>
    <div class="kpi"><div class="kpi-label">Payments</div><div class="kpi-val" id="k_payments">—</div><div class="kpi-sub">Trigger-audited ledger</div></div>
  </div>

  <!-- Tabs -->
  <div class="tabs">
    <button class="tab-btn active" onclick="switchTab('perf', this)">1. Scaling Charts (10k &rarr; 1M)</button>
    <button class="tab-btn" onclick="switchTab('query', this)">2. Live SQL &amp; EXPLAIN Explorer</button>
    <button class="tab-btn" onclick="switchTab('conc', this)">3. Concurrency Race-Condition Lab</button>
    <button class="tab-btn" onclick="switchTab('sec', this)">4. Least-Privilege &amp; Audit Security</button>
  </div>

  <!-- TAB 1: SCALING CHARTS -->
  <div id="tab-perf" class="tab-panel active">
    <div class="card">
      <div class="card-header">
        <h2>Baseline (Seq Scan) vs. Optimized (Index / Materialized View) Execution Time</h2>
        <div class="controls" style="margin:0;">
          <button class="btn" onclick="setScale('10k')">10,000 Rows</button>
          <button class="btn" onclick="setScale('100k')">100,000 Rows</button>
          <button class="btn" onclick="setScale('1M')">1,000,000 Rows</button>
        </div>
      </div>
      <div style="height: 360px;"><canvas id="benchChart"></canvas></div>
      <div class="table-wrap" style="margin-top: 18px;">
        <table>
          <thead><tr><th>Query</th><th>Optimization Technique</th><th>Baseline (ms)</th><th>Optimized (ms)</th><th>Speedup Factor</th></tr></thead>
          <tbody id="benchTable"></tbody>
        </table>
      </div>
    </div>
  </div>

  <!-- TAB 2: LIVE QUERY EXPLORER -->
  <div id="tab-query" class="tab-panel">
    <div class="grid-2">
      <div class="card">
        <div class="card-header"><h2>Interactive Query Runner</h2></div>
        <div class="controls">
          <select id="qSelect" onchange="toggleParamInput()">
            <option value="q1">Q1: Vehicle Service History (Composite Index)</option>
            <option value="q3">Q3: Monthly Revenue Summary (Materialized View)</option>
            <option value="q5">Q5: Top Customers by Spending (Join + Group)</option>
          </select>
          <input type="number" id="qParam" value="42" min="1" max="300000" style="width:130px;" placeholder="Vehicle ID">
          <button class="btn" onclick="executeLiveQuery()">Run Live Query</button>
        </div>
        <div id="qMeta" class="alert alert-ok" style="display:none; margin-bottom:12px;"></div>
        <div class="table-wrap">
          <table>
            <thead id="qHead"></thead>
            <tbody id="qBody"><tr><td style="color:#94a3b8;">Click "Run Live Query" to fetch rows directly from PostgreSQL...</td></tr></tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <div class="card-header"><h2>Live PostgreSQL EXPLAIN (ANALYZE, BUFFERS)</h2></div>
        <p style="font-size:0.84rem; color:var(--muted); margin-top:0;">Inspect the real query planner output (Index Scan vs. Seq Scan, buffer hits, and execution ms):</p>
        <div class="plan-box" id="explainBox">Run a query on the left to inspect its live execution plan...</div>
      </div>
    </div>
  </div>

  <!-- TAB 3: CONCURRENCY LAB -->
  <div id="tab-conc" class="tab-panel">
    <div class="card">
      <div class="card-header">
        <h2>Simultaneous Booking Race-Condition Simulator (Mechanic #1 &bull; 10:00–11:00 AM)</h2>
        <div class="controls" style="margin:0;">
          <label style="font-size:0.85rem; color:var(--muted);">Concurrent Clients:</label>
          <select id="clientCount">
            <option value="8">8 Threads</option>
            <option value="16">16 Threads</option>
            <option value="32" selected>32 Threads</option>
            <option value="64">64 Threads</option>
          </select>
        </div>
      </div>
      <div class="controls">
        <button class="btn btn-danger" onclick="simConcurrency('unsafe')">1. Unsafe (No Locking)</button>
        <button class="btn btn-success" onclick="simConcurrency('for_update')">2. Row Lock (FOR UPDATE)</button>
        <button class="btn btn-warn" onclick="simConcurrency('serializable')">3. SERIALIZABLE Isolation</button>
        <button class="btn btn-success" onclick="simConcurrency('exclude')">4. GiST EXCLUDE Constraint</button>
      </div>
      <div id="concBanner" class="alert alert-ok">Choose a concurrency strategy above to launch parallel database connections.</div>
      <div class="thread-grid" id="threadGrid"></div>
      <p style="font-size:0.8rem; color:var(--muted); margin:0;">
        Legend: <strong style="color:#6ee7b7;">Green</strong> = Valid Single Booking &bull;
        <strong style="color:#fca5a5;">Red</strong> = Illegal Double-Booking &bull;
        <strong style="color:#cbd5e1;">Gray</strong> = Gracefully Rejected (Slot Full) &bull;
        <strong style="color:#fcd34d;">Yellow</strong> = Blocked by DB Engine / Serialization Conflict
      </p>
    </div>
  </div>

  <!-- TAB 4: SECURITY & AUDIT -->
  <div id="tab-sec" class="tab-panel">
    <div class="grid-2">
      <div class="card">
        <div class="card-header"><h2>Role-Based Access Control (vehiclebay_app)</h2></div>
        <p style="font-size:0.85rem; color:var(--muted); margin-top:0;">
          Test database actions connected as the restricted <code>vehiclebay_app</code> role (no <code>DELETE</code> privileges; no direct write access to <code>payment_audit_log</code>):
        </p>
        <div class="controls">
          <button class="btn btn-danger" onclick="runSecurity('delete_pay')">Attempt DELETE on payments</button>
          <button class="btn btn-danger" onclick="runSecurity('tamper_audit')">Attempt Direct Audit Log Tamper</button>
          <button class="btn btn-success" onclick="runSecurity('update_pay')">Authorized UPDATE Payment #1 (+$10)</button>
        </div>
        <div id="secAlert" class="alert alert-ok">Ready to test PostgreSQL privilege enforcement and SECURITY DEFINER triggers.</div>
      </div>

      <div class="card">
        <div class="card-header"><h2>Live Tamper-Proof Audit Trail (payment_audit_log)</h2></div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Audit ID</th><th>Payment</th><th>Action</th><th>Old Amt</th><th>New Amt</th><th>Session User</th><th>Timestamp</th></tr></thead>
            <tbody id="auditBody"></tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</div>

<script>
let benchData = {};
let currentScale = '1M';
let chartInstance = null;

function switchTab(name, btn) {
  document.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
  document.getElementById('tab-' + name).classList.add('active');
  btn.classList.add('active');
}

async function initDashboard() {
  const res = await fetch('/api/init');
  const data = await res.json();
  for (const [k, v] of Object.entries(data.counts)) {
    const el = document.getElementById('k_' + k);
    if (el) el.textContent = Number(v).toLocaleString();
  }
  benchData = data.benchmarks;
  if (!benchData[currentScale]) currentScale = Object.keys(benchData)[0] || '10k';
  renderBenchmark(currentScale);
  renderAuditRows(data.audit);
}

function setScale(s) {
  if (!benchData[s]) { alert('Benchmark file for ' + s + ' not found in results/'); return; }
  currentScale = s;
  renderBenchmark(s);
}

function renderBenchmark(scale) {
  const d = benchData[scale];
  if (!d) return;
  const labels = ['Q1: Vehicle History', 'Q2: Mech Schedule', 'Q3: Monthly Revenue', 'Q4: Overdue Customers', 'Q5: Top Customers'];
  const techs = [
    'Composite Index (vehicle_id, service_date)',
    'Partial Composite Index (WHERE SCHEDULED)',
    'Pre-Aggregated Materialized View',
    'Index-Only / Anti-Join Scan',
    'Foreign Key Index (vehicles.customer_id)'
  ];

  const tbody = document.getElementById('benchTable');
  tbody.innerHTML = labels.map((lbl, i) => {
    const b = d.baseline[i], o = d.optimized[i];
    const sp = o > 0 ? (b / o).toFixed(1) + 'x faster' : 'N/A';
    return `<tr><td><strong>${lbl}</strong></td><td>${techs[i]}</td><td style="color:#fca5a5;">${b.toFixed(3)} ms</td><td style="color:#6ee7b7;">${o.toFixed(3)} ms</td><td><span class="badge" style="padding:2px 10px;">${sp}</span></td></tr>`;
  }).join('');

  const ctx = document.getElementById('benchChart').getContext('2d');
  if (chartInstance) chartInstance.destroy();
  chartInstance = new Chart(ctx, {
    type: 'bar',
    data: {
      labels,
      datasets: [
        { label: `Baseline — No Index (${scale})`, data: d.baseline, backgroundColor: 'rgba(239, 68, 68, 0.75)', borderColor: '#ef4444', borderWidth: 1, borderRadius: 6 },
        { label: `Optimized — Indexed / MV (${scale})`, data: d.optimized, backgroundColor: 'rgba(16, 185, 129, 0.78)', borderColor: '#10b981', borderWidth: 1, borderRadius: 6 }
      ]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: { legend: { labels: { color: '#f1f5f9', font: { size: 13 } } } },
      scales: {
        x: { ticks: { color: '#94a3b8' }, grid: { color: 'rgba(148,163,184,0.08)' } },
        y: { ticks: { color: '#94a3b8' }, grid: { color: 'rgba(148,163,184,0.08)' }, title: { display: true, text: 'Execution Time (ms)', color: '#94a3b8' } }
      }
    }
  });
}

function toggleParamInput() {
  const q = document.getElementById('qSelect').value;
  const inp = document.getElementById('qParam');
  if (q === 'q1') { inp.style.display = 'inline-block'; inp.value = 42; inp.placeholder = 'Vehicle ID'; }
  else if (q === 'q5') { inp.style.display = 'inline-block'; inp.value = 10; inp.placeholder = 'Top N'; }
  else { inp.style.display = 'none'; }
}

async function executeLiveQuery() {
  const q = document.getElementById('qSelect').value;
  const param = document.getElementById('qParam').value || 42;
  document.getElementById('explainBox').textContent = 'Running EXPLAIN (ANALYZE, BUFFERS)...';
  const res = await fetch(`/api/query?name=${q}&param=${param}`);
  const data = await res.json();

  const meta = document.getElementById('qMeta');
  meta.style.display = 'block';
  meta.textContent = `Returned ${data.rows.length} rows in ${data.ms} ms`;

  document.getElementById('qHead').innerHTML = '<tr>' + data.columns.map(c => `<th>${c}</th>`).join('') + '</tr>';
  document.getElementById('qBody').innerHTML = data.rows.length
    ? data.rows.map(r => '<tr>' + r.map(v => `<td>${v}</td>`).join('') + '</tr>').join('')
    : '<tr><td colspan="5">No rows found for that ID.</td></tr>';
  document.getElementById('explainBox').textContent = data.plan;
}

async function simConcurrency(mode) {
  const n = Number(document.getElementById('clientCount').value);
  const grid = document.getElementById('threadGrid');
  grid.innerHTML = Array.from({length: n}, (_, i) => `<div class="thread-cell">T${i+1}</div>`).join('');
  document.getElementById('concBanner').textContent = `Launching ${n} simultaneous database connections...`;

  const res = await fetch(`/api/concurrency?mode=${mode}&clients=${n}`);
  const data = await res.json();

  let bookedSeen = 0;
  grid.innerHTML = data.outcomes.map((status, i) => {
    let cls = 't-rejected', lbl = 'FULL';
    if (status === 'BOOKED') {
      bookedSeen++;
      cls = bookedSeen === 1 ? 't-booked' : 't-double';
      lbl = bookedSeen === 1 ? 'OK #1' : 'DBL!';
    } else if (status === 'ERROR') {
      cls = 't-error'; lbl = 'BLOCK';
    }
    return `<div class="thread-cell ${cls}" title="Thread ${i+1}: ${status}">${lbl}</div>`;
  }).join('');

  const banner = document.getElementById('concBanner');
  if (data.booked > 1) {
    banner.className = 'alert alert-bad';
    banner.textContent = `RACE CONDITION FAILURE: ${data.booked} clients double-booked Mechanic #1 simultaneously in ${data.ms} ms!`;
  } else {
    banner.className = 'alert alert-ok';
    banner.textContent = `INTEGRITY PRESERVED (${mode.toUpperCase()}): Booked=${data.booked} | Rejected=${data.rejected} | Engine Blocked=${data.errors} | Time=${data.ms} ms`;
  }
}

async function runSecurity(action) {
  const res = await fetch(`/api/security?action=${action}`);
  const data = await res.json();
  const el = document.getElementById('secAlert');
  el.className = data.blocked ? 'alert alert-ok' : 'alert alert-ok';
  el.textContent = data.message;
  renderAuditRows(data.logs);
}

function renderAuditRows(rows) {
  const tbody = document.getElementById('auditBody');
  if (!rows || !rows.length) {
    tbody.innerHTML = '<tr><td colspan="7" style="color:#94a3b8;">No audit records yet. Click "Authorized UPDATE Payment #1" to trigger one.</td></tr>';
    return;
  }
  tbody.innerHTML = rows.map(r =>
    `<tr><td>#${r[0]}</td><td>${r[1]}</td><td><strong>${r[2]}</strong></td><td>$${r[3] ?? '0.00'}</td><td style="color:#6ee7b7;">$${r[4]}</td><td><code>${r[5]}</code></td><td>${String(r[6]).slice(0, 19)}</td></tr>`
  ).join('');
}

initDashboard();
</script>
</body>
</html>
"""

class DemoHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def send_json(self, payload):
        body = json.dumps(payload, default=str).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)

        if parsed.path == "/":
            body = HTML_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        elif parsed.path == "/api/init":
            conn = psycopg2.connect(**DB_ADMIN)
            cur = conn.cursor()
            counts = {}
            for tbl in ["customers", "vehicles", "mechanics", "service_history", "payments"]:
                cur.execute(f"SELECT COUNT(*) FROM {tbl};")
                counts[tbl] = cur.fetchone()[0]
            cur.execute("SELECT audit_id, payment_id, action_type, old_amount, new_amount, changed_by, changed_at FROM payment_audit_log ORDER BY audit_id DESC LIMIT 8;")
            audit = cur.fetchall()
            cur.close()
            conn.close()
            self.send_json({"counts": counts, "benchmarks": parse_benchmark_files(), "audit": audit})

        elif parsed.path == "/api/query":
            qname = params.get("name", ["q1"])[0]
            val = int(params.get("param", ["42"])[0])
            conn = psycopg2.connect(**DB_ADMIN)
            cur = conn.cursor()

            if qname == "q3":
                sql = "SELECT TO_CHAR(month, 'YYYY-MM') AS month, service_name, total_revenue FROM mv_monthly_revenue ORDER BY month DESC, total_revenue DESC LIMIT 12;"
                cols = ["Month", "Service Type", "Total Revenue ($)"]
                args = ()
            elif qname == "q5":
                sql = """SELECT c.customer_id, c.full_name, c.email, SUM(p.amount) AS total_spent
                         FROM customers c JOIN vehicles v ON c.customer_id = v.customer_id
                         JOIN service_history sh ON v.vehicle_id = sh.vehicle_id
                         JOIN payments p ON sh.history_id = p.history_id
                         GROUP BY c.customer_id, c.full_name, c.email ORDER BY total_spent DESC LIMIT %s;"""
                cols = ["Customer ID", "Full Name", "Email", "Total Spent ($)"]
                args = (min(val, 50),)
            else:
                sql = """SELECT sh.service_date, st.service_name, m.full_name, sh.mileage_at_service
                         FROM service_history sh
                         JOIN service_types st ON sh.service_type_id = st.service_type_id
                         JOIN mechanics m ON sh.mechanic_id = m.mechanic_id
                         WHERE sh.vehicle_id = %s ORDER BY sh.service_date DESC;"""
                cols = ["Service Date", "Service Type", "Mechanic", "Mileage"]
                args = (val,)

            t0 = time.perf_counter()
            cur.execute(sql, args)
            rows = cur.fetchall()
            ms = round((time.perf_counter() - t0) * 1000, 3)

            cur.execute("EXPLAIN (ANALYZE, BUFFERS) " + sql, args)
            plan = "\n".join(r[0] for r in cur.fetchall())
            cur.close()
            conn.close()
            self.send_json({"columns": cols, "rows": rows, "ms": ms, "plan": plan})

        elif parsed.path == "/api/concurrency":
            mode = params.get("mode", ["unsafe"])[0]
            clients = min(int(params.get("clients", ["32"])[0]), 64)

            conn = psycopg2.connect(**DB_ADMIN)
            cur = conn.cursor()
            cur.execute("DELETE FROM appointments;")
            cur.execute("ALTER TABLE appointments DROP CONSTRAINT IF EXISTS no_overlapping_mechanic_appts;")
            if mode == "exclude":
                cur.execute("""ALTER TABLE appointments ADD CONSTRAINT no_overlapping_mechanic_appts
                               EXCLUDE USING gist (mechanic_id WITH =, tsrange(start_time, end_time) WITH &&)
                               WHERE (status = 'SCHEDULED');""")
            conn.commit()
            cur.close()
            conn.close()

            def book(_):
                c = psycopg2.connect(**DB_ADMIN)
                if mode == "serializable":
                    c.set_isolation_level(psycopg2.extensions.ISOLATION_LEVEL_SERIALIZABLE)
                cr = c.cursor()
                try:
                    if mode == "for_update":
                        cr.execute("SELECT mechanic_id FROM mechanics WHERE mechanic_id = 1 FOR UPDATE;")
                    cr.execute("""SELECT COUNT(*) FROM appointments
                                  WHERE mechanic_id = 1 AND start_time < '2026-12-01 11:00:00'
                                  AND end_time > '2026-12-01 10:00:00' AND status = 'SCHEDULED';""")
                    if cr.fetchone()[0] == 0:
                        time.sleep(0.02)
                        cr.execute("""INSERT INTO appointments (vehicle_id, mechanic_id, service_type_id, start_time, end_time)
                                      VALUES (1, 1, 1, '2026-12-01 10:00:00', '2026-12-01 11:00:00');""")
                        c.commit()
                        return "BOOKED"
                    c.rollback()
                    return "REJECTED"
                except Exception:
                    c.rollback()
                    return "ERROR"
                finally:
                    cr.close()
                    c.close()

            t0 = time.perf_counter()
            with ThreadPoolExecutor(max_workers=clients) as ex:
                outcomes = list(ex.map(book, range(clients)))
            ms = round((time.perf_counter() - t0) * 1000, 1)
            self.send_json({
                "booked": outcomes.count("BOOKED"),
                "rejected": outcomes.count("REJECTED"),
                "errors": outcomes.count("ERROR"),
                "ms": ms,
                "outcomes": outcomes
            })

        elif parsed.path == "/api/security":
            action = params.get("action", ["update_pay"])[0]
            c_app = psycopg2.connect(**DB_APP)
            cr_app = c_app.cursor()
            blocked = False
            try:
                if action == "delete_pay":
                    cr_app.execute("DELETE FROM payments WHERE payment_id = 1;")
                    c_app.commit()
                    msg = "Deleted!"
                elif action == "tamper_audit":
                    cr_app.execute("DELETE FROM payment_audit_log;")
                    c_app.commit()
                    msg = "Tampered!"
                else:
                    cr_app.execute("UPDATE payments SET amount = ROUND((amount + 10.00)::numeric, 2) WHERE payment_id = 1;")
                    c_app.commit()
                    msg = "AUTHORIZED: Updated Payment #1 (+$10.00) as vehiclebay_app. SECURITY DEFINER trigger logged the change automatically!"
            except Exception as e:
                c_app.rollback()
                blocked = True
                msg = f"DEFENDED BY POSTGRESQL: {str(e).splitlines()[0]}"
            finally:
                cr_app.close()
                c_app.close()

            c_adm = psycopg2.connect(**DB_ADMIN)
            cr_adm = c_adm.cursor()
            cr_adm.execute("SELECT audit_id, payment_id, action_type, old_amount, new_amount, changed_by, changed_at FROM payment_audit_log ORDER BY audit_id DESC LIMIT 8;")
            logs = cr_adm.fetchall()
            cr_adm.close()
            c_adm.close()
            self.send_json({"message": msg, "blocked": blocked, "logs": logs})

if __name__ == "__main__":
    print("VehicleBay Studio running at http://localhost:8000 (Press Ctrl+C to stop)")
    HTTPServer(("localhost", 8000), DemoHandler).serve_forever()