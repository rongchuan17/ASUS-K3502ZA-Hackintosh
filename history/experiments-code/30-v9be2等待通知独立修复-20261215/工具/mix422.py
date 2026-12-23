from context import *
from xepm import watts
lib=candidate
def env(arm):
 x={'V9MTL_INITFIX_LOG':'1'}
 if arm=='C':x.update(V9MTL_V422_FORCE='1',V9MTL_INITFIX_DISABLE='1',V9MTL_STATS_PATH=str(lib),DYLD_INSERT_LIBRARIES=str(lib))
 return x
def main():
 d=out/sys.argv[1];d.mkdir()
 check(sha(lib)=='d44090133e7964d0bc971ab3ecc8bd0a2024a74e74360681f86aa0be0a404c67','image')
 check(load(out/'v422-regression/v422_regression.json')['passed']==19,'functional')
 save(d/'before.json',verify(16))
 records=[]
 try:
  for n in [1,4,8]:
   for arm in sys.argv[2]:
    tag='%02d%s'%(len(records)+1,arm)
    for _ in range(30):
     a=rapl()
     if a['temp']<=89:break
     time.sleep(.8)
    else:raise RuntimeError('hot')
    count=int(sys.argv[3])//n
    p=sp.run([tool/'mixed',str(n),str(count)],env=v.dc.clean_env(env(arm)),capture_output=True,text=True,timeout=45)
    b=rapl()
    log=p.stdout+p.stderr;(d/(tag+'.log')).write_text(log)
    print(tag,log[:250],flush=True)
    check(p.returncode==0,('exit',p.returncode,log[-320:]))
    ver='v4.22' if arm=='C' else 'v4.17'
    check(re.findall(r'v9mtlinitfix (v[0-9.]+):[^ ]+ pid=\d+\] installed hooks',log)==[ver],'version')
    x=v._parse_kv_metrics(next(x for x in log.splitlines() if x.startswith('MIXED')))
    check(x['samples']==n*count and x['checked']==x['handoffs']==2*n*count and x['waits']>0 and not any(x[k] for k in ['errors','wrong','oom','tmo','active','pending']),'result')
    x.update(arm=arm,tag=tag,**watts(a,b),t0=a['temp'],t1=b['temp'])
    records.append(x)
    check(b['temp']<b['tj']-3,'heat')
    time.sleep(1)
   verify(16)
  table(d/'results.csv',records)
 finally:save(d/'after.json',verify(16))
if __name__=='__main__':main()
