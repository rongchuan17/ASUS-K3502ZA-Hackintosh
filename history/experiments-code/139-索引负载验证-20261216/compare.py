from pathlib import Path
import os,sys,subprocess as sp,time,ctypes,json,concurrent.futures as cf,re,hashlib,contextlib
import glob;sys.path.insert(0,glob.glob("../135-*")[0]);from guard import main
from threading import Event
def check(name):
 with open(name+'.json','x') as f,contextlib.redirect_stdout(f):rc=main('bcs5-ctx2-q5-slot3-gt1')
 d=json.loads(Path(name+'.json').read_text())
 print(name,d['time'],d['issues'],d['observations'],flush=True)
 assert not rc and d['session']==json.load(open('boot.json'))['session']!='003245D6-29B1-43A8-AEAF-6DFFC3E1AE87'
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
if __name__=="__main__":
 n=sys.argv[1]
 check(n+'-before')
 temps=[]
 for _ in range(90):
  temps.append(temp());print(temps[-1],flush=True)
  if len(temps)>=3 and max(temps[-3:])<=67:break
  time.sleep(1)
 else:raise RuntimeError('warm')
 check(n+'-ready')
 for _ in range(40):
  if temp()<=70:break
  time.sleep(.25)
 else:raise RuntimeError('warm after check')
 print('start',temps[-3:],flush=True)
 ts=[]
 try:
  with open(n+'.txt','x') as f, open(n+'.err','x') as err, sp.Popen(['./probe'],stdout=f,stderr=err,env=dict(os.environ,V9MTL_INITFIX_LOG='1',V9MTL_INITFIX_DISABLE='1',V9MTL_V438_FORCE='1',DYLD_INSERT_LIBRARIES=str(next(Path('..').glob('138-*/候选/libv9mtlinitfix.dylib')).resolve())) if n.startswith('x') else dict(os.environ,V9MTL_INITFIX_LOG='1')) as p:
   start=time.monotonic()
   while p.poll() is None:
    ts.append(temp())
    if ts[-1]>=90 or time.monotonic()-start>8:
     p.terminate();raise RuntimeError('stop')
    time.sleep(.025)
   assert not p.returncode and len(Path(n+'.txt').read_text().splitlines())==560,p.returncode
 finally:
  print('samples',ts,flush=True)
  time.sleep(.7)
  check(n+'-after')
