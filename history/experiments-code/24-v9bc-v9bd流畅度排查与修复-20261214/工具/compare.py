from trial import *
import hashlib
lib=e.parent/'候选/libv9mtlinitfix.dylib'
var={'DYLD_INSERT_LIBRARIES':str(lib),'V9MTL_V418_FORCE':'1','V9MTL_INITFIX_DISABLE':'1','V9MTL_STATS_PATH':str(lib)}
out=e/'compare'
def save(tag,obj):
 (out/(tag+'.json')).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
def run():
 summary=json.loads((e/'v418-regression/v418_regression.json').read_text())
 if summary['passed']!=19 or summary['total']!=19:raise RuntimeError('correctness gate')
 health()
 out.mkdir()
 clean=v.dc.clean_env
 v.dc.clean_env=lambda extra=None:clean({**(extra or {}),**var})
 try:
  checks=v.run_part_a_extra(json.loads((e/'start.json').read_text())['runtime_details']['boot_session'])
 finally:v.dc.clean_env=clean
 save('extra',checks)
 print('extra',checks['all_passed'],flush=True)
 if not checks['all_passed']:raise RuntimeError('extra')
 for i,t in enumerate('ABBA'):
  tag=str(i+1)+t
  health()
  if mode()!=base:raise RuntimeError('mode')
  s=rapl()
  if s['temp']>=s['tj']-3:raise RuntimeError('temperature')
  env={'V9MTL_INITFIX_LOG':'1'}
  if t=='B':env.update(var)
  start=rapl()
  q,log=v.dc.run_cadence_round(out,tag,'heavy',seconds=30,mode=12,probe_env_extra=env,worker_env_extra=env)
  end=rapl()
  (out/(tag+'.log')).write_text(log)
  q['loaded_power']=watts(start,end)
  q['energy_samples']=[start,end]
  q['versions']=re.findall(r'v9mtlinitfix (v[0-9.]+):([^ ]+) pid=\d+\] installed hooks',log)
  save(tag,q)
  print(tag,q['versions'],q['hit_expected_pct'],q['host_lag_p99_ms'],q['pregpu_p99_ms'],q['engine_deltas']['xe-perf-rb-submits-rcs'],q['worker_batches'],q['loaded_power'],flush=True)
  health()
  if not q['kernel_health_clean'] or q['worker_errors'] or q['cb_errs'] or not q['worker_full_coverage']:raise RuntimeError('health or coverage')
  if any(item[0]!=('v4.17' if t=='A' else 'v4.18') for item in q['versions']):raise RuntimeError('wrong library')
 print('complete')
if __name__=='__main__':run()
