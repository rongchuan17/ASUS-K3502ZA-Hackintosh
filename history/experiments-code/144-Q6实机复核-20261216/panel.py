from pathlib import Path
import os,sys,subprocess as sp,time,ctypes,json,concurrent.futures as cf,re,hashlib,contextlib
import glob;sys.path.insert(0,glob.glob("../142-*")[0]);from guard import main
from threading import Event
def check(name):
 with open(name+'.json','x') as f,contextlib.redirect_stdout(f):rc=main('bcs5-ctx2-q5-slot3-gt1-q6')
 d=json.loads(Path(name+'.json').read_text())
 print(name,d['time'],d['issues'],d['observations'],flush=True)
 assert not rc and d['session']==json.load(open('boot.json'))['session']!='590D28F6-8415-45AA-91E8-00D451A7446F'
 assert d["q6"]["rows"] and not d["rare"]["faultCount"] and not d["observations"]
 ref=json.loads(Path("boot.json").read_text())
 assert d["observations"]==ref["observations"] and d["session"]==ref["session"]
 assert all(d["counters"][k]==ref["counters"][k] for k in ref["counters"] if k.startswith(("csb-","bcs5-")) or "wait-timeout" in k)
 assert not any(d["counters"]["ctx1-"+k+"-invalid"] for k in ("init","slot"))
 assert not any(d["counters"][k] for k in ["csb-sem-fix-abort","rcs-q-no-progress","slot1-changed"])
def temp():
 buf=(ctypes.c_uint*64)();sz=ctypes.c_size_t(256)
 if ctypes.CDLL(None).sysctlbyname(b'debug.xepm.sensors',buf,ctypes.byref(sz),None,0)!=0 or sz.value<16:raise RuntimeError('sensor')
 assert 1<=buf[3]<=110
 return buf[3]
for n in sys.argv[1:]:
 check(n+'-before')
 a=[]
 for i in range(90):
  a.append(temp())
  if len(a)>=3 and max(a[-3:])<=67:break
  time.sleep(1)
 else:raise RuntimeError('warm')
 print('start',a[-3:],flush=True)
 ts=[]
 try:
  with open(n+'.panel','x') as f,open(n+'.display','x') as err,sp.Popen([glob.glob('../122-*/display')[0],'C'],stdout=f,stderr=err) as p:
   start=time.monotonic()
   while p.poll() is None:
    ts.append(temp())
    if ts[-1]>=90 or time.monotonic()-start>8:
     p.terminate();raise RuntimeError('stop')
    time.sleep(.025)
   assert not p.returncode
 finally:
  print('peak',max(ts),flush=True)
  time.sleep(.95)
  check(n+'-after')
