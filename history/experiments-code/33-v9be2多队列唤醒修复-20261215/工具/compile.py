from pathlib import Path
import subprocess as sp,tempfile,sys,statistics,json
r=Path(__file__).resolve().parents[1]
base=next(r.parent.glob('31-v9be2并发*'))
a=r/'证据'
def fixture(ver,source,options=(),instrument=False,data=None):
 path=(base/'候选/metal-v423' if ver=='423' else r/'候选/metal-v424')/'source'
 if ver=='417':
  import hashlib
  path=next((r.parent/'07-增量诊断').glob('20261214-v9bb-审计19*/userland-v9mtlinitfix-v417/source'))
  if hashlib.sha256((path.parent/'libv9mtlinitfix.dylib').read_bytes()).hexdigest()!='cb9234403711f18bd500b5bc197cce92537b56bea094332b8586f7bf3131ed88':raise ValueError('system library')
  options=(*options,'-DLEGACY')
 if ver=='424':options=(*options,'-DNEW')
 text=(path/'queue-candidate.m').read_text().replace('__attribute__((constructor))','')
 if '__attribute__((constructor' in text:raise ValueError('constructor')
 if instrument:
  text='static unsigned long broad,local,split; static void *target;\n'+text
  for func,extra in [('signal_all_pace_stripes_if_any(void)','broad++;'),('signal_pace_stripe_if_any(void *q)','local++;target=q;'),('signal_split_waiters_if_any(void)','split++;')]:
   key='static inline void '+func+' {'
   if text.count(key)!=1:raise ValueError(key)
   text=text.replace(key,key+'\n    '+extra)
 with tempfile.TemporaryDirectory(dir=r) as t:
  d=Path(t)
  for other in path.glob('*.m'):
   content=other.read_text().replace('__attribute__((constructor))','')
   if '__attribute__((constructor' in content:raise ValueError('other ctor')
   (d/other.name).write_text(content)
  (d/'queue-candidate.m').write_text(text)
  (d/'driver.m').write_text(source.read_text())
  sp.run(['/usr/bin/clang','-O2','-fblocks','-fno-objc-arc','-I',d,'-I',path,'-framework','Foundation','-framework','Metal','-framework','IOSurface','-framework','CoreFoundation',*options,d/'driver.m','-o',d/'test'],check=True)
  return sp.run([d/'test'],timeout=30,input=data,stdout=sp.PIPE,text=True,check=True).stdout
if __name__=='__main__':
 for n in sys.argv[1:]:
  for v in (['417','423','424'] if n=='notify' else ['423','424']):
   src=base/'工具/fixture.m' if n=='fixture' else r/('工具/'+n+'.m')
   result=fixture(v,src,['-DEARLY'],n in ['matrix','trace'])
   (a/(n+'-'+v+'.txt')).write_text(result)
   if n=='notify':
    for m in range(8):
     data=[line.split(',') for line in result.splitlines() if line.startswith(str(m)+',')]
     if not data:continue
     ms=[float(g[2]) for g in data]
     print(v,m,len(ms),round(min(ms),3),round(statistics.median(ms),3),round(max(ms),3),sum(int(g[3]) for g in data),flush=True)
   else:print(v,n,result.splitlines()[-1],flush=True)
