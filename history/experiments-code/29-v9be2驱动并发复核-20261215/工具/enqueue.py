from mix421 import *
def run():
 dest=out/sys.argv[1];dest.mkdir()
 save(dest/'before.json',verify(16))
 records=[]
 try:
  for i,arm in enumerate('ACCA'):
   tag=str(i+1)+arm
   ver='v4.17' if arm=='A' else 'v4.21'
   p=sp.run([scripts/'enqueue',dest/(tag+'.csv')],capture_output=True,text=True,timeout=25,env=v.dc.clean_env(env(arm)))
   log=p.stdout+p.stderr;(dest/(tag+'.log')).write_text(log)
   check(re.findall(r'v9mtlinitfix (v[0-9.]+):[^ ]+ pid=\d+\] installed hooks',log)==[ver],log[-300:])
   check(p.returncode==0 and 'ENQUEUE failures=0' in log,(p.returncode,log[-300:]))
   data=rows(dest/(tag+'.csv'))
   check(len(data)==24 and all(r['tracked']==12 and not any(r[k] for k in ('err','pace_tmo','split_tmo','oom','pending','active')) for r in data),'results')
   for signal in [0,1]:
    alltests=[r for r in data if r['marker']==signal]
    # Exclude invalid interventions, including ones where the handler
    # had already returned before the test could trigger a transition.
    valid=[r for r in alltests if r['observed']==r['waits']==1 and r['enter']<=r['trigger']<min(r['handler_exit'],r['returned'])]
    q=[r['returned']-r['trigger'] for r in valid]
    x=dict(tag=tag,version=ver,marker=signal,total=len(alltests),valid=len(valid),returned_before_release=sum(r['returned']<r['handler_exit'] for r in valid),p50_ms=pct(q,.5) if q else None,p99_ms=pct(q,.99) if q else None)
    print(x,flush=True);records.append(x)
   time.sleep(.6)
  table(dest/'results.csv',records)
 finally:save(dest/'after.json',verify(16))
if __name__=='__main__':run()
