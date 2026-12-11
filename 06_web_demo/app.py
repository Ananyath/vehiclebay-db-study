import csv
import json
from datetime import date, timedelta
from contextlib import closing
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse
import psycopg2

import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from vb_common import settings
DB_ADMIN = settings()
DB_APP = settings(True)
import importlib.util
spec = importlib.util.spec_from_file_location('booking',Path(__file__).resolve().parents[1]/'04_concurrency/test_booking.py')
booking = importlib.util.module_from_spec(spec)
spec.loader.exec_module(booking)

def parse_benchmark_files():
    out = {}
    for label in ('10k', '100k', '1M'):
        path = Path(__file__).resolve().parents[1] / 'results' / f'query_metrics_{label.lower()}.csv'
        if path.exists():
            with path.open(newline='', encoding='utf-8-sig') as f:
                rows = list(csv.DictReader(f))
            stages = {}
            for r in rows:
                stages.setdefault(r['stage'], {})[r['query']] = {k: float(r[k]) for k in ('p50_ms','p95_ms')}
            out[label] = stages
    return out

HTML_PAGE = r"""<!DOCTYPE html>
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
  <div class="badge"><span class="dot"></span> <span id="dbStatus">Connecting to PostgreSQL...</span></div>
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
        <h2>Baseline vs. Indexed Query Execution Time</h2>
        <div class="controls" style="margin:0;">
          <select id="axis" onchange="renderBenchmark(currentScale)"><option value="logarithmic">Logarithmic axis</option><option value="linear">Linear axis</option></select><select id="metric" onchange="renderBenchmark(currentScale)"><option value="p50_ms">p50 (median)</option><option value="p95_ms">p95</option></select><button class="btn" onclick="setScale('10k')">10,000 Rows</button>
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
      <h2 style="margin-top:24px">Separate optimization experiments</h2>
      <p>Materialized view read timings exclude refresh costs. Partitioned copy is a separate experimental stage.</p>
      <div class="table-wrap"><table><thead><tr><th>Query</th><th>Technique</th><th>Baseline (ms)</th><th>Alternative (ms)</th><th>Outcome</th></tr></thead><tbody id="altTable"></tbody></table></div>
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
            <option value="q2">Q2: Mechanic Daily Schedule</option>
            <option value="q3">Q3: Monthly Revenue (standard SQL)</option>
            <option value="q3mv">Q3: Monthly Revenue (materialized view)</option>
            <option value="q4">Q4: Overdue Customers (standard SQL)</option>
            <option value="q4alt">Q4: Overdue Customers (EXISTS rewrite)</option>
            <option value="q5">Q5: Top Customers by Spending (Join + Group)</option>
          <option value="q5mv">Q5: Top Customers (materialized view)</option>
          </select>
          <input type="date" id="qDate" value="2026-11-15" style="display:none" aria-label="Appointment date">
          <input type="number" id="qParam" value="42" min="1" max="333333" style="width:130px;" aria-label="Query parameter" placeholder="Vehicle ID">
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
        <h2>Concurrency Lab — Booking Integrity and Throughput</h2>
        <div class="controls" style="margin:0;">
          <label style="font-size:0.85rem; color:var(--muted);">Concurrent Clients:</label>
          <select id="scenario"><option value="hot">Same slot</option><option value="partial">Overlapping intervals</option><option value="mixed">Mixed workload</option><option value="disjoint">No overlapping requests</option></select><select id="delay"><option value="20">20 ms induced delay</option><option value="0">No induced delay</option></select><select id="clientCount">
            <option value="1">1 Thread</option>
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
        <button class="btn btn-success" onclick="simConcurrency('unique')">5. Fixed-slot UNIQUE</button>
      </div>
      <div id="concBanner" class="alert alert-ok">Choose a concurrency strategy above to launch parallel database connections.</div>
      <div class="thread-grid" id="threadGrid"></div>
      <p style="font-size:0.8rem; color:var(--muted); margin:0;">
        Green = committed without overlaps; Red = committed and involved in an overlap; Gray = rejected; Yellow = error. Live runs are saved separately from benchmarks.</p>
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
        <div class="card-header"><h2>Live Access-Protected Audit Trail (payment_audit_log)</h2></div>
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
  document.getElementById("dbStatus").textContent="Connected to PostgreSQL (vehiclebay)";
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

function outcome(b,o) {
  return o < b ? `<span style="color:#6ee7b7">${(b/o).toFixed(2)}x speedup</span>` : o > b ? `<span style="color:#fca5a5">${((o/b-1)*100).toFixed(1)}% higher latency</span>` : 'Unchanged';
}
function renderBenchmark(scale) {
  const d = benchData[scale]; if (!d) return;
  const metric = document.getElementById('metric').value;
  const axis = document.getElementById('axis').value;
  const keys = ['Q1','Q2','Q3','Q4','Q5'];
  const labels = ['Q1: Vehicle History','Q2: Mech Schedule','Q3: Monthly Revenue','Q4: Overdue Customers','Q5: Top Customers'];
  const techs = ['Composite history index','Partial mechanic/time index','Standard indexed configuration','Composite history index','Vehicles customer index'];
  const base = keys.map(k=>d.baseline[k][metric]);
  const opt = keys.map(k=>d.optimized[k][metric]);
  document.getElementById('benchTable').innerHTML = labels.map((l,i)=>`<tr><td>${l}</td><td>${techs[i]}</td><td>${base[i].toFixed(3)}</td><td>${opt[i].toFixed(3)}</td><td>${outcome(base[i],opt[i])}</td></tr>`).join('');
  document.getElementById('altTable').innerHTML = [['materialized','Q3','Materialized view'],['materialized','Q5','Materialized view'],['partitioned','Q3','Partitioned payments'],['alternative','Q4','EXISTS rewrite']].filter(([stage,k])=>d[stage]?.[k]).map(([stage,k,name])=>{const b=d.baseline[k][metric],o=d[stage][k][metric];return `<tr><td>${k}</td><td>${name}</td><td>${b.toFixed(3)}</td><td>${o.toFixed(3)}</td><td>${outcome(b,o)}</td></tr>`}).join('');
  if(chartInstance) chartInstance.destroy();
  chartInstance = new Chart(document.getElementById('benchChart'), {type:'bar',data:{labels,datasets:[{label:'Baseline (no added indexes)',data:base,backgroundColor:'#b83b40'},{label:'Standard indexed configuration',data:opt,backgroundColor:'#15966c'}]},options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{labels:{color:'#f1f5f9'}}},scales:{x:{ticks:{color:'#94a3b8'}},y:{type:axis,beginAtZero:axis==='linear',ticks:{color:'#94a3b8'},title:{display:true,text:metric+' — execution time (ms), '+axis,color:'#94a3b8'}}}}});
}
function toggleParamInput() {
 const q=document.getElementById('qSelect').value, inp=document.getElementById('qParam');
 inp.style.display=['q1','q2','q5','q5mv'].includes(q)?'inline-block':'none';
 document.getElementById('qDate').style.display=q==='q2'?'inline-block':'none';
 inp.value=q==='q1'?42:q==='q2'?5:10;
 inp.placeholder=q==='q1'?'Vehicle ID':q==='q2'?'Mechanic ID':'Top N';
 inp.setAttribute('aria-label',inp.placeholder);
}
async function executeLiveQuery() {
 const q=document.getElementById('qSelect').value, param=document.getElementById('qParam').value, day=document.getElementById('qDate').value;
 const meta=document.getElementById('qMeta'), plan=document.getElementById('explainBox');
 meta.style.display='block'; meta.className='alert alert-ok'; meta.textContent='Running query...'; plan.textContent='Running EXPLAIN...';
 document.getElementById('qHead').replaceChildren(); document.getElementById('qBody').replaceChildren();
 try {
 const res=await fetch('/api/query?'+new URLSearchParams({name:q,param,date:day})); const d=await res.json(); if(!res.ok||d.error) throw Error(d.error||'Query failed');
 meta.textContent=`Returned ${d.count} rows in ${d.ms} ms (execute + fetch preview; showing up to 100 rows). EXPLAIN is a separate execution.`;
 const add=(parent,values,tag)=>{const tr=document.createElement('tr');for(const v of values){const cell=document.createElement(tag);cell.textContent=v??'';tr.append(cell);}parent.append(tr);};
 add(document.getElementById('qHead'),d.columns,'th'); for(const r of d.rows) add(document.getElementById('qBody'),r,'td');
 if(!d.rows.length) add(document.getElementById('qBody'),['No matching rows'],'td'); plan.textContent=d.plan;
 } catch(e){meta.className='alert alert-bad';meta.textContent=e.message;plan.textContent='Query failed';}
}

async function simConcurrency(mode) {
 const n=Number(document.getElementById('clientCount').value), scenario=document.getElementById('scenario').value, delay=document.getElementById('delay').value;
 const grid=document.getElementById('threadGrid'), banner=document.getElementById('concBanner');
 const buttons=document.querySelectorAll('#tab-conc button'); buttons.forEach(b=>b.disabled=true);
 banner.className='alert alert-ok'; banner.textContent='Running '+n+' clients; please wait...'; grid.textContent='';
 try {
 const res=await fetch(`/api/concurrency?mode=${mode}&clients=${n}&scenario=${scenario}&delay=${delay}`); const d=await res.json(); if(d.error) throw Error(d.error);
 for(const r of d.details){const cell=document.createElement('div');cell.className='thread-cell '+(r.outcome==='BOOKED'?(r.conflict?'t-double':'t-booked'):r.outcome==='ERROR'?'t-error':'t-rejected');cell.textContent=r.outcome==='BOOKED'?(r.conflict?'OVERLAP':'OK'):r.outcome==='ERROR'?'ERROR':'REJECT';cell.title=`Client ${r.id+1}, mechanic ${r.mechanic_id}, ${r.start} to ${r.end}; ${r.reason}; retries ${r.retries}; SQLSTATE ${r.error_code||'none'}`;grid.append(cell);}
 banner.className='alert '+(d.overlap_pairs||d.errors?'alert-bad':'alert-ok');
 banner.textContent=`${mode.toUpperCase()} / ${scenario} | Booked=${d.booked} | Rejected=${d.rejected} | Errors=${d.errors} | Overlap pairs=${d.overlap_pairs} | Bookings involved in overlaps=${d.conflicting_bookings} | Non-overlapping bookings=${d.nonconflicting_bookings} | Retries=${d.retries} | Deadlocks=${d.deadlocks} | p95=${d.p95_ms.toFixed(2)} ms | Elapsed=${d.ms.toFixed(2)} ms | Completed requests/sec=${d.requests_per_sec.toFixed(2)} | Committed bookings/sec=${d.tps.toFixed(2)}`;
 } catch(e){banner.className='alert alert-bad';banner.textContent=e.message;} finally {buttons.forEach(b=>b.disabled=false);}
}

async function runSecurity(action) {
  const res = await fetch(`/api/security?action=${action}`);
  const data = await res.json();
  const el = document.getElementById('secAlert');
  el.className = data.passed ? 'alert alert-ok' : 'alert alert-bad';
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

initDashboard().catch(e=>{document.getElementById("dbStatus").textContent="Dashboard initialization failed: "+e.message;});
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
            try:
                qname = params.get('name',['q1'])[0]
                val = int(params.get('param',['42'])[0] or '42')
                if val < 1: raise ValueError('Parameter must be positive')
                root = Path(__file__).resolve().parents[1]
                queries = [q.split('-- Q')[0].strip().rstrip(';') for q in (root/'03_performance/queries.sql').read_text().split('EXPLAIN (ANALYZE, BUFFERS)')[1:]]
                sqls = {f'q{i}':q for i,q in enumerate(queries,1)}
                sqls.update(q3mv='SELECT month,service_name,total_revenue FROM mv_monthly_revenue ORDER BY month DESC,total_revenue DESC', q5mv='SELECT customer_id,full_name,total_spent FROM mv_customer_spending ORDER BY total_spent DESC,customer_id LIMIT %s', q4alt="SELECT c.customer_id,c.full_name,c.email FROM customers c WHERE EXISTS (SELECT 1 FROM vehicles v WHERE v.customer_id=c.customer_id AND NOT EXISTS (SELECT 1 FROM service_history sh WHERE sh.vehicle_id=v.vehicle_id AND sh.service_date >= DATE '2026-12-03' - INTERVAL '180 days'))")
                if qname not in sqls: raise ValueError('Unknown query')
                sql = sqls[qname]; args = ()
                if qname == 'q1': sql=sql.replace('vehicle_id = 42','vehicle_id = %s'); args=(val,)
                elif qname == 'q2':
                    day=date.fromisoformat(params.get('date',['2026-11-15'])[0]); sql=sql.replace('mechanic_id = 5','mechanic_id = %s').replace("'2026-11-15 00:00:00'",'%s').replace("'2026-11-16 00:00:00'",'%s'); args=(val,day,day+timedelta(days=1))
                elif qname == 'q5': sql=sql.replace('LIMIT 10','LIMIT %s'); args=(min(val,50),)
                elif qname == 'q5mv': args=(min(val,50),)
                with closing(psycopg2.connect(**DB_APP)) as conn, conn.cursor() as cur:
                    conn.set_session(readonly=True)
                    t0=time.perf_counter(); cur.execute(sql,args); count=cur.rowcount; cols=[c.name for c in cur.description]; rows=cur.fetchmany(100); ms=round((time.perf_counter()-t0)*1000,3)
                    cur.execute('EXPLAIN (ANALYZE, BUFFERS) '+sql,args); plan='\n'.join(r[0] for r in cur.fetchall())
                self.send_json(dict(columns=cols,rows=rows,count=count,ms=ms,plan=plan))
            except Exception as e:
                self.send_json({'error':str(e)})

        elif parsed.path == "/api/concurrency":
            mode = params.get("mode", ["unsafe"])[0]
            clients = min(int(params.get("clients", ["32"])[0]), 64)

            try:
                self.send_json(booking.run(clients, mode, params.get('scenario',['hot'])[0], int(params.get('delay',['20'])[0])))
            except Exception as e:
                self.send_json({'error':str(e)})

        elif parsed.path == "/api/security":
            action = params.get("action", ["update_pay"])[0]
            c_app = psycopg2.connect(**DB_APP)
            cr_app = c_app.cursor()
            blocked = False
            passed = False
            try:
                if action == "delete_pay":
                    cr_app.execute("DELETE FROM payments WHERE payment_id = 1;")
                    c_app.rollback()
                    msg = "Unexpected DELETE permission; rolled back!"
                elif action == "tamper_audit":
                    cr_app.execute("DELETE FROM payment_audit_log;")
                    c_app.rollback()
                    msg = "Unexpected audit DELETE permission; rolled back!"
                else:
                    cr_app.execute("UPDATE payments SET amount = ROUND((amount + 10.00)::numeric, 2) WHERE payment_id = 1;")
                    c_app.commit()
                    with psycopg2.connect(**DB_ADMIN) as refresh_conn, refresh_conn.cursor() as refresh_cur:
                        refresh_cur.execute("REFRESH MATERIALIZED VIEW mv_monthly_revenue; REFRESH MATERIALIZED VIEW mv_customer_spending")
                    passed = True
                    msg = "AUTHORIZED: Updated Payment #1 (+$10.00) as vehiclebay_app. SECURITY DEFINER trigger logged the change automatically!"
            except Exception as e:
                c_app.rollback()
                blocked = getattr(e, "pgcode", None) == "42501"
                passed = blocked and action in ("delete_pay", "tamper_audit")
                msg = f"Database response: {str(e).splitlines()[0]}"
            finally:
                cr_app.close()
                c_app.close()

            c_adm = psycopg2.connect(**DB_ADMIN)
            cr_adm = c_adm.cursor()
            cr_adm.execute("SELECT audit_id, payment_id, action_type, old_amount, new_amount, changed_by, changed_at FROM payment_audit_log ORDER BY audit_id DESC LIMIT 8;")
            logs = cr_adm.fetchall()
            cr_adm.close()
            c_adm.close()
            self.send_json({"message": msg, "blocked": blocked, "passed": passed, "logs": logs})

if __name__ == "__main__":
    print("VehicleBay Studio running at http://localhost:8000 (Press Ctrl+C to stop)")
    HTTPServer(("localhost", 8000), DemoHandler).serve_forever()