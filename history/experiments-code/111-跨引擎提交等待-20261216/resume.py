from pathlib import Path
import os,sys,subprocess as sp,time,ctypes,json,concurrent.futures as cf,re,hashlib,contextlib
from q3guard import main
from threading import Event
def check(name):
 with open(name+'.json','x') as f,contextlib.redirect_stdout(f):rc=main('bcs5-ctx2-q3-slot3')
 d=json.loads(Path(name+'.json').read_text())
 print(name,d['time'],d['issues'],d['observations'],flush=True)
 assert not rc and d['session']==json.load(open('boot.json'))['session']!='753F23E8-A450-458A-A6F1-082A3C821656'
 ref=json.loads(Path("recheck.json").read_text())
 assert d["observations"]==ref["observations"] and d["session"]==ref["session"]
 assert all(d["counters"][k]==ref["counters"][k] for k in ref["counters"] if k.startswith(("csb-","bcs5-")))
 assert not any(d["counters"]["ctx1-"+k+"-invalid"] for k in ("init","slot"))
 assert not any(d["counters"][k] for k in ["csb-sem-fix-invalid","csb-sem-fix-abort","rcs-q-no-progress","slot1-changed"])
def temp():
 buf=(ctypes.c_uint*64)();sz=ctypes.c_size_t(256)
 if ctypes.CDLL(None).sysctlbyname(b'debug.xepm.sensors',buf,ctypes.byref(sz),None,0)!=0 or sz.value<16:raise RuntimeError('sensor')
 assert 1<=buf[3]<=110
 return buf[3]
def test(name,mode,v,lib,stop):
 exe='./order'
 args=['4','32']
 env=dict(os.environ,PAIR_EVENT="1",V9MTL_INITFIX_LOG='1',V9MTL_INITFIX_DISABLE='1',DYLD_INSERT_LIBRARIES=lib,V9MTL_STATS_PATH=lib,OUTFILE=str(Path(name+'.bin').resolve()))
 env.pop("KFIRST",None)
 if int(name[:-6])%4 in (1,2):env["KFIRST"]="1"
 env['V9MTL_V436_FORCE'  if v=='A' else 'V9MTL_V434_FORCE']='1'
 assert not Path(name+'.bin').exists()
 with sp.Popen([exe,*args],stdout=sp.PIPE,stderr=sp.PIPE,env=env,text=True) as p:
  while True:
   try:out,err=p.communicate(timeout=.05);break
   except sp.TimeoutExpired:
    if stop.is_set():
     p.terminate();out,err=p.communicate(timeout=4);break
 Path(name+'.log').write_text(out+err)
 print(name,p.returncode,out.strip(),flush=True)
 return p.returncode==0 and re.findall(r'v9mtlinitfix (v[0-9.]+):.*installed hooks',err)==[('v4.36' if v=='A' else 'v4.34')]
def run(i,v):
 time.sleep(8)
 name=str(i)+v
 v="A" if i%4 in [2,3] else "B"
 key="B" if v=="A" else "A"
 lib=str(next(Path("..").glob("112-*/证据/"+key+".dylib")).resolve())
 sp.run(["codesign","--verify","--strict",lib],check=True)
 ts0=[]
 for _ in range(110):
  ts0.append(temp());print("sensor",ts0[-1],flush=True)
  if len(ts0)>=3 and max(ts0[-3:])<=69:break
  time.sleep(1)
 else:raise RuntimeError('still warm')
 print('cool',ts0,flush=True)
 check(name+'-before')
 for _ in range(60):
  if temp()<=70:break
  time.sleep(.25)
 else:raise RuntimeError('still warm after guard')
 stop=Event();ts=[temp()];t0=time.monotonic()
 try:
  with cf.ThreadPoolExecutor(2) as pool:
   with open(name+'.ws','x') as obs,sp.Popen(['./times','5'],stdout=obs) as po,open(name+'.txt','x') as f,open(name+'.err','x') as err,sp.Popen(['./display',name[-1]],stdout=f,stderr=err) as p:
    try:
     for j in range(90):
      if 'ready' in Path(name+'.err').read_text():break
      assert p.poll() is None
      time.sleep(.02)
     else:raise RuntimeError('display')
     time.sleep(.18)
     assert temp()<95
     a=pool.submit(test,name+'-dual','dual',v,lib,stop) if name[-1].isupper() else None
     while p.poll() is None or (a and not a.done()):
      ts.append(temp())
      if ts[-1]>=95 or time.monotonic()-t0>10:stop.set();break
      time.sleep(.05)
     assert not stop.is_set() and p.returncode==0 and (not a or a.result())
    finally:
     if p.poll() is None:p.terminate()
     stop.set()
 finally:
  print('temps',ts,flush=True)
  time.sleep(1.3)
  check(name+'-after')
for i in map(int,sys.argv[1:]):
 run(i,"C")
 log=Path(str(i)+"C-dual.log").read_text()
 assert "checked=256 errors=0 wrong=0" in log and "TIMING invalid=0 compute_start_before_render_end=0" in log
 assert "tmo=0 active=0 pending=0" in log and log.count("EVENT ")==4
 print("builds",re.findall(r"BUILD .*",log),flush=True)
