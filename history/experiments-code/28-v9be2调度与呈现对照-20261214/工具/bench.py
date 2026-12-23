from base import *
from xepm import watts
def trial(d,tag,n,depth,arm,amount=2880):
 for _ in range(36):
  a=rapl()
  if a['temp']<=89:break
  time.sleep(.75)
 else:raise RuntimeError('temperature above start limit')
 env={'V9MTL_INITFIX_LOG':'1'}
 if arm=='B':env.update(V9MTL_MQ_PACE='4')
 if arm=='C':
  lib=tool.parent/'候选/metal-v420/libv9mtlinitfix.dylib'
  env.update(V9MTL_V420_FORCE='1',V9MTL_INITFIX_DISABLE='1',V9MTL_STATS_PATH=str(lib),DYLD_INSERT_LIBRARIES=str(lib))
 check(arm in 'ABC' and amount%(depth*n)==0,'arm')
 path=d/(tag+'.csv')
 p=sp.run([tool/('parallel%d'%n),str(amount//(depth*n)),str(depth),path],env=v.dc.clean_env(env),capture_output=True,text=True,timeout=35)
 b=rapl()
 log=p.stdout+p.stderr
 (d/(tag+'.log')).write_text(log)
 check(p.returncode==0,('exit',p.returncode,log[-320:]))
 ver='v4.20' if arm=='C' else 'v4.17'
 check(len(re.findall(r'v9mtlinitfix '+re.escape(ver)+r':[^ ]+ pid=\d+\] installed hooks',log))==1,'version')
 def fields(prefix):return v._parse_kv_metrics(next(x for x in log.splitlines() if x.startswith(prefix)))
 x=fields('P104_GEN_V3');x.update(fields('DRIVER'))
 check(x['kernel_clean']==x['cb_exact']==x['counters_valid']==x['boot_matched']==1 and x['errors']==0 and x['bg_draws']==amount and x['bg_queues']==n and x['depth']==depth,'health')
 check(x['handoffs']==x['cb_checked'] and x['oom']==x['split_tmo']==0,'driver tracking')
 r=rows(path)
 check(len(r)==amount and all(0<y['start']<=min(y['returned'],y['completed']) for y in r),'timestamps')
 # Interval after commit returns and before handler entry. Does not imply simultaneous hardware execution.
 events=sorted((t,delta) for y in r if y['completed']>y['returned'] for t,delta in [(y['returned'],1),(y['completed'],-1)])
 peak=count=0
 for t,delta in events:
  count+=delta;peak=max(peak,count)
 check(count==0 and peak<=n*depth,'concurrency')
 x.update(tag=tag,arm=arm,driver=ver,**watts(a,b),t0=a['temp'],t1=b['temp'],bg_s=round(amount*1000/x['elapsed_ms'],1),fg_s=round(1000*x['fg_frames']/x['elapsed_ms'],1),mean_out=round(sum(max(0,y['completed']-y['returned']) for y in r)/x['elapsed_ms'],3),peak_out=peak,commit99=pct([y['returned']-y['start'] for y in r],.99),callback99=pct([y['completed']-y['start'] for y in r],.99),early_cb=sum(y['completed']<=y['returned'] for y in r))
 save(d/(tag+'.json'),x)
 print(tag,n,depth,*[x[k] for k in ('waits','timeouts','split','mean_out','peak_out','commit99','bg_s','fg_s','p99_ms','pkg','t1')],flush=True)
 check(b['temp']<b['tj']-3,'heat')
 return x
if __name__=='__main__':
 d=out/sys.argv[1];d.mkdir()
 save(d/'before.json',verify(16))
 records=[]
 try:
  for n,depth in [(4,4),(2,4),(4,6)]:
   for arm in sys.argv[2]:
    records.append(trial(d,'%02d%s'%(len(records)+1,arm),n,depth,arm))
    time.sleep(1.7)
  table(d/'results.csv',records)
 finally:save(d/'after.json',verify(16))
