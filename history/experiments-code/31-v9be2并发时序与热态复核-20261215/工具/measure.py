"""Queries only. No fan control or system configuration here."""
from context import *
import recovery_guard as rg
from mix423 import env
from bench423 import trial
from xepm import watts
prev=next(root.parent.glob('30-v9be2等待通知*'))
exe=prev/'工具'
old=prev/'候选/metal-v422/libv9mtlinitfix.dylib'
def fan():
 return json.loads(sp.check_output(['/usr/local/bin/asusfan','snapshot']))
def observe(label,sec):
 before=fan()
 with (out/(label+'.jsonl')).open('x') as fd:
  with sp.Popen([f/'meter',str(sec)],stdout=fd) as p:
   try:
    rpm=[]
    while p.poll() is None:
     stamp=time.time()
     t=sp.check_output([scripts/'smcfan'],text=True)
     rpm.append(dict(t=stamp,rpm=float(re.search('F0Ac .*value=([0-9.]+)',t)[1])))
     time.sleep(2)
    check(p.returncode==0,'meter')
   finally:
    if p.poll() is None:p.terminate()
 raw=readmeter.read(out/(label+'.jsonl'))
 save(out/(label+'-health.json'),rg.summarize(out/(label+'.jsonl')))
 a=readmeter.report(raw)
 save(out/(label+'.json'),dict(before=before,after=fan(),rpm=rpm,measurement=a))
 print(label,a['seconds'],a['temp'],a['pkg'],a['rcs'],rpm[0]['rpm'],rpm[-1]['rpm'],flush=True)
 return a
def checkmode(expected):
 x=fan()
 check(not x['RecoveryRequired'] and x['ProfileValid'] and x['CurrentMode']==expected and bool(x['LeaseActive'])==(expected==2),'profile')
def can_start(mode,deadline):
 checkmode(mode)
 if time.monotonic()>deadline:return False
 ts=[rapl()['temp'] for _ in range(2)]
 return max(ts)<=89
def compare(d,tag,arm,deadline,mode):
 version='v4.23' if arm=='C' else 'v4.22'
 cfg=env('C')
 if arm=='P':
  del cfg['V9MTL_V423_FORCE']
  cfg.update(V9MTL_V422_FORCE='1',V9MTL_STATS_PATH=str(old),DYLD_INSERT_LIBRARIES=str(old))
 a=rapl()
 while a['temp']>89 and time.monotonic()<deadline:
  time.sleep(1);checkmode(mode);a=rapl()
 if a['temp']>89 or time.monotonic()>=deadline:return False
 p=sp.run([exe/'enqueue',d/(tag+'.csv')],capture_output=True,text=True,timeout=20,env=v.dc.clean_env(cfg))
 b=rapl()
 log=p.stdout+p.stderr;(d/(tag+'.log')).write_text(log)
 check(re.findall(r'v9mtlinitfix (v[0-9.]+):[^ ]+ pid=\d+\] installed hooks',log)==[version],log[-300:])
 check(p.returncode in [0,10],('code',p.returncode))
 data=rows(d/(tag+'.csv'))
 check(len(data)==24 and all(r['tracked']==12 and not any(r[k] for k in ('err','split_tmo','oom','pending','active')) for r in data),'results')
 failed=sum(r['pace_tmo']>0 for r in data)
 check(('ENQUEUE failures='+str(failed)+'\n') in log and p.returncode==(10 if failed else 0),'unexpected failure')
 r=dict(tag=tag,version=version,failures=failed,t0=a['temp'],t1=b['temp'],**watts(a,b))
 save(d/(tag+'.json'),r)
 print(r,flush=True)
 check(b['temp']<97,'hot')
 return True
def test(mode,deadline,prefix):
 trial.__globals__['tool']=exe
 check(sha(candidate)==digest and sha(old)=='d44090133e7964d0bc971ab3ecc8bd0a2024a74e74360681f86aa0be0a404c67','versions')
 save(out/(prefix+'-verify.json'),verify(16))
 steps=[('enqueue',arm,0,0) for arm in 'PCCP']+ [('timeline',arm,n,dep) for n,dep in [(4,6),(2,4),(4,4)] for arm in 'ACCA']
 rec=[];finished=0
 for kind,arm,n,depth in steps:
  while time.monotonic()<deadline and not can_start(mode,deadline):
   time.sleep(2)
  if time.monotonic()>=deadline:break
  d=out/(prefix+'-'+kind);d.mkdir(exist_ok=True)
  tag='%02d%s'%(len(list(d.glob('[0-9][0-9][ACP].csv')))+1,arm)
  if kind=='enqueue':
   if not compare(d,tag,arm,deadline,mode):break
  else:
   x=trial(d,tag,n,depth,arm)
   rec.append(x);table(d/'results.csv',rec)
  checkmode(mode);finished+=1
  time.sleep(1.7)
 print('finished',finished,'of',len(steps),flush=True)
if __name__=='__main__':
 rg.preflight(out)
 if sys.argv[1]=='standard':
  checkmode(0)
  a=observe('standard',16)
  check(a['health'],'health')
 elif sys.argv[1]=='boost':
  t=time.monotonic()
  checkmode(2)
  save(out/'boost-status.json',fan())
  try:
   a=observe('boost',24)
   check(a['health'],'health')
   if a['temp'][-1]<97:test(2,t+133,'boost')
   else:print('no stress due to heat',flush=True)
  finally:
   print('waiting for factory restore',flush=True)
   while time.monotonic()-t<195 and fan()['LeaseActive']:time.sleep(2)
   save(out/'restore-status.json',fan())
   checkmode(0)
   print('restored',flush=True)
   observe('restored',15)
   snapshot('end')
 elif sys.argv[1]=='natural':
  test(0,time.monotonic()+100,'natural')
  snapshot('natural-end')
