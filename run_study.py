"""Reset ONLY the dedicated VehicleBay Docker database and run query experiments."""
import argparse, csv, json, platform, subprocess, sys, time, statistics, math
from vb_common import ROOT, RESULTS, connect, sqlfile
from psycopg2 import sql

def measure(cur, query, repeats):
    cur.execute('EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) '+query)
    values=[]
    for _ in range(repeats):
        cur.execute('EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) '+query)
        plan=cur.fetchone()[0][0]; values.append(plan['Execution Time'])
    return statistics.median(values), sorted(values)[math.ceil(.95*len(values))-1], values, plan

def main():
    p=argparse.ArgumentParser(); p.add_argument('--scale',type=int,default=10000); p.add_argument('--repeats',type=int,default=30); p.add_argument('--reset',action='store_true'); a=p.parse_args()
    if not a.reset or not 10000<=a.scale<=5000000 or a.repeats<2: p.error('Use --reset, scale 10000–5000000, repeats >= 2. Dedicated synthetic database only.')
    import os
    RESULTS.mkdir(exist_ok=True)
    label={10000:'10k',100000:'100k',1000000:'1m'}.get(a.scale,str(a.scale))
    with connect() as c, c.cursor() as cur:
        cur.execute('DROP SCHEMA public CASCADE; CREATE SCHEMA public; REVOKE CREATE ON SCHEMA public FROM PUBLIC;')
        sqlfile(cur,'01_schema/schema.sql')
    subprocess.run([sys.executable,str(ROOT/'02_data_gen/generate_data.py'),str(a.scale)],check=True)
    queries=[x.strip().rstrip(';') for x in (ROOT/'03_performance/queries.sql').read_text().split('EXPLAIN (ANALYZE, BUFFERS)')[1:]]
    queries=[q.split('-- Q')[0].strip().rstrip(';') for q in queries]
    rows=[]; plans={}; meta={}
    with connect() as c, c.cursor() as cur:
        cur.execute('SELECT version()'); meta['postgres']=cur.fetchone()[0]; meta.update(host=platform.platform(),processor=platform.processor(),seed=42,scale=a.scale,repeats=a.repeats,warmup='one execution per query/configuration',docker_limits='2 CPUs, 2 GB if supplied compose used')
        for table in ['customers','vehicles','mechanics','service_types','appointments','service_history','payments']:
            cur.execute(sql.SQL('SELECT count(*) FROM {}').format(sql.Identifier(table))); meta[table]=cur.fetchone()[0]
        assert meta['service_history']==meta['payments']==meta['appointments']==a.scale
        cur.execute("SELECT count(*) FROM appointments WHERE mechanic_id=5 AND start_time >= '2026-11-15' AND start_time < '2026-11-16' AND status='SCHEDULED'"); assert cur.fetchone()[0]>0
        cur.execute('ANALYZE')
        def record(stage,name,q):
            med,p95,raw,plan=measure(cur,q,a.repeats); rows.append([stage,name,med,p95,json.dumps(raw)]); plans[stage+'_'+name]=plan; print(stage,name,round(med,3),flush=True); return med
        for stage in ['baseline','optimized']:
            if stage=='optimized': sqlfile(cur,'03_performance/optimizations.sql'); cur.execute('ANALYZE')
            times=[record(stage,f'Q{i}',q) for i,q in enumerate(queries,1)]
            (RESULTS/f'{stage}_{label}.txt').write_text('p50 execution times (ms)\n'+''.join(f'Execution Time: {v:.6f} ms\n' for v in times))
        record('materialized','Q3','SELECT month,service_name,total_revenue FROM mv_monthly_revenue ORDER BY month DESC,total_revenue DESC')
        record('materialized','Q5','SELECT customer_id,full_name,total_spent FROM mv_customer_spending ORDER BY total_spent DESC,customer_id LIMIT 10')
        for view in ['mv_monthly_revenue','mv_customer_spending']:
            t=time.perf_counter(); cur.execute('REFRESH MATERIALIZED VIEW '+view); meta[view+'_refresh_ms']=(time.perf_counter()-t)*1000
        cur.execute('CREATE TABLE payments_partitioned (LIKE payments INCLUDING DEFAULTS) PARTITION BY RANGE(paid_at)')
        cur.execute("SELECT DISTINCT date_trunc('month',paid_at)::date FROM payments ORDER BY 1")
        for i,(month,) in enumerate(cur.fetchall()):
            cur.execute(sql.SQL('CREATE TABLE {} PARTITION OF payments_partitioned FOR VALUES FROM (%s) TO (%s)').format(sql.Identifier(f'payments_part_{i}')),(month, __import__('datetime').date(month.year+(month.month==12),month.month%12+1,1)))
        cur.execute('INSERT INTO payments_partitioned SELECT * FROM payments; ANALYZE payments_partitioned')
        record('partitioned','Q3',queries[2].replace('FROM payments p','FROM payments_partitioned p'))
        record('alternative','Q4',"SELECT c.customer_id,c.full_name,c.email FROM customers c WHERE EXISTS (SELECT 1 FROM vehicles v WHERE v.customer_id=c.customer_id AND NOT EXISTS (SELECT 1 FROM service_history sh WHERE sh.vehicle_id=v.vehicle_id AND sh.service_date >= DATE '2026-12-03' - INTERVAL '180 days'))")
        cur.execute("SELECT 1 FROM pg_roles WHERE rolname='vehiclebay_app'")
        if cur.fetchone(): cur.execute('ALTER ROLE vehiclebay_app LOGIN PASSWORD %s',(os.environ['VB_APP_PASSWORD'],))
        else: cur.execute('CREATE ROLE vehiclebay_app LOGIN PASSWORD %s',(os.environ['VB_APP_PASSWORD'],))
        sqlfile(cur,'05_security/security.sql')
        cur.execute('ALTER TABLE appointments ADD CONSTRAINT no_overlapping_mechanic_appts EXCLUDE USING gist (mechanic_id WITH =, tsrange(start_time,end_time) WITH &&) WHERE (status = \'SCHEDULED\')')
    with (RESULTS/f'query_metrics_{label}.csv').open('w',newline='') as f:
        w=csv.writer(f); w.writerow(['stage','query','p50_ms','p95_ms','samples_ms']); w.writerows(rows)
    (RESULTS/f'plans_{label}.json').write_text(json.dumps(plans,indent=2)); (RESULTS/f'environment_{label}.json').write_text(json.dumps(meta,indent=2)); print('Finished',label)
if __name__=='__main__': main()
