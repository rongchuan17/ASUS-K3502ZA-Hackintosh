"""Repeat a failed stage only after completion, without modifying any original test inputs or thresholds."""
from pathlib import Path
import sys,json,subprocess as sp,os,time,datetime
f=Path(__file__).resolve().parent;e=f.parent/'证据'
base=f.parents[1]/'07-增量诊断';c,=base.glob('20261213-v9aw-*')
sys.path.insert(0,str(c/'tests'))
import run_post_reboot_native_acceptance as n
assert (e/'after-hevc.json').exists() and 'hevc end 1' in (e/'native.log').read_text()
for i in range(180):
 if (e/'close.txt').is_file() and 'kern.bootsessionuuid:' in (e/'close.txt').read_text():break
 time.sleep(6)
else:raise RuntimeError('preceding tasks incomplete')
assert json.loads((e/'verify-close.json').read_text())['runtime_status']=='PASS'
n.EV=e/'video-retest';n.EV.mkdir(exist_ok=False)
def save(name):
 d=json.loads(sp.check_output([sys.executable,'-B',f/'live.py']))
 (e/(name+'.json')).write_text(json.dumps(d,indent=2))
 assert '10:37:51' in d['boot'] and d['gpu']['xe-rec-resets']==d['gpu']['xe-wake-timeout-count']==0
 print(d['time'],name,d['gpu']['xe-rec-resets'],flush=True)
orig=sp.run
def log_run(args,**kw):
 if not str(args[0]).startswith(str(base)):
  return orig(args,**kw)
 tag=Path(args[0]).name
 if tag=='p105_suite':kw['timeout']=1200
 elif tag in ('v2_size','v2_qp','rate1080_v3','rate1080_realistic'):kw['timeout']=480
 print('begin',tag,datetime.datetime.now(),flush=True)
 save('video-pre-'+tag)
 p=orig(args,**kw)
 (n.EV/(tag+'.txt')).write_text(p.stdout)
 save('video-post-'+tag)
 return p
sp.run=log_run
n.stage_hevc()
