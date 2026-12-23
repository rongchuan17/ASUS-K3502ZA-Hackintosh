from pathlib import Path
import os,sys,subprocess as sp,time,ctypes,json,concurrent.futures as cf,re,hashlib,contextlib
from guard import main
from threading import Event
def check(name):
 with open(name+'.json','x') as f,contextlib.redirect_stdout(f):rc=main('bcs5')
 d=json.loads(Path(name+'.json').read_text())
 print(name,d['time'],d['issues'],d['observations'],flush=True)
 assert not rc and d['session']=='58355A89-F99D-4D11-8F8D-789A1085E8EA'
def temp():
 buf=(ctypes.c_uint*64)();sz=ctypes.c_size_t(256)
 if ctypes.CDLL(None).sysctlbyname(b'debug.xepm.sensors',buf,ctypes.byref(sz),None,0)!=0 or sz.value<16:raise RuntimeError('sensor')
 assert 1<=buf[3]<=110
 return buf[3]
def test(name,v,stop):
 with open(name+'.csv','x') as f,open(name+'.timing','x') as log,sp.Popen(['./证据/load','25' if v=='A' else '26'],stdout=f,stderr=log) as p:
  while p.poll() is None:
   if stop.wait(.02):p.terminate();break
  return p.wait(timeout=3)==0
def run(i,v):
 name=str(i)+v
 check(name+'-before')
 for _ in range(20):
  if temp()<=78:break
  time.sleep(1)
 else:raise RuntimeError('still warm')
 stop=Event();ts=[temp()];t0=time.monotonic()
 try:
  with cf.ThreadPoolExecutor(2) as pool:
   with open(name+'.txt','x') as f,open(name+'.err','x') as err,sp.Popen(['./display','long'],stdout=f,stderr=err) as p:
    try:
     for j in range(100):
      if 'ready' in Path(name+'.err').read_text():break
      assert p.poll() is None
      time.sleep(.02)
     else:raise RuntimeError('display')
     time.sleep(.35)
     assert temp()<95
     a=pool.submit(test,name,v,stop) if v!='I' else None
     while p.poll() is None or (a and not a.done()):
      ts.append(temp())
      if ts[-1]>=95 or time.monotonic()-t0>10:stop.set();break
      time.sleep(.08)
     assert not stop.is_set() and p.returncode==0 and (not a or a.result())
    finally:
     if p.poll() is None:p.terminate()
     stop.set()
 finally:
  print('temps',ts,flush=True)
  time.sleep(1.3)
  check(name+'-after')
for i,v in enumerate(sys.argv[1],int(sys.argv[2])):run(i,v)
