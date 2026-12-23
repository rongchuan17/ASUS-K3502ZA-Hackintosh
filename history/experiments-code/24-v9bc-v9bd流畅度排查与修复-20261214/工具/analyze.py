import csv,json,math,statistics as st,hashlib
from pathlib import Path
f=Path(__file__).resolve().parent
e=f.parent/'证据'
root=f.parents[1]
def read(p):return json.loads(p.read_text())
def quant(x,p):return round(sorted(x)[math.ceil(len(x)*p)-1],4) if x else None
def write(name,rs):
 with (e/name).open('w') as h:
  w=csv.DictWriter(h,fieldnames=rs[0]);w.writeheader();w.writerows(rs)
def analyze(tag,paths):
 vals=[];n=hits=shown=0
 for path in paths:
  with path.open() as h: rows=[{k:float(i) for k,i in row.items()} for row in csv.DictReader(h)]
  ts=[]
  for r in rows:
   n+=1
   if r['presented_t']<=0:continue
   shown+=1
   ts.append(r['presented_t'])
   elapsed=r['host_to_present_ms']
   v=[elapsed,1000*(r['commit_t']-r['host_t']),r['pre_gpu_ms'],r['gpu_ms'],1000*(r['presented_t']-r['gpu_end_t'])]
   if abs(sum(v[1:])-elapsed)>.01:raise RuntimeError((path,r['frame'],v))
   scheduled=r['final_present_at_t']
   if scheduled<=0:raise RuntimeError('mode')
   v.extend([1000*(scheduled-r['host_t']),1000*(r['presented_t']-scheduled),1000*(r['presented_t']-max(scheduled,r['gpu_end_t'])),1000*(scheduled-r['gpu_end_t'])])
   vals.append(v)
  hits+=sum(abs((b-a)*1000-1000/60)<=2.2 for a,b in zip(ts,ts[1:]))
 slow=[i for i in vals if i[0]>45]
 out=dict(group=tag,files=len(paths),submitted=n,shown=shown,hits=hits,expected_pct=round(hits*100/(1799*len(paths)),2),gt45=len(slow))
 for i,k in enumerate(['total','cpu','pre','gpu','post','scheduled','lateness','residual','readyMargin']):
  out[k+'99']=quant([v[i] for v in vals],.99)
  out[k+'Slow50']=quant([v[i] for v in slow],.5)
 out.update(ready_early_slow=sum(v[8]>=1000/120 for v in slow),residual_gt16_slow=sum(v[7]>1000/60 for v in slow),scheduled_gt32_slow=sum(v[5]>32 for v in slow),negative_post=sum(v[4]<-.01 for v in vals),pre_gt8_slow=sum(v[2]>1000/120 for v in slow),post_gt32_slow=sum(v[4]>32 for v in slow))
 print(tag,out['expected_pct'],len(slow),[out[k+'99'] for k in ['total','cpu','pre','gpu','post']],[out[k+'Slow50'] for k in ['total','cpu','pre','gpu','post']],list(out.values())[-6:], [out[k+'Slow50'] for k in ['scheduled','lateness','residual','readyMargin']])
 return out
runs=[]
for tag,d in [('bc_orig',next((root/'07-增量诊断').glob('20261214-v9bc-重启*'))/'evidence'),('bd_orig',next((root/'07-增量诊断').glob('20261214-v9bd-重启*'))/'evidence'),('bd_repeat',next(root.glob('22-v9bd*'))/'证据/native'),('bc_rollback',next(root.glob('23-v9bc*'))/'证据/native')]:
 paths=[d/'cadence-csv'/('native-heavy-r%d.csv'%n) for n in range(1,4)]
 runs.append(analyze(tag,paths))
for tag in ['1A','2B','3B','4A']:
 path=e/'compare'/(tag+'.csv')
 if not path.with_suffix('.json').is_file():continue
 q=read(path.with_suffix('.json'))
 assert hashlib.sha256(path.read_bytes()).hexdigest()==q['csv_sha256']
 s=analyze(tag,[path])
 assert abs(s['expected_pct']-q['hit_expected_pct'])<.02
 runs.append(s)
write('decomposition.csv',runs)
