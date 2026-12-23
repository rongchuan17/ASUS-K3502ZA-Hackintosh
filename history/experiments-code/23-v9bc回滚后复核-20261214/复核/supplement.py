from pathlib import Path
import json,hashlib,math,sys,csv,re
o=Path(__file__).resolve().parents[1];e=o/'证据';d=e/'supplement'
rows=[]
def quant(seq,p):
 return round(sorted(seq)[math.ceil(p*len(seq))-1],3)
for tag in ('quiet-1','quiet-2','heavy-1'):
 p=d/(tag+'.csv')
 m=json.loads((d/(tag+'.json')).read_text())
 b=json.loads((d/(tag+'-pre.json')).read_text())
 assert hashlib.sha256(p.read_bytes()).hexdigest()==m['csv_sha256']
 a=[{k:float(v) for k,v in r.items()} for r in csv.DictReader(p.open()) if float(r['presented_t'])>0]
 dt=[1000*(y['presented_t']-x['presented_t']) for x,y in zip(a,a[1:])]
 hits=sum(abs(x-1000/60)<=2.2 for x in dt)
 hv=round(100*hits/len(dt),2);he=round(100*hits/1799,2)
 lag=[1000*(x['presented_t']-x['host_t']) for x in a];p50=quant(lag,.5);p99=quant(lag,.99)
 assert min(dt)>0 and (hv,he)==(m['hit_valid_pct'],m['hit_expected_pct']) and abs(p50-m['host_lag_p50_ms'])<.002 and abs(p99-m['host_lag_p99_ms'])<.002
 assert len(m['kernel_health_deltas'])==6 and all(r['before']==r['after']==r['delta']==0 for r in m['kernel_health_deltas'].values()) and m['native_no_dyld'] and m['cb_errs']==0 and m['sec']==30 and m['mode']==12 and m['max_fps']==120
 row=dict(tag=tag,pre_clean=b['clean'],pre_rcs_s=b['rcs_per_s'],pre_ws=b['ws_cpu_max'],hits=hits,valid=len(dt),hv=hv,he=he,p50=p50,p99=p99,gt33=sum(v>33 for v in dt),rcs=m['engine_deltas']['xe-perf-rb-submits-rcs'],ws=m['ws_cpu_during_median'],temperatures=m['tcxc_during_min_max'],passed=min(hv,he)>=95 and p50<=32 and p99<=45)
 if tag=='heavy-1':
  wp=d/m['worker_csv']
  assert m['worker_csv_sha256']==hashlib.sha256(wp.read_bytes()).hexdigest()
  w=list(csv.DictReader(wp.open()))
  assert len(w)==m['worker_batches'] and all(int(r['status'])==4 for r in w)
  assert float(w[0]['submit_wall_s'])<=m['probe_wall_start']<m['probe_wall_end']<=max(float(x['done_wall_s']) for x in w)
  assert m['worker_errors']==0 and m['worker_full_coverage'] and m['engine_deltas']['xe-perf-rb-submits-ccs']>0
  row.update(worker_batches=len(w),ccs=m['engine_deltas']['xe-perf-rb-submits-ccs'])
 rows.append(row)
 print(row)
lines=(e/'targeted.log').read_text().splitlines()
fg=[{k:float(n) for k,n in re.findall(r'(\w+)=([\d.]+)(?:\s|$)',s)} for s in lines if 'P104_GEN_V3' in s]
assert len(fg)==3 and 'PASS' in lines
print([(x['cb_checked'],x['p99_ms'],x['max_ms']) for x in fg])
(e/'supplement.json').write_text(json.dumps(dict(rounds=rows,p104=fg),indent=2)+'\n')
