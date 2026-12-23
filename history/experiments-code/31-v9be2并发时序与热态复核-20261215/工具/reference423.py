"""Original v7 mode 12 workload, matched per-process library comparison only."""
from mix423 import *
import recovery_guard as rg, json, sys
from screen import child,ExitStack
def _run(d,tag,arm,loadname):
 check(sha(lib)=='4505c8d327ae4b0c49262684ff875b2db79376a47b402cb62df51dfc042f0dc4','version')
 start=load(d/(tag+'.start.json'))
 with ExitStack() as stack:
  guard=stack.enter_context(child([f/'meter','44'],d/(tag+'.jsonl'),{}))
  focus=stack.enter_context(child([f/'focus','44'],d/(tag+'.focus'),{}))
  time.sleep(.3)
  q,log=v.dc.run_cadence_round(d,tag,loadname,seconds=30,mode=12,probe_env_extra=env(arm),worker_env_extra=env(arm))
  (d/(tag+'.log')).write_text(log)
  check(guard.wait(timeout=18)==0 and focus.wait(timeout=9)==0,'coverage')
 end=verify(16)
 version='v4.23' if arm=='C' else 'v4.17'
 versions=re.findall(r'v9mtlinitfix (v[0-9.]+):([^ ]+) pid=\d+\] installed hooks',log)
 expected=['cadence_probe_v7']+(['bg_load_worker_v2'] if loadname=='heavy' else [])
 check(sorted(versions)==sorted((version,p) for p in expected),('versions',versions))
 inside=lambda t:q['probe_wall_start']<=t<=q['probe_wall_end']
 samples=[x for x in readmeter.read(d/(tag+'.jsonl')) if inside(x['wall'])]
 focus=[s.split()[1] for s in (d/(tag+'.focus')).read_text().splitlines() if inside(float(s.split()[0]))]
 m=readmeter.report(samples);sizes=sorted(set((w.get('width',0),w.get('height',0)) for w in m['window']))
 heavy=loadname=='heavy'
 safe=q['kernel_health_clean'] and q['cb_errs']==0 and m['health'] and m['sched']['rcs_el1_seen']==0 and m['temp'][2]<97 and (not heavy or (q['worker_errors']==0 and q['worker_full_coverage'] and q['engine_deltas']['xe-perf-rb-submits-ccs']>0))
 valid=safe and len(samples)>=29 and len(focus)>=28 and len(m['window'])>=5 and all(w>200 for w,h in sizes) and q['max_fps']==120 and q['expected_60hz']==1800 and q['non_pos_intervals']==0
 passed=valid and min(q['hit_valid_pct'],q['hit_expected_pct'])>=95 and q['host_lag_p50_ms']<=32 and q['host_lag_p99_ms']<=45
 save(d/(tag+'.json'),dict(metrics=q,start=start,end=end,versions=versions,measurement=m,focus=focus,valid=valid,passed=passed))
 r=dict(tag=tag,load=loadname,version=version,he=q['hit_expected_pct'],hv=q['hit_valid_pct'],lag50=q['host_lag_p50_ms'],lag99=q['host_lag_p99_ms'],pre99=q['pregpu_p99_ms'],nonpos=q['non_pos_intervals'],passed=passed,worker=q.get('worker_batches',0),pkg=m['pkg'],ia=m['ia'],gt=m['gt'],peak=m['temp'][2],rcs=m['rcs'],chat=focus.count('chat'),other=focus.count('other'),size=sizes)
 print(*r.values(),flush=True)
 check(safe,'runtime safety')
 return r
def run(d,tag,arm,loadname):
 rg.preflight(out)
 for _ in range(35):
  if rapl()['temp']<=88:break
  time.sleep(1)
 else:raise RuntimeError('start temperature')
 start=verify(16)
 save(d/(tag+'.start.json'),start)
 rg.watch([sys.executable,'-B',str(Path(__file__).resolve()),'--round',tag,arm,loadname],d/(tag+'.jsonl'),out,112)
 return load(d/(tag+'.result.json'))
if __name__=='__main__':
 rg.preflight(out)
 d=out/'reference'
 if len(sys.argv)>1:
  check(len(sys.argv)==5 and sys.argv[1]=='--round' and re.fullmatch('[1-8][AC]',sys.argv[2]),'round')
  tag,arm,kind=sys.argv[2:]
  check(arm==tag[1] and kind==('quiet' if int(tag[0])<3 else 'heavy'),'arm')
  save(d/(tag+'.result.json'),_run(d,tag,arm,kind))
  sys.exit(0)
 d.mkdir()
 check(load(out/'extras/extra.json')['all_passed'],'extras')
 save(d/'initial.json',state())
 save(d/'hashes.json',{str(p):sha(p) for p in (v.dc.PROBE,v.dc.WORKER,Path(v.dc.__file__),lib,f/'focus',f/'meter')})
 try:
  results=[]
  for i,arm in enumerate('ACCAACCA'):
   results.append(run(d,str(i+1)+arm,arm,'quiet' if i<2 else 'heavy'))
   table(d/'results.csv',results)
 finally:
  if not (out/'STOP.json').exists():save(d/'final.json',state())
