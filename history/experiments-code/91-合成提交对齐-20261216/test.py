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
 from guard import numbers,read
 csb=numbers(read('/usr/sbin/ioreg','-lw0'))
 Path(name+'-csb.json').write_text(json.dumps({k:v for k,v in csb.items() if k.startswith('csb-')},indent=2))
 for key in ['csb-sem-fix-n','csb-sem-fix-bcs','csb-stale-hws','csb-sem-fix-invalid','csb-sem-fix-abort','csb-sem-fix-stagnant-abort']:
  assert csb[key]==json.loads(Path("csb1.json").read_text())[key]
 assert not any(d["counters"]["ctx1-"+k+"-invalid"] for k in ("init","slot"))
def temp():
 buf=(ctypes.c_uint*64)();sz=ctypes.c_size_t(256)
 if ctypes.CDLL(None).sysctlbyname(b'debug.xepm.sensors',buf,ctypes.byref(sz),None,0)!=0 or sz.value<16:raise RuntimeError('sensor')
 assert 1<=buf[3]<=110
 return buf[3]
def test(name,mode,v,lib,stop):
 exe='./order'
 args=['8','200']
 env=dict(os.environ,V9MTL_INITFIX_LOG='1',V9MTL_INITFIX_DISABLE='1',DYLD_INSERT_LIBRARIES=lib,V9MTL_STATS_PATH=lib,OUTFILE=str(Path(name+'.bin').resolve()))
 env.pop("KFIRST",None)
 if int(name[:-6])%4 in (1,2):env["KFIRST"]="1"
 env['V9MTL_V430_FORCE'  if v=='A' else 'V9MTL_V434_FORCE']='1'
 assert not Path(name+'.bin').exists()
 with sp.Popen([exe,*args],stdout=sp.PIPE,stderr=sp.PIPE,env=env,text=True) as p:
  while True:
   try:out,err=p.communicate(timeout=.05);break
   except sp.TimeoutExpired:
    if stop.is_set():
     p.terminate();out,err=p.communicate(timeout=4);break
 Path(name+'.log').write_text(out+err)
 print(name,p.returncode,out.strip(),flush=True)
 return p.returncode==0 and re.findall(r'v9mtlinitfix (v[0-9.]+):.*installed hooks',err)==[('v4.30' if v=='A' else 'v4.34')]
def run(i,v):
 time.sleep(15)
 name=str(i)+v
 v="B"
 lib=str(next(Path('..').glob('72-*/回退/libv9mtlinitfix.dylib')).resolve()) if v=='A' else '/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib'
 assert hashlib.sha256(Path(lib).read_bytes()).hexdigest()==('7ad324a68052e4b9a95c3e530dbdd8e456c26073e1550136f79859a5b5ac7557' if v=='A' else '302ef075308cc63baf90ccba32956bf587fef29905b35f7a39decdd99e97560c')
 ts0=[]
 for _ in range(180):
  ts0.append(temp())
  if ts0[-1]<=70:break
  time.sleep(1)
 else:raise RuntimeError('still warm')
 print('cool',ts0,flush=True)
 check(name+'-before')
 for _ in range(60):
  if temp()<=72:break
  time.sleep(.25)
 else:raise RuntimeError('still warm after guard')
 stop=Event();ts=[temp()];t0=time.monotonic()
 try:
  with cf.ThreadPoolExecutor(2) as pool:
   with open(name+'.ws','x') as obs,sp.Popen(['./times','5'],stdout=obs) as po,open(name+'.txt','x') as f,open(name+'.err','x') as err,sp.Popen(['./display',name[-1]],stdout=f,stderr=err) as p:
    try:
     for j in range(180):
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
for i,v in enumerate(sys.argv[1],int(sys.argv[2])):run(i,v)
