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
 mode=int(n[-1])
 env=dict(os.environ,V9MTL_INITFIX_LOG="1",V9MTL_INITFIX_DISABLE="1",V9MTL_V439_FORCE="1",V9MTL_V439_TRIAL=str(int(n.startswith("x"))),DYLD_INSERT_LIBRARIES=str(Path('meter.dylib').resolve()))
 check(n+'-before')
 temps=[]
 for _ in range(120):
  temps.append(temp());print(temps[-1],flush=True)
  if len(temps)>=4 and max(temps[-4:])<=67:break
  time.sleep(1)
 else:raise RuntimeError('warm')
 check(n+'-ready')
 for _ in range(40):
  if temp()<=70:break
  time.sleep(.25)
 else:raise RuntimeError("warm after check")
 print('start',temps[-4:],flush=True)
 ts=[]
 try:
  with open(n+'.panel','x') as f,open(n+'.display','x') as d,sp.Popen([glob.glob('../122-*/display')[0],'C'],stdout=f,stderr=d) as panel:
   try:
    start=time.monotonic()
    def sample():
     ts.append(temp())
     if ts[-1]>=90 or time.monotonic()-start>8:raise RuntimeError('stop')
     time.sleep(.025)
    while "ready" not in Path(n+'.display').read_text():
     assert panel.poll() is None
     sample()
    with open(n+'.txt','x') as out, open(n+'.err','x') as err,sp.Popen(['./probe',str(mode)],env=env,stdout=out,stderr=err) as p:
     try:
      while p.poll() is None:sample()
      assert not p.returncode and len(Path(n+'.txt').read_text().splitlines())==416,p.returncode
     finally:
      if p.poll() is None:p.terminate()
    while panel.poll() is None:sample()
    assert panel.returncode==0
   finally:
    if panel.poll() is None:panel.terminate()
 finally:
  print('samples',ts,flush=True)
  time.sleep(.7)
  check(n+'-after')


 log=Path(n+'.err').read_text()
 assert re.findall(r'v9mtlinitfix (v[0-9.]+):.*installed hooks',log)==['v4.39']
 v,g,w,t,x=map(int,re.findall(r'CROSS (.*)',log)[0].split())
 print(n,v,g,w,t,x,flush=True)
 assert v==int(n.startswith('x')) and not t and not x and (v or not g)
