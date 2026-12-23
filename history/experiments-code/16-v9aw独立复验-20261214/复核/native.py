"""Use the candidate's test definitions, save independent evidence and add missing coverage measurements."""
import sys,os,time,subprocess as sp,datetime as dt,json,traceback
from pathlib import Path
f=Path(__file__).resolve().parent;e=f.parent/'证据';root=f.parents[1]
c,=(root/'07-增量诊断').glob('20261213-v9aw-*')
sys.path.insert(0,str(c/'tests'))
import run_post_reboot_native_acceptance as n
n.EV=e;n.CADENCE_EV=e/'cadence'
assert n.CAND==c
os.environ.update(PYTHONDONTWRITEBYTECODE='1')
for k in list(os.environ):
 if k.startswith(('V9','DYLD_')) or k in ('REPEATS','METAL_FIRST'): del os.environ[k]
uuid=sp.check_output(['sysctl','-n','kern.bootsessionuuid'],text=True).strip()
assert uuid=='09366691-92D2-4075-85FF-32A585709BAA'
def now():return dt.datetime.now().isoformat()
def save(name):
 d=json.loads(sp.check_output([sys.executable,'-B',str(f/'live.py')]))
 d['extra']=n.read_extra_ioreg()
 (e/(name+'.json')).write_text(json.dumps(d,indent=2))
 assert '10:37:51' in d['boot'] and d['root']['asus-bcs-wake-source-build']=='v9aw-v24-audit-full-fix'
 assert not any(d['gpu'][k] for k in ('xe-rec-resets','xe-gpu-reset-diag-count','xe-wake-timeout-count','xe-fwack-timeouts'))
def metal():
 n.stage_metal()
def ab():
 n.stage_p104(pairs=6,cool_s=0.8,out_name='ab.json',strict_exit=True)
orig=sp.run
def traced(*args,**kw):
 t=time.time()
 p=orig(*args,**kw)
 cmd=p.args
 if isinstance(cmd,(tuple,list)) and Path(cmd[0]).name in ('pace','fixed','cadence_probe_v3'):
  name=Path(cmd[0]).name
  nr=len(list(e.glob('raw-'+name+'-*.txt')))
  (e/f'raw-{name}-{nr:02d}.txt').write_text(p.stdout)
  with (e/'workloads.jsonl').open('a') as fp:print(json.dumps(dict(name=name,nr=nr,begin=t,end=time.time(),code=p.returncode,pace=kw.get('env',{}).get('V9MTL_MQ_PACE','default'))),file=fp)
 return p
sp.run=traced
for name in sys.argv[1:]:
 print(now(),name,'start',flush=True)
 save('before-'+name)
 rc=0
 try:
  {'metal':metal,'ab':ab,'cadence':n.stage_cadence,'hevc':n.stage_hevc}[name]()
 except (SystemExit,Exception) as err:
  rc=1
  traceback.print_exc()
 print(now(),name,'end',rc,flush=True)
 save('after-'+name)
 time.sleep(2)
