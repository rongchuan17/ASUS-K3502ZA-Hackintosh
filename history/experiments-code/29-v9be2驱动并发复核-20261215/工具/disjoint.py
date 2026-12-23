from mix421 import *
from xepm import watts
def test(d,tag,arm,depth,N):
 for _ in range(35):
  a=rapl()
  if a['temp']<=88:break
  time.sleep(1)
 else:raise RuntimeError('thermal')
 path=d/(tag+'.csv')
 result=sp.run([scripts/'disjoint',str(N),str(depth),path],env=v.dc.clean_env(env(arm)),capture_output=True,text=True,timeout=45)
 b=rapl()
 log=result.stdout+result.stderr
 (d/(tag+'.log')).write_text(log)
 print(tag,result.stdout[:220],flush=True)
 check(result.returncode==0,(result.returncode,log[-420:]))
 ver='v4.17' if arm=='A' else 'v4.21'
 check(re.findall(r'v9mtlinitfix (v[0-9.]+):[^ ]+ pid=\d+\] installed hooks',log)==[ver],'driver')
 x=v._parse_kv_metrics(next(t for t in log.splitlines() if t.startswith('DISJOINT')))
 arows=rows(path)
 check(len(arows)==x['jobs']==x['handoffs']==N*2 and x['depth']==depth,'work')
 check(not any(x[k] for k in ('err','wrong','oom','active','pending','split_tmo')),'results')
 check(all(0<y['enter']<=min(y['completed'],y['returned']) for y in arows),'times')
 x.update(tag=tag,arm=arm,ver=ver,**watts(a,b),start=a['temp'],end=b['temp'])
 streams=[]
 for engine,prefix in enumerate(['draw','compute']):
  q=[z for z in arows if z['engine']==engine]
  check(len(q)==N and all(t['id']==i for i,t in enumerate(q)),'stream')
  streams.append((q[0]['enter'],max(t['completed'] for t in q)))
  x[prefix+'_submit99']=pct([t['returned']-t['enter'] for t in q],.99)
  x[prefix+'_lag99']=pct([t['completed']-t['enter'] for t in q],.99)
  x[prefix+'_out']=round(sum(max(0,t['completed']-t['returned']) for t in q)/x['elapsed_ms'],3)
 x['both_ms']=round(min(b for a,b in streams)-max(a for a,b in streams),3)
 check(x['both_ms']>0 and b['temp']<b['tj']-3,'overlap/temperature')
 save(d/(tag+'.json'),x)
 return x
if __name__=='__main__':
 d=out/sys.argv[1];d.mkdir()
 save(d/'start.json',verify(16))
 results=[]
 try:
  for depth in [8,3]:
   for arm in sys.argv[2]:
    results.append(test(d,'%02d%s'%(len(results)+1,arm),arm,depth,int(sys.argv[3])))
    table(d/'results.csv',results)
    time.sleep(1.5)
   verify(16)
 finally:save(d/'end.json',verify(16))
