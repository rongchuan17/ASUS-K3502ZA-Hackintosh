from pathlib import Path
import json,csv,math,hashlib,statistics as st,bisect
base=Path(__file__).resolve().parents[1];e=base/'证据';d=base.parent/'07-增量诊断'
r=next(d.glob('20261214-v9ba-重启*'))/'evidence';a=next(d.glob('20261214-v9ba-审计*'))/'evidence'
z=next(d.glob('20261214-v9az-*重载*'))/'evidence/post-reboot-v9az'
out=[];longs=[]
def q(l,p):return round(sorted(l)[math.ceil(len(l)*p)-1],3)
def rows(f):
 with f.open() as fp:return [{k:float(v) for k,v in line.items()} for line in csv.DictReader(fp)]
def measure(group,f,m=None):
 v=rows(f);s=[x for x in v if x['presented_t']>0]
 t=[x['presented_t'] for x in s];dt=[(b-a)*1000 for a,b in zip(t,t[1:])]
 valid=[x for x in dt if x>0];hits=sum(abs(x-1000/60)<=2.2 for x in valid)
 host=[(x['presented_t']-x['host_t'])*1000 for x in s];pre=[(x['gpu_start_t']-x['commit_t'])*1000 for x in s]
 lag=[(x['presented_t']-x['final_present_at_t'])*1000 for x in s if x.get('final_present_at_t',0)>0]
 rms=dict(group=group,tag=f.stem,n=len(v),shown=len(t),valid=len(valid),hits=hits,hv=round(100*hits/len(valid),2),he=round(100*hits/1799,2),dt33=sum(x>33 for x in dt),dtMax=q(valid,1),host50=q(host,.5),host99=q(host,.99),pre99=q(pre,.99),preMax=q(pre,1),targetLag50=q(lag,.5) if lag else None,targetLag99=q(lag,.99) if lag else None,stepSkipped=sum(max(0,(j['tick_seq']-i['tick_seq'])/2-1) for i,j in zip(v,v[1:])),hash=hashlib.sha256(f.read_bytes()).hexdigest())
 if m:
  assert m['hit_valid_pct']==rms['hv'] and m['hit_expected_pct']==rms['he'] and m['valid_intervals']==len(valid)
  assert all(b['before']==b['after']==b['delta']==0 for b in m['kernel_health_deltas'].values()) and m['cb_errs']==0
  assert m['sec']==30 and m['max_fps']==120 and m['mode']==12 and m['buffers']==3 and m['max_inflight']==1
  if group=='ba':assert m['csv_sha256']==rms['hash']
  rms.update(rcs=m['engine_deltas']['xe-perf-rb-submits-rcs'],ccs=m['engine_deltas']['xe-perf-rb-submits-ccs'],batchMs=m.get('worker_ms_per_batch'))
  if m['load']=='heavy':assert m['worker_full_coverage'] and m['worker_errors']==0
 worker=f.with_suffix('.worker.csv')
 if worker.exists():
  w=rows(worker);done=sorted(b['done_mach_s'] for b in w if b['status']==4)
  ok=len(w)==len(done) and w[0]['submit_mach_s']<=v[0]['commit_t'] and done[-1]>=t[-1]
  if m: assert ok and len(w)==m['worker_batches']
  rms.update(batches=len(w),coverage=ok,wGpu50=q([b['gpu_dur_ms'] for b in w],.5),maxGap=q([(j-i)*1000 for i,j in zip(done,done[1:])],1))
  for x in v:
   if x['pre_gpu_ms']<10 and x['present_dt_ms']<=33:continue
   ct=x['commit_t'];end=x['gpu_start_t']
   longs.append(dict(group=group,tag=f.stem,frame=x['frame'],dt=x['present_dt_ms'],pre=x['pre_gpu_ms'],during=bisect.bisect_right(done,end)-bisect.bisect_left(done,ct),around100ms=bisect.bisect_right(done,ct+.05)-bisect.bisect_left(done,ct-.05)))
 out.append(rms)
for group,folder in [('az',z),('ba',r)]:
 doc=json.loads(next(folder.glob('post_reboot*.json')).read_text())
 for m in doc['part_b_native_cadence']['rounds']:measure(group,folder/m['csv'],m)
for group,folder in [('diag',a/'p102-longframe'),('phase',a/'p202-matrix')]:
 for f in sorted(folder.glob('*.csv')):
  if '.worker.' not in f.name:measure(group,f)
for name,l in [('frames',out),('waits',longs)]:
 with (e/(name+'.csv')).open('w') as fp:
  w=csv.DictWriter(fp,fieldnames=list(dict.fromkeys(k for x in l for k in x)));w.writeheader();w.writerows(l)
for g in ['az','ba']:
 l=[x for x in out if x['group']==g and 'heavy' in x['tag']]
 print(g,'hits',sum(x['hits'] for x in l),'valid',sum(x['valid'] for x in l),'expected',3*1799,'dt>33',sum(x['dt33'] for x in l),'skip',sum(x['stepSkipped'] for x in l),'mean median',round(st.mean(x['host50'] for x in l),3),'mean batch',st.mean(x['batchMs'] for x in l))
print('actual completion counts')
for x in longs:
 if x['pre']>=49 or (x['group']=='ba' and x['pre']>15):print(x)
