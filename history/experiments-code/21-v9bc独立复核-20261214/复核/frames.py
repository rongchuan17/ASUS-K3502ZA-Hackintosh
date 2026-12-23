import csv,json,hashlib,statistics as st,math,re,sys
from pathlib import Path
o=Path(__file__).resolve().parents[1];e=o/'证据';base=o.parent/'07-增量诊断'
sys.path.insert(0,str(next(base.glob('20261214-v9bc-审计*'))/'deploy'))
import verify_v9bc_strict as g
def read(f):return json.loads(f.read_text())
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def rows(f):
 with f.open() as fp:return [{k:float(v) for k,v in row.items()} for row in csv.DictReader(fp)]
def q(a,p=.5):return round(sorted(a)[math.ceil(len(a)*p)-1],3)
out=[];traces=[]
root=next(base.glob('20261214-v9bc-重启*'))
for name,j in [('first',root/'evidence-run1-missing-stats-path'),('latest',root/'evidence')]:
 v=read(j/'post_reboot_v9bc.json')
 log=(j/'cadence_rounds.log').read_text()
 j=j/'cadence-csv'
 runs=v['part_b_native_cadence']['rounds']
 assert [r['tag'] for r in runs]==['native-quiet-r1','native-heavy-r1','native-heavy-r2','native-heavy-r3']
 for r in runs:
  assert (r['sec'],r['max_fps'],r['mode'],r['buffers'],r['max_inflight'],r['slack_periods'])==(30,120,12,3,1,2)
  assert r['native_no_dyld'] and len(r['kernel_health_deltas'])==6
  tag=r['tag'];f=j/r['csv'];a=rows(f)
  assert r['csv_sha256']==sha(f) and r['cb_errs']==0
  assert all(x['before']==x['after']==x['delta']==0 for x in r['kernel_health_deltas'].values())
  visible=[x for x in a if x['presented_t']>0];t=[x['presented_t'] for x in visible]
  dt=[1000*(b-a) for a,b in zip(t,t[1:])];pos=[x for x in dt if x>0]
  hit=sum(abs(x-1000/60)<=2.2 for x in pos)
  hv=round(hit*100/len(pos),2);he=round(hit*100/1799,2)
  assert (hv,he,len(pos),len(t))==(r['hit_valid_pct'],r['hit_expected_pct'],r['valid_intervals'],r['shown'])
  lag=[(x['presented_t']-x['host_t'])*1000 for x in visible]
  pre=[(x['gpu_start_t']-x['commit_t'])*1000 for x in visible]
  gpu=[(x['gpu_end_t']-x['gpu_start_t'])*1000 for x in visible]
  alt=sum(abs(i-25)<=2.5 and abs(k-1000/120)<=2.5 or abs(k-25)<=2.5 and abs(i-1000/120)<=2.5 for i,k in zip(dt,dt[1:]))
  loss=max([len(q) for q in ''.join('1' if x['presented_t']>0 else '0' for x in a).split('1')])
  m=dict(group=name,tag=tag,submitted=len(a),shown=len(t),positive=len(pos),hits=hit,hv=hv,he=he,lag50=q(lag),lag99=q(lag,.99),pre99=q(pre,.99),preMax=q(pre,1),gt33=sum(x>33 for x in dt),alt=alt,missingRun=loss,gpu99=q(gpu,.99),draw99=q([x['drawable_wait_ms'] for x in visible],.99),rcs=r['engine_deltas']['xe-perf-rb-submits-rcs'],ccs=r['engine_deltas']['xe-perf-rb-submits-ccs'])
  if r['load']=='heavy':
   wf=j/r['worker_csv'];w=rows(wf);done=sorted(x['done_mach_s'] for x in w)
   if name!='ba':assert r['worker_csv_sha256']==sha(wf)
   assert len(w)==r['worker_batches'] and all(x['status']==4 for x in w)
   assert w[0]['submit_mach_s']<=a[0]['commit_t'] and done[-1]>=a[-1]['commit_t']
   m.update(batchMs=r['worker_ms_per_batch'],workerGpu50=q([x['gpu_dur_ms'] for x in w]),workerGpu99=q([x['gpu_dur_ms'] for x in w],.99),batches=len(w))
   seg=log.split('=== '+tag+' ===')[1].split('\n=== ')[0]
   assert 'iters=2200 threads=65536' in seg and 'batches='+str(int(r['worker_batches']))+' errors=0' in seg
   assert w[0]['submit_wall_s']<=r['probe_wall_start'] and max(x['done_wall_s'] for x in w)>=r['probe_wall_end']
   gaps=[(x,y) for x,y in zip(done,done[1:]) if x>=a[0]['commit_t'] and y<=a[-1]['commit_t']]
   m.update(maxGap=round(max(y-x for x,y in gaps)*1000,3),gaps15=sum(y-x>.015 for x,y in gaps))
  l=[json.loads(s) for s in (j/(tag+'.ambient.jsonl')).read_text().splitlines()]
  m.update(ws=st.median(x['ws_cpu'] for x in l),Tmin=min(x['temps']['TCXC'] for x in l),Tmax=max(x['temps']['TCXC'] for x in l))
  m.update(floor50=round(sorted(lag)[int(.50*(len(lag)-1))],3),floor99=round(sorted(lag)[int(.99*(len(lag)-1))],3))
  assert len(dt)==len(pos) and abs(m['lag50']-r['host_lag_p50_ms'])<.002 and abs(m['lag99']-r['host_lag_p99_ms'])<.002
  print(tag,m['floor50'],m['lag50'],r['host_lag_p50_ms'],m['floor99'],m['lag99'],r['host_lag_p99_ms'])
  m.update(margin=hit-math.ceil(1799*.95),passed=min(he,hv)>=95 and m['lag50']<=32 and m['lag99']<=45)
  out.append(m)
  for sec in range(30):
   v0=[x for x in a if sec<=x['host_t']-a[0]['host_t']<sec+1]
   traces.append(dict(group=name,tag=tag,sec=sec,n=len(v0),shown=sum(x['presented_t']>0 for x in v0),hit=sum(x['hit_2x'] for x in v0),preMax=max((x['pre_gpu_ms'] for x in v0),default=None)))
for nm,l in [('frames',out),('seconds',traces)]:
 with (e/(nm+'.csv')).open('w') as fp:
  w=csv.DictWriter(fp,fieldnames=list(dict.fromkeys(k for x in l for k in x)));w.writeheader();w.writerows(l)
