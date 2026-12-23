from daily import *
from xepm import watts
import statistics as stats
def test(folder):
 folder.mkdir()
 checks=checked();save(folder/'start.json',checks)
 order=[(1,1),(1,4),(2,2),(4,1),(4,4)]
 data=[]
 for i,(n,depth) in enumerate(order+order[::-1]):
  for _ in range(20):
   a=rapl()
   if a['temp']<=92:break
   time.sleep(1)
  if a['temp']>92:raise RuntimeError('hot start')
  p=sp.run([str(f/('p104q%d'%n)),str(1440//n//depth),str(depth)],env=v.dc.clean_env(),text=True,stdout=sp.PIPE,stderr=sp.STDOUT,timeout=60)
  b=rapl()
  (folder/(str(i)+'.txt')).write_text(p.stdout)
  line=next(x for x in p.stdout.splitlines() if x.startswith('P104_GEN_V3'))
  x=v._parse_kv_metrics(line)
  assert p.returncode==0 and x['kernel_clean']==x['cb_exact']==x['counters_valid']==x['boot_matched']==1 and x['errors']==0 and x['bg_draws']==1440 and x['bg_queues']==n and x['depth']==depth
  x.update(watts(a,b),start=a['temp'],end=b['temp'],bg_s=round(1440000/x['elapsed_ms'],1),fg_s=round(1000*x['fg_frames']/x['elapsed_ms'],1))
  print(i,n,depth,*[x[k] for k in ('bg_s','fg_s','p50_ms','p99_ms','pkg','start','end')],flush=True)
  data.append(x)
  if b['temp']>=b['tj']-3:raise RuntimeError('heat')
  time.sleep(2)
 save(folder/'results.json',data);save(folder/'end.json',checked())
 for n,d in order:
  print(n,d,{k:round(stats.mean(x[k] for x in data if x['bg_queues']==n and x['depth']==d),3) for k in ('bg_s','fg_s','p50_ms','p99_ms','pkg')})
if __name__=='__main__':test(e/'bc-parallel')
