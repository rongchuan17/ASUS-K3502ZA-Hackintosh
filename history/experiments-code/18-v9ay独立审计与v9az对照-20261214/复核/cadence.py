from pathlib import Path
import json,csv,math,hashlib,collections
o=Path(__file__).resolve().parents[1]
e=o/'证据'
z=next((o.parent/'07-增量诊断').glob('*v9az*重载*'))/'evidence'
out=[]
for group,p in zip(['A','B','AB','AZ'],['live-v9ay/suite_a_summary.json','live-v9ay/suite_b_summary.json','v415-regression/v415_ab_cadence.json','post-reboot-v9az/post_reboot_v9az.json']):
 doc=json.loads((z/p).read_text())
 for x in doc.get('runs') or doc['part_b_native_cadence']['rounds']:
  f=(z/p).parent/x['csv']
  with f.open() as fp:a=[{k:float(v) for k,v in r.items()} for r in csv.DictReader(fp)]
  s=[r for r in a if r['presented_t']>0]
  t=[r['presented_t'] for r in s]
  dt=[(j-i)*1000 for i,j in zip(t,t[1:])]
  v=[n for n in dt if n>0]
  per=x['period_ms']
  hits=sum(abs(n-per*2)<=2.2 for n in v)
  expected=int(x['sec']*60)-1
  alt=sum(abs(i-3*per)<=2.5 and abs(j-per)<=2.5 or abs(j-3*per)<=2.5 and abs(i-per)<=2.5 for i,j in zip(dt,dt[1:]))
  checks=dict(shown=len(s),valid_intervals=len(v),hit_2x=hits,hit_valid_pct=round(hits*100/len(v),2),hit_expected_pct=round(hits*100/expected,2),alt_3_1_pairs=alt,early_1x_count=sum(n<12 for n in v),late_3x_count=sum(n>20.5 for n in v))
  diff={k:(value,x[k]) for k,value in checks.items() if x[k]!=value}
  def q(values,p):return round(sorted(values)[math.ceil(len(values)*p)-1],3)
  h=[(r['presented_t']-r['host_t'])*1000 for r in s]
  pre=[(r['gpu_start_t']-r['commit_t'])*1000 for r in s]
  flags=[r for r in a if r['dropped_flag']]
  bad={k:v for k,v in x['kernel_health_deltas'].items() if v['delta']!=0}
  eng=x['engine_deltas']
  out.append(dict(group=group,tag=x['tag'],sec=x['sec'],**checks,host50=q(h,.5),host95=q(h,.95),host99=q(h,.99),pre95=q(pre,.95),pre99=q(pre,.99),dt99=q(v,.99),maxdt=q(v,1),above33=sum(w>33 for w in v),rcs=eng['xe-perf-rb-submits-rcs'],ccs=eng['xe-perf-rb-submits-ccs'],worker=x.get('worker_ms_per_batch'),workerFull=x.get('worker_full_coverage'),workerErrors=x.get('worker_errors'),cbErrors=x['cb_errs'],health=bad,rows=len(a),flags=len(flags),first3=sum(r['frame']<3 for r in flags),unsubmitted_or_dropped=x['unsubmitted_or_dropped'],diff=diff,sha256=hashlib.sha256(f.read_bytes()).hexdigest(),boot=doc['boot_session']))
with (e/'cadence.csv').open('w') as f:
 w=csv.DictWriter(f,fieldnames=out[0].keys());w.writeheader();w.writerows(out)
print(len(out),len({x['sha256'] for x in out}),sum(x['rows'] for x in out),sum(x['cbErrors'] for x in out))
for x in out:
 if x['diff'] or x['health'] or x['workerErrors'] or x['workerFull']==False:print(x['tag'],x['diff'],x['health'],x['workerErrors'],x['workerFull'])
print('worker coverage',collections.Counter(x['workerFull'] for x in out))
