"""Unmodified v9bc cadence workload with simultaneous on-screen and energy receipts."""
from pathlib import Path
from xepm import rapl,conf
from readmeter import read,report
import hashlib,json,sys,os,subprocess as sp,time,datetime,re
f=Path(__file__).resolve().parent
e=f.parent/'证据'
r=next((e.parents[1]/'07-增量诊断').glob('20261214-v9bc-重启*'))
sys.path.insert(0,str(r))
import verify_v9bc_post_reboot as v
def checked():
 st=json.loads((e/'start.json').read_text())
 hz=sp.check_output(['/usr/local/libexec/k3502za-refresh-agent','--status'],text=True)
 boot=sp.check_output(['/usr/sbin/sysctl','-n','kern.bootsessionuuid'],text=True).strip()
 health=v.sample_ioreg_v9bc()
 assert boot==st['runtime_details']['boot_session'] and st['runtime_status']=='PASS' and '120.00Hz' in hz and 'power=AC' in hz
 assert all(health.get(k)==0 for k in v.d.CRITICAL_ZERO_KEYS) and health['xe-wa-boot-fw-ack-mask']==15
 assert not any(k.startswith(('DYLD_','V9')) for k in v.dc.clean_env())
 return dict(time=time.time(),hz=hz,boot=boot,health=health,mode=conf(),thermal=rapl())
def save(p,z):
 with p.open('x') as w:json.dump(z,w,indent=2,ensure_ascii=False)
def run(folder,loads):
 out=e/folder;out.mkdir()
 save(out/'hashes.json',{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [v.dc.PROBE,v.dc.WORKER,Path(v.dc.__file__),Path('/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib'),f/'meter']})
 results=[]
 for i,load in enumerate(loads):
  tag='native-'+load+'-r'+str(loads[:i+1].count(load))
  start=checked();temp=start['thermal']
  if temp['temp']>=temp['tj']-5:raise RuntimeError(('cooling',temp))
  print(tag,'begin',datetime.datetime.now().isoformat(),temp['temp'],flush=True)
  m=out/(tag+'.jsonl')
  with m.open('x') as fp:
   meter=sp.Popen([str(f/'meter'),str(44 if load=='heavy' else 34)],stdout=fp)
   try:
    time.sleep(.25)
    if meter.poll() is not None:raise RuntimeError('meter failed')
    q,log=v.dc.run_cadence_round(out,tag,load,seconds=30,mode=12)
    q=v._enrich_cadence_metrics(q,log,30)
    (out/(tag+'.log')).write_text(log)
    save(out/(tag+'.json'),q)
    if meter.wait(timeout=9):raise RuntimeError('meter error')
   finally:
    if meter.poll() is None:meter.terminate();meter.wait(timeout=3)
  end=checked()
  rows=read(m)
  used=[x for x in rows if q['probe_wall_start']<=x['wall']<=q['probe_wall_end']]
  summary=report(used)
  valid=bool(len(used)>=29 and len(summary['window'])>=5 and all(w and w.get('width',0)>200 for w in summary['window']) and summary['health'] and q['kernel_health_clean'] and q['non_pos_intervals']==q['cb_errs']==0 and q['max_fps']==120 and q['expected_60hz']==1800 and q['sec']==30 and (load=='quiet' or (q['worker_full_coverage'] and q['worker_errors']==0 and q['engine_deltas']['xe-perf-rb-submits-ccs']>0)))
  passes=valid and min(q['hit_valid_pct'],q['hit_expected_pct'])>=95 and q['host_lag_p50_ms']<=32 and q['host_lag_p99_ms']<=45
  record=dict(tag=tag,start=start,end=end,measurement=summary,valid=valid,passed=passes)
  save(out/(tag+'.conditions.json'),record)
  print(tag,valid,passes,*[q[k] for k in ('hit_valid_pct','hit_expected_pct','host_lag_p50_ms','host_lag_p99_ms','pregpu_p99_ms')],summary['temp'],summary['pkg'],summary['codex'],summary['rcs'],flush=True)
  results.append(record)
  if not valid or summary['temp'][2]>=temp['tj']-3 or (load=='heavy' and not passes and len(loads)==2):break
 save(out/'series.json',results)
if __name__=='__main__':
 assert re.fullmatch('[a-zA-Z0-9_-]+',sys.argv[1])
 run(sys.argv[1],{'pilot':['quiet','heavy'],'full':['quiet']+['heavy']*3,'quiet':['quiet']}[sys.argv[2]])
