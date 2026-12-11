import argparse, json, math, random, sys, threading, time, uuid, statistics
from datetime import datetime, timedelta
from pathlib import Path
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vb_common import connect, RESULTS
MODES = ['unsafe','unique','exclude','for_update','serializable']
SCENARIOS = ['hot','partial','mixed','disjoint']

def workload(n, scenario, seed):
    # Same requests for every strategy at a given seed.
    if scenario == 'hot': jobs = [(1,0,60)] * n
    elif scenario == 'partial': jobs = [(1,i*5,i*5+60) for i in range(n)]
    elif scenario == 'mixed': jobs = [(1,0,60) if i%4==0 else (2+i%7, (i//7)*60, (i//7+1)*60) for i in range(n)]
    else: jobs = [(1+i%8,(i//8)*60,(i//8+1)*60) for i in range(n)]
    random.Random(seed).shuffle(jobs)
    return jobs

def run(clients, mode, scenario='hot', delay_ms=20, seed=42, source='live'):
    if mode not in MODES or scenario not in SCENARIOS or not 1<=clients<=64 or delay_ms not in (0,20) or source not in ('live','benchmark'):
        raise ValueError('Invalid experiment configuration')
    name = 'vb_lab_'+uuid.uuid4().hex
    locks = name+'_locks'
    jobs = workload(clients,scenario,seed)
    barrier = threading.Barrier(clients, timeout=60)
    base = datetime(2026,12,1,10)
    with closing(connect()) as c, c, c.cursor() as q:
        q.execute(f'CREATE TABLE {name} (id int PRIMARY KEY, mechanic_id int NOT NULL, start_time timestamp NOT NULL, end_time timestamp NOT NULL, CHECK(start_time < end_time))')
        q.execute(f'CREATE TABLE {locks} (mechanic_id int PRIMARY KEY)')
        q.execute(f'INSERT INTO {locks} SELECT generate_series(1,8)')
        if mode=='unique': q.execute(f'ALTER TABLE {name} ADD UNIQUE(mechanic_id,start_time)')
        if mode=='exclude': q.execute(f'ALTER TABLE {name} ADD EXCLUDE USING gist(mechanic_id WITH =, tsrange(start_time,end_time) WITH &&)')
    def book(i):
        t=time.perf_counter(); retries=deadlocks=0; outcome='ERROR'; code=None; reason='connection or barrier failure'
        m,a,b=jobs[i]; start=base+timedelta(minutes=a); end=base+timedelta(minutes=b)
        try:
            with closing(connect()) as c:
                c.set_session(isolation_level='SERIALIZABLE' if mode=='serializable' else 'READ COMMITTED')
                with c.cursor() as q: q.execute("SET statement_timeout='30s'")
                c.commit()
                barrier.wait()
                for attempt in range(4):
                    try:
                        with c.cursor() as q:
                            if mode=='for_update': q.execute(f'SELECT mechanic_id FROM {locks} WHERE mechanic_id=%s FOR UPDATE',(m,))
                            q.execute(f'SELECT EXISTS(SELECT 1 FROM {name} WHERE mechanic_id=%s AND start_time < %s AND end_time > %s)',(m,end,start))
                            if q.fetchone()[0]:
                                c.rollback(); outcome='REJECTED'; reason='availability'; break
                            if delay_ms: time.sleep(delay_ms/1000)
                            q.execute(f'INSERT INTO {name} VALUES (%s,%s,%s,%s)',(i,m,start,end))
                        c.commit(); outcome='BOOKED'; reason='committed'; break
                    except Exception as e:
                        c.rollback(); code=getattr(e,'pgcode',None)
                        if code=='40P01': deadlocks+=1
                        if code in ('40001','40P01') and attempt<3:
                            retries+=1; time.sleep(.005*(attempt+1)); continue
                        outcome='REJECTED' if code in ('23505','23P01') else 'ERROR'; reason='constraint' if outcome=='REJECTED' else 'database error'; break
        except Exception as e:
            code=getattr(e,'pgcode',None) or type(e).__name__
            barrier.abort()
        return dict(id=i,mechanic_id=m,start=start.isoformat(),end=end.isoformat(),outcome=outcome,reason=reason,ms=(time.perf_counter()-t)*1000,retries=retries,deadlocks=deadlocks,error_code=code)
    try:
        t=time.perf_counter()
        with ThreadPoolExecutor(max_workers=clients) as ex: details=list(ex.map(book,range(clients)))
        elapsed=time.perf_counter()-t
        with closing(connect()) as c,c,c.cursor() as q:
            q.execute(f'SELECT a.id,b.id FROM {name} a JOIN {name} b ON a.id<b.id AND a.mechanic_id=b.mechanic_id AND a.start_time<b.end_time AND b.start_time<a.end_time')
            pairs=q.fetchall()
            q.execute(f'SELECT id FROM {name}'); committed={r[0] for r in q.fetchall()}
        conflict_ids={i for p in pairs for i in p}
        for d in details: d['conflict']=d['id'] in conflict_ids
        outcomes=[d['outcome'] for d in details]; booked=len(committed)
        if committed != {d['id'] for d in details if d['outcome']=='BOOKED'}: raise RuntimeError('Committed rows do not match client outcomes')
        result=dict(run_id=name,scenario=scenario,delay_ms=delay_ms,seed=seed,source=source,mode=mode,clients=clients,booked=booked,rejected=outcomes.count('REJECTED'),errors=outcomes.count('ERROR'),ms=elapsed*1000,outcomes=outcomes,tps=booked/elapsed,requests_per_sec=clients/elapsed,nonconflicting_bookings=booked-len(conflict_ids),conflicting_bookings=len(conflict_ids),p95_ms=sorted(d['ms'] for d in details)[math.ceil(.95*clients)-1],retries=sum(d['retries'] for d in details),deadlocks=sum(d['deadlocks'] for d in details),overlap_pairs=len(pairs),details=details)
        RESULTS.mkdir(exist_ok=True)
        with (RESULTS/f'concurrency_v2_{source}.jsonl').open('a',encoding='utf-8') as f: f.write(json.dumps(result)+'\n')
        return result
    finally:
        with closing(connect()) as c,c,c.cursor() as q: q.execute(f'DROP TABLE IF EXISTS {name}, {locks}')

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--all',action='store_true'); p.add_argument('--clients',type=int,default=32); p.add_argument('--mode',choices=MODES,default='unsafe'); p.add_argument('--scenario',choices=SCENARIOS,default='hot'); p.add_argument('--delay-ms',type=int,choices=[0,20],default=20); p.add_argument('--both-delays',action='store_true'); p.add_argument('--trials',type=int,default=10); a=p.parse_args()
    if a.trials<1: p.error('trials must be positive')
    configs=[(n,m,s,d) for n in ([1,8,32,64] if a.all else [a.clients]) for m in (MODES if a.all else [a.mode]) for s in (SCENARIOS if a.all else [a.scenario]) for d in ([0,20] if a.both_delays else [a.delay_ms])]
    summaries=[]
    for n,m,s,d in configs:
        rows=[]
        for trial in range(a.trials):
            r=run(n,m,s,d,42+trial,'benchmark'); rows.append(r); print(json.dumps({k:v for k,v in r.items() if k not in ('details','outcomes')}),flush=True)
        summaries.append(dict(clients=n,mode=m,scenario=s,delay_ms=d,trials=a.trials,**{k+'_median':statistics.median(r[k] for r in rows) for k in ('booked','rejected','errors','overlap_pairs','p95_ms','requests_per_sec','tps','retries','deadlocks')},trials_with_overlaps=sum(r['overlap_pairs']>0 for r in rows),trials_with_errors=sum(r['errors']>0 for r in rows)))
    path=RESULTS/f'concurrency_v2_summary_{uuid.uuid4().hex[:8]}.json'; path.write_text(json.dumps(summaries,indent=2)); print('Summary:',path)
