from pathlib import Path
import os,sys,subprocess as sp,time,ctypes,json,concurrent.futures as cf,re,hashlib,contextlib
from guard import main
from threading import Event
def check(name):
 with open(name+'.json','x') as f,contextlib.redirect_stdout(f):rc=main('bcs5-ctx2-q1')
 d=json.loads(Path(name+'.json').read_text())
 print(name,d['time'],d['issues'],d['observations'],flush=True)
 assert not rc and d['session']=='3E528135-F8E2-4DFA-B2BD-165038724EFC'
 base=json.loads(Path("audit1.json").read_text())
 assert d['session']==base['session'] and d['observations']==base['observations']
 assert d['counters']['csb-sem-fix-bcs']==base['counters']['csb-sem-fix-bcs']==1
 assert d['counters']['bcs5-count']==0
 assert d["counters"]["csb-sem-fix-invalid"]==2 and d["counters"]["rcs-q-no-progress"]==0
 from guard import numbers,read
 csb=numbers(read('/usr/sbin/ioreg','-lw0'))
 Path(name+'-csb.json').write_text(json.dumps({k:v for k,v in csb.items() if k.startswith('csb-')},indent=2))
 for key in ['csb-sem-fix-n','csb-sem-fix-bcs','csb-stale-hws','csb-sem-fix-invalid','csb-sem-fix-abort','csb-sem-fix-stagnant-abort']:
  assert csb[key]==json.loads(Path("预检/base-before-csb.json").read_text())[key]
 assert not any(d["counters"]["ctx1-"+k+"-invalid"] for k in ("init","slot"))
def temp():
 buf=(ctypes.c_uint*64)();sz=ctypes.c_size_t(256)
 if ctypes.CDLL(None).sysctlbyname(b'debug.xepm.sensors',buf,ctypes.byref(sz),None,0)!=0 or sz.value<16:raise RuntimeError('sensor')
 assert 1<=buf[3]<=110
 return buf[3]
for version in ('usage',):
 check(version+'-before')
 for i in range(90):
  if temp()<=73:break
  time.sleep(1)
 else:raise RuntimeError("still warm")
 ts=[]
 try:
  lib='/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib'
  env=dict(os.environ,V9MTL_INITFIX_LOG='1',V9MTL_INITFIX_DISABLE='1',DYLD_INSERT_LIBRARIES=lib,V9MTL_STATS_PATH=lib,V9MTL_V434_FORCE='1',OUTFILE=str(Path('证据/usage.bin').resolve()))
  with sp.Popen(['证据/order','8','200'],env=env) as p:
   t=time.monotonic()
   while p.poll() is None:
    ts.append(temp())
    if ts[-1]>=95 or time.monotonic()-t>10:
     p.terminate();break
    time.sleep(.03)
   assert p.wait(timeout=4)==0
 finally:
  print('temps',ts,flush=True)
  time.sleep(1.4)
  check(version+'-after')
