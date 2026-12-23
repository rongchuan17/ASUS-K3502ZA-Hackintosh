"""Recalculate each round from the original measured times. Keep rejected runs."""
from pathlib import Path
import json,hashlib,csv,math,statistics as st,sys
from readmeter import read,report
e=Path(__file__).resolve().parents[1]/'证据'
def check(ok,msg):
 if not ok:raise ValueError(msg)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def rows(p):
 with p.open() as fp:return [{k:float(v) for k,v in z.items()} for z in csv.DictReader(fp)]
def pct(a,p):return round(sorted(a)[math.ceil(p*len(a))-1],3)
def audit(d,tag):
 q=load(d/(tag+'.json'));meta=load(d/(tag+'.conditions.json'))
 path=d/(tag+'.csv');log=(d/(tag+'.log')).read_text()
 check(q['csv_sha256']==sha(path) and q['csv']==path.name and q['tag']==tag,tag)
 check((q['mode'],q['buffers'],q['max_inflight'],q['max_fps'],q['expected_60hz'],q['dl_latency'],q['slack_periods'],q['sec'])==(12,3,1,120,1800,1,2,30),'settings')
 check(q['native_no_dyld'] and len(q['kernel_health_deltas'])==6 and all(x['before']==x['after']==0 for x in q['kernel_health_deltas'].values()),'health')
 check(q['kernel_health_clean'] and q['cb_errs']==0,'errors')
 frames=rows(path)
 shown=[r for r in frames if r['presented_t']>0]
 times=[r['presented_t'] for r in shown];dt=[(b-a)*1000 for a,b in zip(times,times[1:])]
 hit=sum(abs(v-1000/60)<=2.2 for v in dt)
 bad=sum(v<=0 for v in dt)
 hv=100*hit/(len(dt)-bad);he=100*hit/1799
 check(bad==q['non_pos_intervals'] and (len(frames),len(shown),len(dt)-bad,hit,round(hv,2),round(he,2))==(q['submitted'],q['shown'],q['valid_intervals'],q['hit_2x'],q['hit_valid_pct'],q['hit_expected_pct']),'hits')
 lag=[1000*(r['presented_t']-r['host_t']) for r in shown]
 pre=[1000*(r['gpu_start_t']-r['commit_t']) for r in shown]
 resid=[1000*(r['presented_t']-max(r['final_present_at_t'],r['gpu_end_t'])) for r in shown]
 p50=pct(lag,.5);p99=pct(lag,.99)
 check(abs(q['host_lag_p50_ms']-p50)<.003 and abs(q['host_lag_p99_ms']-p99)<.003,'latency')
 alt=sum((abs(i-25)<=2.5 and abs(j-1000/120)<=2.5) or (abs(j-25)<=2.5 and abs(i-1000/120)<=2.5) for i,j in zip(dt,dt[1:]))
 meter=read(d/(tag+'.jsonl'))
 during=[s for s in meter if q['probe_wall_start']<=s['wall']<=q['probe_wall_end']]
 m=report(during)
 check(m==meta['measurement'] and m['health'] and len(m['window'])>=5 and all(w.get('width',0)>=200 and w.get('height',0)>=200 for w in m['window']),'desktop')
 check(m['seconds']>=28 and m['codex']>0,'activity')
 check(meta['start']['boot']==meta['end']['boot']==load(e/'start.json')['runtime_details']['boot_session'],'boot')
 worker=None;gap=None;gpu50=None
 if q['load']=='heavy':
  p=d/(tag+'.worker.csv')
  check(q['worker_csv_sha256']==sha(p) and q['worker_csv']==p.name and q['worker_full_coverage'] and q['worker_errors']==0,'worker status')
  w=rows(p);worker=len(w);done=sorted(i['done_wall_s'] for i in w)
  check(len(w)==q['worker_batches'] and all(i['status']==4 for i in w) and q['worker_actual_sec']>=30 and q['engine_deltas']['xe-perf-rb-submits-ccs']>0,'batches')
  check(w[0]['submit_wall_s']<=q['probe_wall_start'] and done[-1]>=q['probe_wall_end'] and 'iters=2200 threads=65536' in log and ('batches='+str(worker)+' errors=0') in log,'coverage')
  gap=round(1000*max(y-x for x,y in zip(done,done[1:]) if q['probe_wall_start']<=x<=q['probe_wall_end']),3)
  gpu50=pct([i['gpu_dur_ms'] for i in w],.5)
 ok=meta['valid'] and bad==0 and min(hv,he)>=95 and p50<=32 and p99<=45
 return dict(group=d.name,tag=tag,passed=ok,nonpositive=bad,hits=hit,shown=len(shown),hv=round(hv,2),he=round(he,2),lag50=p50,lag99=p99,pre99=pct(pre,.99),resid99=pct(resid,.99),alt=alt,gt33=sum(t>33 for t in dt),batches=worker,max_gap=gap,gpu50=gpu50,rcs=m['rcs'],pkg=m['pkg'],gt=m['gt'],peak=m['temp'][2],codex=m['codex'],intervals=len(during)-1,ws=m['ws'],width=min(w['width'] for w in m['window']),height=min(w['height'] for w in m['window']),meter_cpu=m['meter_pct'])
def main():
 out=[]
 for d in sorted(p.parent for p in e.glob('*/hashes.json')):
  for p,h in load(d/'hashes.json').items():check(sha(Path(p))==h,p)
  for p in sorted(d.glob('*.conditions.json'),key=lambda p:load(p)['start']['time']):
   z=audit(d,p.name.split('.')[0]);out.append(z);print(z)
 if out:
  with (e/'frames.csv').open('w') as h:
   w=csv.DictWriter(h,fieldnames=out[0]);w.writeheader();w.writerows(out)
if __name__=='__main__':main()
