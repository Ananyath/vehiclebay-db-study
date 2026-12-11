import sys,json,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from vb_common import connect,RESULTS
checks=[]
for name,query,args,expected in [
 ('delete payment','DELETE FROM payments WHERE payment_id=1',(), '42501'),
 ('read audit','SELECT * FROM payment_audit_log',(), '42501'),
 ('delete audit','DELETE FROM payment_audit_log',(), '42501'),
 ('invalid foreign key','INSERT INTO appointments(vehicle_id,mechanic_id,service_type_id,start_time,end_time) VALUES(-1,1,1,\'2026-01-01\',\'2026-01-02\')',(),'23503'),
 ('negative payment','UPDATE payments SET amount=-1 WHERE payment_id=1',(),'23514'),
 ('parameter binding','SELECT customer_id FROM customers WHERE email=%s',("' OR 1=1 --",),None),
 ('authorized update','UPDATE payments SET amount=amount+1 WHERE payment_id=1',(),None)]:
    with connect(True) as c,c.cursor() as q:
        code=None
        try:
            q.execute(query,args)
            if name=='parameter binding': assert q.fetchall()==[]
            c.commit()
        except Exception as e: code=getattr(e,'pgcode',None) or type(e).__name__; c.rollback()
        checks.append(dict(test=name,expected=expected,actual=code,passed=code==expected and (code is not None or expected is None)))
with connect() as c,c.cursor() as q:
    q.execute("SELECT count(*) FROM payment_audit_log WHERE payment_id=1 AND changed_by='vehiclebay_app'"); checks.append(dict(test='audit recorded',passed=q.fetchone()[0]>0))
    q.execute('REFRESH MATERIALIZED VIEW mv_monthly_revenue; REFRESH MATERIALIZED VIEW mv_customer_spending')
    q.execute('SAVEPOINT fk_test')
    try: q.execute('DELETE FROM customers WHERE customer_id=(SELECT customer_id FROM vehicles LIMIT 1)'); code=None
    except Exception as e: code=e.pgcode
    q.execute('ROLLBACK TO SAVEPOINT fk_test'); checks.append(dict(test='dependent customer deletion',passed=code=='23503'))
    overhead=[]
    for enabled in [False,True]*3:
        q.execute('SAVEPOINT overhead'); q.execute('ALTER TABLE payments '+('ENABLE' if enabled else 'DISABLE')+' TRIGGER trg_payment_audit')
        t=time.perf_counter(); q.execute('UPDATE payments SET amount=amount+1 WHERE payment_id<=1000'); n=q.rowcount; elapsed=time.perf_counter()-t
        overhead.append(dict(audit=enabled,rows=n,seconds=elapsed,rows_per_second=n/elapsed)); q.execute('ROLLBACK TO SAVEPOINT overhead')
    # Update timing excludes commit and trigger DDL; rollback preserves data.
result=dict(checks=checks,write_statement_overhead=overhead)
(RESULTS/'security.json').write_text(json.dumps(result,indent=2)); print(json.dumps(result,indent=2))
if not all(x['passed'] for x in checks): sys.exit(1)
