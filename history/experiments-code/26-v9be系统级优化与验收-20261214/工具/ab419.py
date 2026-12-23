from daily import *
lib=f.parent/'候选/metal-v419/libv9mtlinitfix.dylib'
var={'DYLD_INSERT_LIBRARIES':str(lib),'V9MTL_V419_FORCE':'1','V9MTL_INITFIX_DISABLE':'1','V9MTL_STATS_PATH':str(lib)}
out=e/'ab419'
def main():
 reg=json.loads((e/'v419-regression/v419_regression.json').read_text())
 assert reg['passed']==reg['total']==19 and hashlib.sha256(lib.read_bytes()).hexdigest()=='f705233a908e6b6e0aa24e9dedb4e2a0ca81c557124959d265c015e0ff1555f5'
 out.mkdir();h=checked()
 clean=v.dc.clean_env
 try:
  v.dc.clean_env=lambda extra=None:clean({**(extra or {}),**var})
  extra=v.run_part_a_extra(h['boot'])
 finally:v.dc.clean_env=clean
 save(out/'extra.json',extra)
 assert extra['all_passed']
 print('extras',extra['all_passed'],flush=True)
 for i,arm in enumerate('ABBA'):
  tag=str(i+1)+arm
  before=checked()
  assert before['mode']==h['mode']
  for _ in range(25):
   if rapl()['temp']<=92:break
   time.sleep(2)
  else:raise RuntimeError('cooling')
  env={'V9MTL_INITFIX_LOG':'1'}
  if arm=='B':env.update(var)
  with (out/(tag+'.jsonl')).open('x') as fp:
   proc=sp.Popen([str(f/'meter'),'44'],stdout=fp)
   try:
    time.sleep(.3)
    q,log=v.dc.run_cadence_round(out,tag,'heavy',seconds=30,mode=12,probe_env_extra=env,worker_env_extra=env)
    (out/(tag+'.log')).write_text(log)
    assert proc.wait(timeout=8)==0
   finally:
    if proc.poll() is None:proc.terminate();proc.wait(timeout=3)
  versions=re.findall(r'v9mtlinitfix (v[0-9.]+):([^ ]+) pid=\d+\] installed hooks',log)
  m=report([x for x in read(out/(tag+'.jsonl')) if q['probe_wall_start']<=x['wall']<=q['probe_wall_end']])
  q.update(versions=versions,measurement=m)
  save(out/(tag+'.json'),q)
  print(tag,versions,q['hit_expected_pct'],q['host_lag_p99_ms'],q['pregpu_p99_ms'],q['worker_batches'],m['rcs'],m['pkg'],m['temp'],m['window'][0].get('width'),flush=True)
  assert sorted(versions)==[('v4.17' if arm=='A' else 'v4.19',p) for p in ['bg_load_worker_v2','cadence_probe_v7']]
  assert q['max_fps']==120 and q['kernel_health_clean'] and q['worker_errors']==q['cb_errs']==q['non_pos_intervals']==0 and q['worker_full_coverage'] and m['health'] and m['temp'][2]<97
  assert checked()['mode']==h['mode']
 print('complete')
if __name__=='__main__':main()
